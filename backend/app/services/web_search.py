"""
Live web search antiplagiat (Brave Search API).

AUDIT P0-2 / P0-3 / P1-1:
  - 429/retry + Retry-After, Redis token bucket QPS, дневные лимиты org/platform
  - статус в отчёте при недоступности веба
  - маскирование ПДн перед Brave; org.web_search_enabled
  - web_search_hits (query/url/fetched_at/excerpt/score); в корпус — fingerprint+excerpt
  - единый список стоп-фраз (stop_phrases)

Вызывать через asyncio.to_thread из processor.py (синхронно).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

from app.config import settings
from app.services.match_rules import MatchOptions, should_exclude_sentence
from app.services.plagiarism import MatchResult
from app.services.stop_phrases import contains_stop_phrase
from app.services import web_rate_limit

logger = logging.getLogger(__name__)

try:
    import httpx as _httpx_mod  # noqa: F401
    _HTTPX_OK = True
except ImportError:
    _HTTPX_OK = False

try:
    import trafilatura as _trafilatura
    _TRAFILATURA_OK = True
except ImportError:
    _trafilatura = None  # type: ignore
    _TRAFILATURA_OK = False

try:
    from rapidfuzz import fuzz as _fuzz
    _RAPIDFUZZ_OK = True
except ImportError:
    _fuzz = None  # type: ignore
    _RAPIDFUZZ_OK = False


WEB_UNAVAILABLE_NOTE = (
    "Веб-поиск недоступен, проверка выполнена по базе"
)
WEB_DISABLED_NOTE = (
    "Поиск в интернете отключён настройками школы, проверка выполнена по базе"
)
WEB_QUOTA_NOTE = (
    "Веб-поиск недоступен (дневной лимит запросов), проверка выполнена по базе"
)
# Дневной лимит исчерпан: отчёт готов по базе, веб-часть довыполнится ночью.
WEB_DEFERRED_NOTE = (
    "Веб-поиск будет добавлен позже: дневной лимит Brave исчерпан, "
    "веб-часть поставлена в очередь на ночь — отчёт дополнится автоматически"
)


def is_web_night_window(now: datetime | None = None) -> bool:
    """Ночное окно доводки веб-поиска, по умолчанию 01:00–05:00 Asia/Tashkent.
    Дневной счётчик Brave считается в том же TZ, поэтому после полуночи лимит новый."""
    try:
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(settings.WEB_NIGHT_TZ or "Asia/Tashkent")
    except Exception:  # noqa: BLE001
        tz = timezone.utc
    local = (now or datetime.now(tz)).astimezone(tz)
    start, end = int(settings.WEB_NIGHT_START_HOUR), int(settings.WEB_NIGHT_END_HOUR)
    if start <= end:
        return start <= local.hour < end
    return local.hour >= start or local.hour < end


@dataclass
class WebHitRecord:
    """Строка для web_search_hits."""
    query_text: str
    url: str
    fetched_at: datetime
    match_excerpt: str
    score: float
    source_title: Optional[str] = None


@dataclass
class WebPageHit:
    url: str
    title: str
    text: str  # fingerprint + excerpt (не полная страница)
    language: str
    content_hash: str = ""


@dataclass
class WebSearchResult:
    matches: list[MatchResult] = field(default_factory=list)
    queries_count: int = 0  # billable Brave HTTP calls
    cache_hits: int = 0  # Brave query cache (не биллится)
    urls_fetched: int = 0
    matches_found: int = 0
    corpus_pages: list[WebPageHit] = field(default_factory=list)
    hits: list[WebHitRecord] = field(default_factory=list)
    # ok | disabled | unavailable | quota | degraded | skipped
    status: str = "skipped"
    note: Optional[str] = None
    # True, если хотя бы один фрагмент упёрся в дневной лимит (org/platform)
    quota_exhausted: bool = False


# ---------------------------------------------------------------------------
# PII scrub (перед Brave)
# ---------------------------------------------------------------------------

_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
)
_PHONE_RE = re.compile(
    r"(?:\+?\d{1,3}[\s\-]?)?(?:\(?\d{2,4}\)?[\s\-]?)?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}"
    r"|\+?\d[\d\s\-\(\)]{8,}\d"
)
# Типичные ФИО на титуле: «Иванов И.И.» / «Иванов Иван Иванович» / «Karimov A.A.»
_FIO_RE = re.compile(
    r"\b[A-ZА-ЯЁЎҚҒҲ][a-zа-яёўқғҳʼʻ']+\s+"
    r"(?:[A-ZА-ЯЁЎҚҒҲ]\.\s*[A-ZА-ЯЁЎҚҒҲ]\."
    r"|[A-ZА-ЯЁЎҚҒҲ][a-zа-яёўқғҳʼʻ']+(?:\s+[A-ZА-ЯЁЎҚҒҲ][a-zа-яёўқғҳʼʻ']+)?)\b"
)


def scrub_pii_for_web(text: str, student_name: str | None = None) -> str:
    """Удалить email, телефоны и ФИО (в т.ч. с титула) из фрагмента запроса."""
    if not text:
        return text
    out = _EMAIL_RE.sub(" ", text)
    out = _PHONE_RE.sub(" ", out)
    if student_name:
        name = student_name.strip()
        if len(name) >= 3:
            out = re.sub(re.escape(name), " ", out, flags=re.IGNORECASE)
            parts = [p for p in re.split(r"\s+", name) if len(p) >= 2]
            for p in parts:
                out = re.sub(rf"\b{re.escape(p)}\b", " ", out, flags=re.IGNORECASE)
    out = _FIO_RE.sub(" ", out)
    return re.sub(r"\s{2,}", " ", out).strip()


def _title_page_names(document_text: str) -> list[str]:
    """Грубо вытащить ФИО-подобные токены с первых ~1500 символов (титул)."""
    head = (document_text or "")[:1500]
    return list({m.group(0) for m in _FIO_RE.finditer(head)})


# ---------------------------------------------------------------------------
# Fragment selection
# ---------------------------------------------------------------------------

def _word_rarity_score(sentence: str) -> float:
    lower = sentence.lower()
    if contains_stop_phrase(lower):
        return 0.0
    words = lower.split()
    if len(words) < 6:
        return 0.0
    avg_len = sum(len(w) for w in words) / len(words)
    return avg_len * len(words)


def select_rare_fragments(
    text: str,
    max_fragments: int = 20,
    options: MatchOptions | None = None,
) -> list[str]:
    opts = options or MatchOptions()
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    scored = [(s, _word_rarity_score(s)) for s in sentences if len(s) > 40]
    scored.sort(key=lambda x: x[1], reverse=True)
    seen: set[str] = set()
    result: list[str] = []
    for s, score in scored:
        if score == 0.0:
            continue
        if should_exclude_sentence(s, opts):
            continue
        key = s[:60].lower()
        if key not in seen:
            seen.add(key)
            result.append(s)
        if len(result) >= max_fragments:
            break
    return result


# ---------------------------------------------------------------------------
# File cache
# ---------------------------------------------------------------------------

def _cache_path(url: str) -> str:
    h = hashlib.sha256(url.encode()).hexdigest()
    cache_dir = os.path.join(settings.UPLOAD_DIR, "web_cache")
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, f"{h}.json")


def _cache_get(url: str) -> Optional[str]:
    path = _cache_path(url)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if time.time() - data["ts"] > settings.WEB_SEARCH_CACHE_TTL:
            return None
        return data["text"]
    except Exception:
        return None


def _cache_set(url: str, text: str) -> None:
    try:
        with open(_cache_path(url), "w", encoding="utf-8") as f:
            json.dump({"ts": time.time(), "text": text, "url": url}, f, ensure_ascii=False)
    except Exception:
        pass


def _brave_query_cache_path(query: str) -> str:
    h = hashlib.sha256(query.strip().lower().encode()).hexdigest()
    cache_dir = os.path.join(settings.UPLOAD_DIR, "web_cache", "brave_q")
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, f"{h}.json")


def _brave_query_cache_get(query: str) -> Optional[list[dict]]:
    path = _brave_query_cache_path(query)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if time.time() - data["ts"] > settings.WEB_SEARCH_CACHE_TTL:
            return None
        hits = data.get("hits")
        if not isinstance(hits, list) or not hits:
            # Пустые результаты не используем и не кэшируем: один пустой ответ
            # Brave навсегда «закрывал» источник для всех повторных проверок.
            return None
        return hits
    except Exception:
        return None


def _brave_query_cache_set(query: str, hits: list[dict]) -> None:
    if not hits:
        return
    try:
        with open(_brave_query_cache_path(query), "w", encoding="utf-8") as f:
            json.dump({"ts": time.time(), "hits": hits, "q": query[:200]}, f, ensure_ascii=False)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Brave Search API — retry / 429 / Retry-After
# ---------------------------------------------------------------------------

class BraveSearchError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
        retry_after: float = 0.0,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
        self.retry_after = retry_after


def _parse_retry_after(resp) -> float:
    raw = resp.headers.get("Retry-After") or resp.headers.get("retry-after")
    if not raw:
        return 0.0
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 0.0


def _brave_search_once(query: str, api_key: str, count: int = 5) -> list[dict]:
    """Один HTTP-вызов. Raises BraveSearchError on failure."""
    if not _HTTPX_OK:
        raise BraveSearchError("httpx unavailable", retryable=False)
    import httpx

    try:
        resp = httpx.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": f'"{query[:120]}"', "count": count, "text_decorations": False},
            headers={"Accept": "application/json", "X-Subscription-Token": api_key},
            timeout=10,
        )
    except httpx.TimeoutException as exc:
        raise BraveSearchError("timeout", retryable=True) from exc
    except httpx.HTTPError as exc:
        raise BraveSearchError(f"http error: {exc}", retryable=True) from exc

    if resp.status_code == 429:
        wait = _parse_retry_after(resp) or 1.0
        raise BraveSearchError(
            "rate limited", status_code=429, retryable=True, retry_after=wait
        )
    if resp.status_code in (500, 502, 503, 504):
        raise BraveSearchError(
            f"server {resp.status_code}", status_code=resp.status_code, retryable=True
        )
    if resp.status_code != 200:
        raise BraveSearchError(
            f"status {resp.status_code}", status_code=resp.status_code, retryable=False
        )

    data = resp.json()
    results = data.get("web", {}).get("results", []) or []
    return [{"url": r.get("url", ""), "title": r.get("title", "")} for r in results if r.get("url")]


def brave_search(
    query: str,
    api_key: str,
    count: int = 5,
    *,
    org_id: str | None = None,
    max_retries: int | None = None,
) -> list[dict]:
    """
    Brave search с token bucket, дневными лимитами и retry/backoff.
    Raises BraveSearchError при квоте / исчерпании ретраев.
    """
    blocked = web_rate_limit.check_and_incr_daily(
        org_id,
        settings.WEB_SEARCH_DAILY_LIMIT_ORG,
        settings.WEB_SEARCH_DAILY_LIMIT_PLATFORM,
    )
    if blocked == "org":
        raise BraveSearchError("org daily quota", retryable=False)
    if blocked == "platform":
        raise BraveSearchError("platform daily quota", retryable=False)

    if not web_rate_limit.acquire_brave_token(settings.WEB_SEARCH_QPS, timeout_sec=8.0):
        raise BraveSearchError("qps timeout", retryable=True)

    retries = settings.WEB_SEARCH_MAX_RETRIES if max_retries is None else max_retries
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return _brave_search_once(query, api_key, count=count)
        except BraveSearchError as exc:
            last_exc = exc
            if not exc.retryable or attempt >= retries:
                raise
            wait = max(exc.retry_after, min(8.0, 0.5 * (2 ** attempt)))
            if exc.status_code == 429:
                wait = max(wait, 1.0)
            time.sleep(wait)
        except Exception as exc:
            last_exc = exc
            if attempt >= retries:
                raise BraveSearchError(str(exc), retryable=False) from exc
            time.sleep(min(8.0, 0.5 * (2 ** attempt)))
    if last_exc:
        raise BraveSearchError(str(last_exc), retryable=False) from last_exc
    return []


# backward-compat alias used in older smoke scripts
def _brave_search(query: str, api_key: str, count: int = 5) -> list[dict]:
    try:
        return brave_search(query, api_key, count=count)
    except BraveSearchError:
        return []


# ---------------------------------------------------------------------------
# Page fetch
# ---------------------------------------------------------------------------

def _fetch_text(url: str) -> Optional[str]:
    cached = _cache_get(url)
    if cached is not None:
        return cached
    if not _HTTPX_OK or not _TRAFILATURA_OK:
        return None
    try:
        import httpx
        resp = httpx.get(
            url,
            timeout=15,
            headers={"User-Agent": "Mozilla/5.0 (compatible; AntiplagiatBot/1.0)"},
            follow_redirects=True,
        )
        if resp.status_code != 200:
            return None
        raw_html = resp.text
    except Exception:
        return None
    try:
        text = _trafilatura.extract(raw_html, include_comments=False, include_tables=False)
    except Exception:
        text = None
    if text and len(text) > 100:
        _cache_set(url, text)
        return text
    return None


def _corpus_excerpt(page_text: str, matched_snippets: list[str]) -> tuple[str, str]:
    """Отпечаток полной страницы + короткий фрагмент для корпуса (не full page)."""
    digest = hashlib.sha256(page_text.encode("utf-8")).hexdigest()
    limit = max(200, int(settings.WEB_SEARCH_CORPUS_EXCERPT_CHARS or 2000))
    if matched_snippets:
        body = " … ".join(s[:400] for s in matched_snippets[:3])
    else:
        body = page_text[:limit]
    excerpt = f"[web-fingerprint:{digest[:16]}]\n{body[:limit]}"
    return digest, excerpt


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------

def _find_matches_in_page(
    document_text: str,
    page_text: str,
    source_url: str,
    source_title: str,
    threshold: int,
    options: MatchOptions | None = None,
) -> list[MatchResult]:
    if not _RAPIDFUZZ_OK:
        return []
    opts = options or MatchOptions()
    matches: list[MatchResult] = []
    doc_sentences = re.split(r"(?<=[.!?])\s+", document_text)
    page_words = page_text.split()
    window_words = 50
    step = 25

    for i in range(0, max(1, len(page_words) - window_words + 1), step):
        window = " ".join(page_words[i: i + window_words])
        for sent in doc_sentences:
            if len(sent) < 40:
                continue
            if should_exclude_sentence(sent, opts):
                continue
            score = _fuzz.token_set_ratio(sent, window)
            if score >= threshold:
                start = document_text.find(sent)
                if start == -1:
                    continue
                end = start + len(sent)
                matches.append(MatchResult(
                    start_char=start,
                    end_char=end,
                    matched_text=sent[:500],
                    source_title=source_title,
                    source_url=source_url,
                    source_lang=None,
                    corpus_doc_id=None,
                    match_kind="web",
                    score=round(score / 100, 4),
                ))
    return _dedup_matches(matches)


def _dedup_matches(matches: list[MatchResult]) -> list[MatchResult]:
    matches.sort(key=lambda m: m.score, reverse=True)
    kept: list[MatchResult] = []
    for m in matches:
        overlap = False
        for k in kept:
            lo = max(m.start_char, k.start_char)
            hi = min(m.end_char, k.end_char)
            if hi > lo:
                span = m.end_char - m.start_char
                if span > 0 and (hi - lo) / span > 0.5:
                    overlap = True
                    break
        if not overlap:
            kept.append(m)
    return kept


def _remember_page(
    result: WebSearchResult,
    url: str,
    title: str,
    page_text: str,
    language: str,
    matched_texts: list[str],
) -> None:
    digest, excerpt = _corpus_excerpt(page_text, matched_texts)
    try:
        from app.services import corpus as corpus_service
        doc_id = str(uuid.uuid5(uuid.NAMESPACE_URL, url))
        corpus_service.index_document(
            doc_id, title or url, excerpt,
            url, language or "unknown", "web",
        )
    except Exception:
        pass
    result.corpus_pages.append(
        WebPageHit(
            url=url,
            title=title or url,
            text=excerpt,
            language=language or "unknown",
            content_hash=digest,
        )
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run_web_search(
    normalized_text: str,
    language: str,
    already_covered: set[int] | None = None,
    options: MatchOptions | None = None,
    *,
    org_id: str | None = None,
    org_web_search_enabled: bool = True,
    student_name: str | None = None,
) -> WebSearchResult:
    result = WebSearchResult()
    opts = options or MatchOptions()

    if not org_web_search_enabled:
        result.status = "disabled"
        result.note = WEB_DISABLED_NOTE
        return result

    if not settings.WEB_SEARCH_ENABLED:
        result.status = "unavailable"
        result.note = WEB_UNAVAILABLE_NOTE
        return result

    if not settings.BRAVE_API_KEY:
        result.status = "unavailable"
        result.note = WEB_UNAVAILABLE_NOTE
        return result

    try:
        fragments = select_rare_fragments(
            normalized_text,
            max_fragments=settings.WEB_SEARCH_MAX_QUERIES,
            options=opts,
        )
        if not fragments:
            result.status = "ok"
            return result

        title_names = _title_page_names(normalized_text)
        any_success = False
        hard_fail = False
        quota_fail = False
        parallel = max(1, min(8, int(getattr(settings, "WEB_SEARCH_PARALLEL", 4) or 4)))

        queries: list[str] = []
        for fragment in fragments:
            query = scrub_pii_for_web(fragment, student_name=student_name)
            for name in title_names:
                query = scrub_pii_for_web(query, student_name=name)
            if len(query) >= 20:
                queries.append(query)
        queries = queries[: settings.WEB_SEARCH_MAX_QUERIES]

        # Фаза A: Brave — кэш последовательно, сеть параллельно (QPS — внутри brave_search)
        from concurrent.futures import ThreadPoolExecutor, as_completed

        search_by_idx: dict[int, list[dict]] = {}
        pending: dict[int, str] = {}
        for i, q in enumerate(queries):
            cached_hits = _brave_query_cache_get(q)
            if cached_hits is not None:
                search_by_idx[i] = cached_hits
                result.cache_hits += 1
                any_success = True
            else:
                pending[i] = q

        def _brave(q: str) -> list[dict]:
            hits = brave_search(q, settings.BRAVE_API_KEY, count=5, org_id=org_id)
            _brave_query_cache_set(q, hits)
            return hits

        if pending:
            with ThreadPoolExecutor(max_workers=parallel) as ex:
                futs = {ex.submit(_brave, q): i for i, q in pending.items()}
                for fut in as_completed(futs):
                    i = futs[fut]
                    try:
                        search_by_idx[i] = fut.result()
                        result.queries_count += 1
                        any_success = True
                    except BraveSearchError as exc:
                        if "quota" in str(exc).lower():
                            quota_fail = True
                        else:
                            hard_fail = True
                            logger.warning("brave_search failed for check fragment: %s", exc)

        # Фаза B: кандидаты-URL в исходном порядке запросов (дедуп, кап)
        candidates: list[tuple[str, dict, str]] = []
        seen_urls: set[str] = set()
        for i in range(len(queries)):
            for hit in search_by_idx.get(i) or []:
                url = hit["url"]
                if url in seen_urls:
                    continue
                try:
                    parsed = urlparse(url)
                    if not parsed.scheme or not parsed.netloc:
                        continue
                except Exception:
                    continue
                seen_urls.add(url)
                candidates.append((queries[i], hit, url))
                if len(candidates) >= settings.WEB_SEARCH_MAX_URLS:
                    break
            if len(candidates) >= settings.WEB_SEARCH_MAX_URLS:
                break

        # Фаза C: скачивание страниц параллельно (файловый кэш — внутри _fetch_text)
        page_by_idx: dict[int, str] = {}
        if candidates:
            with ThreadPoolExecutor(max_workers=parallel) as ex:
                futs = {ex.submit(_fetch_text, url): i for i, (_, _, url) in enumerate(candidates)}
                for fut in as_completed(futs):
                    page_text = fut.result()
                    if page_text:
                        page_by_idx[futs[fut]] = page_text
            result.urls_fetched = len(page_by_idx)

        # Фаза D: сравнение страниц параллельно, слияние — в порядке кандидатов
        def _match(item: tuple[int, str]) -> list[MatchResult]:
            ci, page_text = item
            _q, hit, url = candidates[ci]
            ms = _find_matches_in_page(
                normalized_text,
                page_text,
                source_url=url,
                source_title=hit["title"],
                threshold=settings.WEB_SEARCH_MATCH_THRESHOLD,
                options=opts,
            )
            if already_covered:
                kept: list[MatchResult] = []
                for m in ms:
                    span = m.end_char - m.start_char
                    if span > 0:
                        overlap = sum(
                            1 for j in range(m.start_char, min(m.end_char, m.start_char + 300))
                            if j in already_covered
                        )
                        if overlap > span * 0.5:
                            continue
                    kept.append(m)
                ms = kept
            return ms

        matches_by_idx: dict[int, list[MatchResult]] = {}
        if page_by_idx:
            with ThreadPoolExecutor(max_workers=parallel) as ex:
                futs = {
                    ex.submit(_match, (ci, page_by_idx[ci])): ci for ci in sorted(page_by_idx)
                }
                for fut in as_completed(futs):
                    matches_by_idx[futs[fut]] = fut.result()

        fetched_at = datetime.now(timezone.utc)
        for ci in sorted(matches_by_idx):
            query, hit, url = candidates[ci]
            page_matches = matches_by_idx[ci]
            if not page_matches:
                continue
            result.matches.extend(page_matches)
            result.matches_found += len(page_matches)
            for m in page_matches:
                result.hits.append(WebHitRecord(
                    query_text=query[:500],
                    url=url[:2000],
                    fetched_at=fetched_at,
                    match_excerpt=(m.matched_text or "")[:500],
                    score=float(m.score or 0),
                    source_title=(hit.get("title") or "")[:500] or None,
                ))
            _remember_page(
                result,
                url,
                hit["title"],
                page_by_idx[ci],
                language,
                [m.matched_text for m in page_matches if m.matched_text],
            )

        result.quota_exhausted = bool(quota_fail)
        if quota_fail and not any_success:
            result.status = "quota"
            result.note = WEB_QUOTA_NOTE
        elif hard_fail and not any_success and result.matches_found == 0:
            result.status = "unavailable"
            result.note = WEB_UNAVAILABLE_NOTE
        elif hard_fail or quota_fail:
            result.status = "degraded"
            result.note = WEB_UNAVAILABLE_NOTE if not any_success else None
        else:
            result.status = "ok"

    except Exception as exc:
        logger.exception("run_web_search failed: %s", exc)
        result.status = "unavailable"
        result.note = WEB_UNAVAILABLE_NOTE

    return result
