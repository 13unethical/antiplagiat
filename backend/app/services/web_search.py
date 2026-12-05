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
from app.services.match_rules import MatchOptions, drop_mostly_covered, should_exclude_sentence
from app.services.plagiarism import MatchResult
from app.services.stop_phrases import contains_stop_phrase
from app.services import web_rate_limit

logger = logging.getLogger(__name__)

# Шумные агрегаторы/зеркала — не скачиваем из поисковой выдачи (библиографию не режем).
_NOISE_HOST_SUFFIXES = (
    "urbc.ru", "volpromex.ru", "deloros.ru", "themoscowtimes.com",
    "ru.themoscowtimes.com", "example.com", "example.org",
    "reddit.com", "quora.com", "pinterest.com", "facebook.com", "vk.com", "ok.ru",
)


def _is_noise_host(url: str) -> bool:
    h = (urlparse(url).hostname or "").lower()
    if h.startswith("www."):
        h = h[4:]
    return any(h == s or h.endswith("." + s) for s in _NOISE_HOST_SUFFIXES)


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
    "Поиск в интернете не выполнен: сервис поиска недоступен. "
    "Проверка выполнена только по базе — «Интернет 0%» не означает чистоту работы."
)
WEB_PAYMENT_NOTE = (
    "Поиск в интернете не выполнен: закончились кредиты Serper/Brave. "
    "Проверка выполнена только по базе — «Интернет 0%» не означает чистоту работы."
)
WEB_DISABLED_NOTE = (
    "Поиск в интернете отключён настройками школы. "
    "Проверка выполнена только по базе."
)
WEB_QUOTA_NOTE = (
    "Поиск в интернете не выполнен: дневной лимит запросов исчерпан. "
    "Проверка выполнена только по базе — «Интернет 0%» не означает чистоту работы."
)
# Дневной лимит исчерпан: отчёт готов по базе, веб-часть довыполнится ночью.
WEB_DEFERRED_NOTE = (
    "Веб-поиск будет добавлен позже: дневной лимит Brave исчерпан, "
    "веб-часть поставлена в очередь на ночь — отчёт дополнится автоматически"
)


def is_payment_search_error(exc: BaseException | None = None, *, status_code: int | None = None, message: str = "") -> bool:
    """402 / «not enough credits» / CREDIT_EXHAUSTED — оплата, не временный сбой."""
    code = status_code
    text = (message or "").lower()
    if isinstance(exc, BraveSearchError):
        code = code if code is not None else getattr(exc, "status_code", None)
        text = text or str(exc).lower()
    if code in (402,):
        return True
    return any(
        x in text
        for x in (
            "not enough credits",
            "credit_exhausted",
            "credit balance",
            "insufficient",
            "prepaid credit",
            "payment required",
        )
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
    queries_count: int = 0  # billable search HTTP calls (serper + brave)
    serper_queries: int = 0
    brave_queries: int = 0
    cache_hits: int = 0  # query cache (не биллится)
    urls_fetched: int = 0
    matches_found: int = 0
    corpus_pages: list[WebPageHit] = field(default_factory=list)
    hits: list[WebHitRecord] = field(default_factory=list)
    # ok | disabled | unavailable | quota | degraded | skipped
    status: str = "skipped"
    note: Optional[str] = None
    # True, если хотя бы один фрагмент упёрся в дневной лимит (org/platform)
    quota_exhausted: bool = False
    # True, если оба движка (или единственный) упали из‑за оплаты/кредитов
    payment_failed: bool = False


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
# Web search v2: запросы «ключевые слова + числа», PII без вырезания цифр,
# Serper (Google), ссылки из сносок, слой пересказа. Всё — за флагом
# settings.WEB_SEARCH_V2_ENABLED, выключенный флаг = старое поведение.
# ---------------------------------------------------------------------------

_PASSPORT_RE = re.compile(r"\b[A-Z]{2}\d{7}\b")
_LONG_DIGITS_RE = re.compile(r"\+?\d[\d\s\-()]{8,}\d")
_NUM_TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)?\s?%?")
_QUERY_STOP = set("""и в на с по для от до из у о об за не что это как а но или же при над под про без
the of and to in a is for on as are was with they be at one have this from or had by word
который которая которые которого которой этом эта этом всего также между более""".split())
_ORG_HINTS = ("банк", "bank", "статисти", "агентств", "комитет", "министерств",
              "университет", "sqb", "stat", "cbu", "мвф", "всемирн", "центральн", "%")
_HOMO = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x",
    "і": "i", "ј": "j", "ѕ": "s", "А": "A", "В": "B", "Е": "E", "К": "K",
    "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X",
})


def scrub_pii_v2(text: str, student_name: str | None = None) -> str:
    """PII для v2: email, паспорта, телефоны (длинные цифровые цепочки), ФИО.

    Проценты, годы и суммы не трогаем — без них поиск по фактам не работает.
    """
    if not text:
        return text
    out = _EMAIL_RE.sub(" ", text)
    out = _PASSPORT_RE.sub(" ", out)

    def _drop_phone(m: re.Match) -> str:
        span = m.group(0)
        digits = sum(ch.isdigit() for ch in span)
        return " " if digits >= 10 or span.lstrip().startswith("+") else span

    out = _LONG_DIGITS_RE.sub(_drop_phone, out)
    if student_name:
        name = student_name.strip()
        if len(name) >= 3:
            out = re.sub(re.escape(name), " ", out, flags=re.IGNORECASE)
            for p in re.split(r"\s+", name):
                if len(p) >= 2:
                    out = re.sub(rf"\b{re.escape(p)}\b", " ", out, flags=re.IGNORECASE)
    out = _FIO_RE.sub(" ", out)
    return re.sub(r"\s{2,}", " ", out).strip()


def build_keyword_query(sentence: str, max_terms: int = 14) -> str:
    """Запрос v2: все числа предложения + 6–10 ключевых слов (без кавычек)."""
    nums = [n.strip() for n in _NUM_TOKEN_RE.findall(sentence) if n.strip()]
    words = re.findall(r"[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ'ʼ-]{4,}", sentence)
    scored: list[tuple[float, int, str]] = []
    for i, w in enumerate(words):
        if w.lower() in _QUERY_STOP:
            continue
        score = (2.0 if w[:1].isupper() else 0.0) + min(len(w), 12) / 10.0
        scored.append((score, i, w))
    scored.sort(key=lambda x: (-x[0], x[1]))
    keywords = [w for _, _, w in sorted(scored[:9], key=lambda x: x[1])]
    return " ".join((nums + keywords)[:max_terms]).strip()


def select_fact_fragments(
    text: str,
    max_fragments: int = 40,
    options: MatchOptions | None = None,
) -> list[str]:
    """Фрагменты v2: приоритет предложениям с цифрами и организациями."""
    opts = options or MatchOptions()
    raw = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    scored: list[tuple[float, int, str]] = []
    for pos, s in enumerate(raw):
        s = re.sub(r"\s+", " ", s).strip(" -–—•\t")
        if not (50 <= len(s) <= 600):
            continue
        low = s.lower()
        if contains_stop_phrase(low) or should_exclude_sentence(s, opts):
            continue
        score = 0.0
        if any(ch.isdigit() for ch in s):
            score += 3.0
        if any(h in low for h in _ORG_HINTS):
            score += 2.0
        if len(s) >= 120:
            score += 1.0
        if score > 0:
            scored.append((score, pos, s))
    scored.sort(key=lambda x: (-x[0], x[1]))
    seen: set[str] = set()
    out: list[str] = []
    for _, _, s in scored:
        key = s[:60].lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
        if len(out) >= max_fragments:
            break
    return out


def serper_search(query: str, api_key: str, count: int = 10) -> list[dict]:
    """Google через Serper. Raises BraveSearchError (совместимые коды ретраев)."""
    if not _HTTPX_OK:
        raise BraveSearchError("httpx unavailable", retryable=False)
    import httpx

    try:
        resp = httpx.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "num": count, "gl": "uz", "hl": "ru"},
            timeout=20,
        )
    except httpx.TimeoutException as exc:
        raise BraveSearchError("serper timeout", retryable=True) from exc
    except httpx.HTTPError as exc:
        raise BraveSearchError(f"serper http error: {exc}", retryable=True) from exc
    if resp.status_code == 429:
        raise BraveSearchError("serper rate limited", status_code=429, retryable=True)
    if resp.status_code in (500, 502, 503, 504):
        raise BraveSearchError(f"serper server {resp.status_code}",
                               status_code=resp.status_code, retryable=True)
    if resp.status_code != 200:
        body = ""
        try:
            body = (resp.text or "")[:200]
        except Exception:  # noqa: BLE001
            pass
        raise BraveSearchError(
            f"serper status {resp.status_code}" + (f": {body}" if body else ""),
            status_code=resp.status_code,
            retryable=False,
        )
    data = resp.json()
    organic = data.get("organic", []) or []
    return [{"url": r.get("link", ""), "title": r.get("title", "")}
            for r in organic if r.get("link")]


def _sanitize_extracted_url(raw: str) -> str:
    """Чистит URL: омоглифы, обрезка приклеенного текста (…2030По, …555Uzbek).

    Кириллицу внутри пути не режем, если дальше ещё URL-хвост (.pdf, %20) —
    иначе ломаются имена вроде …presentation%20УE24%20IFRS.pdf.
    """
    u = (raw or "").translate(_HOMO).strip()
    if "://" not in u and u.startswith("www."):
        u = "https://" + u
    # Приклеенный русский текст после URL (в сносках часто нет пробела)
    m = re.search(r"[А-Яа-яЁёЎўҚқҒғҲҳ]{2,}", u)
    if m:
        rest = u[m.end():]
        if not re.search(r"\.(pdf|html?|docx?|xlsx?)([?#].*)?$|%[0-9A-Fa-f]{2}", rest, re.I):
            u = u[:m.start()]
    u = u.rstrip(".,;:)'\"»]}>\\")
    # …118555Uzbek / …pdfUzbekistan — латинское слово, приклеенное к цифрам
    u = re.sub(r"(\d)([A-Z][A-Za-z]{2,})$", r"\1", u)
    # …/3326242/Stiglitz — фамилия после финального сегмента пути
    u = re.sub(r"/[A-Z][a-z]{3,}$", "/", u)
    # Обрезанные скобки в пути (rus_(SQB_ar2024)
    if u.count("(") != u.count(")"):
        u = u.split("(")[0].rstrip("/_")
    if len(u) < 12 or "://" not in u:
        return ""
    try:
        p = urlparse(u)
        if not p.scheme or not p.netloc or "." not in p.netloc:
            return ""
    except Exception:
        return ""
    return u


def _url_priority(url: str) -> tuple[int, int]:
    """Ниже = раньше: глубокие страницы и PDF важнее «голых» доменов/листингов."""
    try:
        p = urlparse(url)
        host = (p.hostname or "").lower()
        path = p.path or "/"
    except Exception:
        return (9, 0)
    depth = len([x for x in path.split("/") if x])
    is_pdf = path.lower().endswith(".pdf")
    score = 0
    if depth <= 1 and not p.query:
        score += 5  # lex.uz, kfw.de
    if depth <= 2 and path.rstrip("/").endswith(("bankstats", "statistics")):
        score += 2  # листинг без конкретной таблицы
    if is_pdf or depth >= 3 or p.query:
        score -= 3
    # целевые домены Узбекистана — чуть выше
    if any(host == d or host.endswith("." + d) for d in (
        "anhor.uz", "cbu.uz", "stat.uz", "sqb.uz", "ziyonet.uz", "lex.uz",
        "gov.uz", "uza.uz", "kun.uz", "gazeta.uz", "daryo.uz", "euromoney.com",
    )):
        score -= 2
    return (score, -depth)


def extract_reference_urls(text: str, limit: int = 40, per_host: int = 3) -> list[str]:
    """URL из сносок и списка литературы (чистка букв-двойников и склейки со следующим словом).

    Сортировка по приоритету + лимит на хост (иначе sqb.uz забивает все слоты и anhor/cbu отваливаются).
    """
    raw = re.findall(r"(?:https?://|www\.)[^\s)\"'»<>]+", text or "")
    out: list[str] = []
    seen: set[str] = set()
    for m in raw:
        u = _sanitize_extracted_url(m)
        if not u or u in seen:
            continue
        seen.add(u)
        out.append(u)
    out.sort(key=_url_priority)
    if per_host <= 0:
        return out[:limit]
    host_n: dict[str, int] = {}
    diversified: list[str] = []
    deferred: list[str] = []
    for u in out:
        host = (urlparse(u).hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        n = host_n.get(host, 0)
        if n < per_host:
            diversified.append(u)
            host_n[host] = n + 1
        else:
            deferred.append(u)
        if len(diversified) >= limit:
            return diversified[:limit]
    # если лимит не набран — добираем «лишние» с тех же хостов
    for u in deferred:
        if len(diversified) >= limit:
            break
        diversified.append(u)
    return diversified[:limit]


def _norm_words(s: str) -> list[str]:
    s = s.lower().replace("ё", "е")
    s = re.sub(r"[^0-9a-zа-яўқғҳ ]+", " ", s)
    return s.split()


def _numbers_of(s: str) -> set[str]:
    out: set[str] = set()
    for m in re.findall(r"\d+(?:[.,]\d+)?", s):
        v = m.replace(",", ".")
        if "." in v:
            v = v.rstrip("0").rstrip(".")
        if v:
            out.add(v)
    return out


def _find_paraphrase_matches(
    document_text: str,
    page_text: str,
    source_url: str,
    source_title: str,
    threshold: int,
    options: MatchOptions | None = None,
) -> list[MatchResult]:
    """Слой пересказа: предложения с общими числами/редкими словами, rapidfuzz.

    Точными (шингл 8 слов / ratio>=95) не считаем — они ловятся основным путём.
    """
    if not _RAPIDFUZZ_OK:
        return []
    opts = options or MatchOptions()
    # Жёсткие капы: на длинных работах без капа пересказ съедал 8+ минут
    page_text = page_text[:60_000]
    doc_raw = re.split(r"(?<=[.!?])\s+|\n+", document_text)
    page_raw = re.split(r"(?<=[.!?])\s+|\n+", page_text)
    page_info = []
    page_shingles: set[tuple] = set()
    page_words_all = _norm_words(page_text)
    # шинглы только по урезанному тексту страницы
    for i in range(0, max(0, len(page_words_all) - 7), 1):
        page_shingles.add(tuple(page_words_all[i:i + 8]))
        if len(page_shingles) >= 8000:
            break
    for ps in page_raw:
        ps = ps.strip()
        if len(ps) < 50:
            continue
        nums = _numbers_of(ps)
        # только предложения с цифрами — основной сигнал пересказа фактов
        if not nums:
            continue
        pw = _norm_words(ps)
        page_info.append({
            "sent": ps, "nums": nums,
            "rare": {w for w in pw if len(w) >= 6},
        })
        if len(page_info) >= 80:
            break
    if not page_info:
        return []
    matches: list[MatchResult] = []
    doc_candidates = 0
    for sent in doc_raw:
        if doc_candidates >= 50 or len(matches) >= 8:
            break
        s = sent.strip()
        if len(s) < 50 or should_exclude_sentence(s, opts):
            continue
        s_nums = _numbers_of(s)
        if not s_nums:
            continue
        doc_candidates += 1
        sw = _norm_words(s)
        s_rare = {w for w in sw if len(w) >= 6}
        s_shingles = {tuple(sw[i:i + 8]) for i in range(len(sw) - 7)}
        if s_shingles & page_shingles:
            continue  # точное совпадение — не пересказ
        best = 0.0
        for pi in page_info:
            if not (s_nums & pi["nums"]):
                continue
            if len(s_rare & pi["rare"]) < 2:
                continue
            r = _fuzz.token_set_ratio(s, pi["sent"])
            if r > best:
                best = r
                if best >= 94:
                    break
        if best < threshold or best >= 95:
            continue
        start = document_text.find(s)
        if start == -1:
            continue
        matches.append(MatchResult(
            start_char=start,
            end_char=start + len(s),
            matched_text=s[:500],
            source_title=source_title,
            source_url=source_url,
            source_lang=None,
            corpus_doc_id=None,
            match_kind="web_paraphrase",
            score=round(best / 100, 4),
        ))
    return _dedup_matches(matches)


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


def _brave_search_once(query: str, api_key: str, count: int = 5, *, phrase: bool = True) -> list[dict]:
    """Один HTTP-вызов. Raises BraveSearchError on failure."""
    if not _HTTPX_OK:
        raise BraveSearchError("httpx unavailable", retryable=False)
    import httpx

    q = f'"{query[:120]}"' if phrase else query[:400]
    try:
        resp = httpx.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": q, "count": count, "text_decorations": False},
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
        body = ""
        try:
            body = (resp.text or "")[:200]
        except Exception:  # noqa: BLE001
            pass
        raise BraveSearchError(
            f"status {resp.status_code}" + (f": {body}" if body else ""),
            status_code=resp.status_code,
            retryable=False,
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
    phrase: bool = True,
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
            return _brave_search_once(query, api_key, count=count, phrase=phrase)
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

_PDF_MAX_CHARS = 80_000
_PDF_BUDGET_S = 25.0


def _extract_pdf_text(raw: bytes) -> Optional[str]:
    """Текст PDF-источника (ЦБ, госпорталы и библиотеки часто отдают PDF).

    Не дальше _PDF_MAX_CHARS (сравнение всё равно режет страницу до 80k) и
    _PDF_BUDGET_S: годовые отчёты на сотни страниц разбирались по 5–10 мин.
    """
    try:
        import io

        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw))
        t0 = time.perf_counter()
        parts: list[str] = []
        total = 0
        for page in reader.pages:
            if total >= _PDF_MAX_CHARS or time.perf_counter() - t0 > _PDF_BUDGET_S:
                break
            txt = page.extract_text() or ""
            parts.append(txt)
            total += len(txt)
        return "\n".join(parts)
    except Exception:
        return None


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
        ctype = resp.headers.get("content-type", "")
        if "pdf" in ctype or url.lower().split("?")[0].endswith(".pdf"):
            text = _extract_pdf_text(resp.content)
            if text and len(text) > 100:
                _cache_set(url, text)
                return text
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

    v2 = bool(getattr(settings, "WEB_SEARCH_V2_ENABLED", False))
    if not settings.BRAVE_API_KEY and not (v2 and settings.SERPER_API_KEY):
        result.status = "unavailable"
        result.note = WEB_UNAVAILABLE_NOTE
        return result

    try:
        if v2:
            fragments = select_fact_fragments(
                normalized_text,
                max_fragments=settings.WEB_SEARCH_V2_MAX_QUERIES,
                options=opts,
            )
        else:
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
        payment_fail = False
        parallel = max(1, min(8, int(getattr(settings, "WEB_SEARCH_PARALLEL", 4) or 4)))
        if v2:
            parallel = max(parallel, 6)

        queries: list[str] = []
        for fragment in fragments:
            if v2:
                query = scrub_pii_v2(fragment, student_name=student_name)
                for name in title_names:
                    query = scrub_pii_v2(query, student_name=name)
                query = build_keyword_query(query)
                if len(query) >= 10:
                    queries.append(query)
            else:
                query = scrub_pii_for_web(fragment, student_name=student_name)
                for name in title_names:
                    query = scrub_pii_for_web(query, student_name=name)
                if len(query) >= 20:
                    queries.append(query)
        max_q = settings.WEB_SEARCH_V2_MAX_QUERIES if v2 else settings.WEB_SEARCH_MAX_QUERIES
        queries = queries[:max_q]

        # Фаза A: поисковая выдача — кэш последовательно, сеть параллельно
        from concurrent.futures import ThreadPoolExecutor, as_completed

        engine_raw = (settings.WEB_SEARCH_V2_ENGINE or "serper").strip().lower() if v2 else "brave"
        if engine_raw == "both" and settings.SERPER_API_KEY and settings.BRAVE_API_KEY:
            engine = "both"
        elif engine_raw == "serper" and settings.SERPER_API_KEY:
            engine = "serper"
        elif settings.BRAVE_API_KEY:
            engine = "brave"
        elif settings.SERPER_API_KEY:
            engine = "serper"
        else:
            engine = "brave"

        def _cache_key(q: str) -> str:
            return f"{engine}::{q}" if v2 else q

        def _dedup_hits(hits: list[dict]) -> list[dict]:
            seen: set[str] = set()
            out: list[dict] = []
            for h in hits:
                u = (h.get("url") or "").strip()
                if not u or u in seen:
                    continue
                seen.add(u)
                out.append(h)
            return out

        search_by_idx: dict[int, list[dict]] = {}
        pending: dict[int, str] = {}
        for i, q in enumerate(queries):
            cached_hits = _brave_query_cache_get(_cache_key(q))
            if cached_hits is not None:
                search_by_idx[i] = cached_hits
                result.cache_hits += 1
                any_success = True
            else:
                pending[i] = q

        def _search_serper(q: str) -> list[dict]:
            blocked = web_rate_limit.check_and_incr_daily(
                org_id,
                settings.WEB_SEARCH_DAILY_LIMIT_ORG,
                settings.WEB_SEARCH_DAILY_LIMIT_PLATFORM,
            )
            if blocked:
                raise BraveSearchError(f"{blocked} daily quota", retryable=False)
            return serper_search(q, settings.SERPER_API_KEY, count=10)

        def _search_brave(q: str, *, phrase: bool) -> list[dict]:
            return brave_search(
                q, settings.BRAVE_API_KEY, count=10 if v2 else 5,
                org_id=org_id, phrase=phrase,
            )

        def _search(q: str) -> tuple[list[dict], int, int]:
            """(hits, serper_calls, brave_calls). both — параллельно + дедуп URL."""
            serper_n = brave_n = 0
            if engine == "both":
                hits_s: list[dict] = []
                hits_b: list[dict] = []
                err_s: Exception | None = None
                err_b: Exception | None = None

                def _s():
                    nonlocal hits_s, serper_n, err_s
                    try:
                        hits_s = _search_serper(q)
                        serper_n = 1
                    except Exception as exc:  # noqa: BLE001
                        err_s = exc

                def _b():
                    nonlocal hits_b, brave_n, err_b
                    try:
                        hits_b = _search_brave(q, phrase=False)
                        brave_n = 1
                    except Exception as exc:  # noqa: BLE001
                        err_b = exc

                with ThreadPoolExecutor(max_workers=2) as pool:
                    fs, fb = pool.submit(_s), pool.submit(_b)
                    fs.result()
                    fb.result()
                if not hits_s and not hits_b:
                    if isinstance(err_s, BraveSearchError) and "quota" in str(err_s).lower():
                        raise err_s
                    if isinstance(err_b, BraveSearchError):
                        raise err_b
                    if isinstance(err_s, BraveSearchError):
                        raise err_s
                    hits: list[dict] = []
                else:
                    # Serper первым — его ранжирование приоритетнее при дедупе
                    hits = _dedup_hits(list(hits_s) + list(hits_b))
            elif engine == "serper":
                try:
                    hits = _search_serper(q)
                    serper_n = 1
                except BraveSearchError:
                    if not settings.BRAVE_API_KEY:
                        raise
                    hits = _search_brave(q, phrase=False)
                    brave_n = 1
                else:
                    if not hits and settings.BRAVE_API_KEY:
                        try:
                            hits = _search_brave(q, phrase=False)
                            brave_n = 1
                        except BraveSearchError:
                            hits = []
            else:
                try:
                    hits = _search_brave(q, phrase=not v2)
                    brave_n = 1
                except BraveSearchError:
                    if not settings.SERPER_API_KEY:
                        raise
                    hits = _search_serper(q)
                    serper_n = 1
                else:
                    if v2 and not hits and settings.SERPER_API_KEY:
                        try:
                            hits = _search_serper(q)
                            serper_n = 1
                        except BraveSearchError:
                            hits = []
            hits = _dedup_hits(hits)
            _brave_query_cache_set(_cache_key(q), hits)
            return hits, serper_n, brave_n

        if pending:
            with ThreadPoolExecutor(max_workers=parallel) as ex:
                futs = {ex.submit(_search, q): i for i, q in pending.items()}
                for fut in as_completed(futs):
                    i = futs[fut]
                    try:
                        hits, sn, bn = fut.result()
                        search_by_idx[i] = hits
                        result.serper_queries += sn
                        result.brave_queries += bn
                        result.queries_count += sn + bn
                        any_success = True
                    except BraveSearchError as exc:
                        if "quota" in str(exc).lower() and not is_payment_search_error(exc):
                            quota_fail = True
                        else:
                            hard_fail = True
                            if is_payment_search_error(exc):
                                payment_fail = True
                            logger.warning("web_search failed for check fragment: %s", exc)

        # Фаза B: кандидаты-URL (дедуп, кап).
        # v2: сначала сноски/библиография (иначе поиск заполняет слоты и anhor/cbu отваливаются),
        # затем выдача поисковика.
        max_urls = settings.WEB_SEARCH_V2_MAX_URLS if v2 else settings.WEB_SEARCH_MAX_URLS
        bib_cap = 20 if v2 else 0
        total_cap = max_urls + bib_cap if v2 else max_urls
        candidates: list[tuple[str, dict, str]] = []
        seen_urls: set[str] = set()

        if v2:
            for u in extract_reference_urls(normalized_text, limit=bib_cap):
                if u in seen_urls:
                    continue
                try:
                    parsed = urlparse(u)
                    if not parsed.scheme or not parsed.netloc:
                        continue
                except Exception:
                    continue
                seen_urls.add(u)
                candidates.append(("[bibliography]", {"url": u, "title": u}, u))
                if len(candidates) >= bib_cap:
                    break

        for i in range(len(queries)):
            for hit in search_by_idx.get(i) or []:
                url = hit["url"]
                if url in seen_urls or _is_noise_host(url):
                    continue
                try:
                    parsed = urlparse(url)
                    if not parsed.scheme or not parsed.netloc:
                        continue
                except Exception:
                    continue
                seen_urls.add(url)
                candidates.append((queries[i], hit, url))
                if len(candidates) >= total_cap:
                    break
            if len(candidates) >= total_cap:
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
            # Обрезка огромных PDF/страниц — иначе сравнение на 20k-словных работах >6 мин
            page_text = page_text[:_PDF_MAX_CHARS]
            ms = _find_matches_in_page(
                normalized_text,
                page_text,
                source_url=url,
                source_title=hit["title"],
                threshold=settings.WEB_SEARCH_MATCH_THRESHOLD,
                options=opts,
            )
            if v2:
                # пересказ только если точных совпадений мало (экономия CPU)
                if len(ms) < 5:
                    ms = _dedup_matches(ms + _find_paraphrase_matches(
                        normalized_text,
                        page_text,
                        source_url=url,
                        source_title=hit["title"],
                        threshold=settings.WEB_SEARCH_PARAPHRASE_THRESHOLD,
                        options=opts,
                    ))
            if already_covered:
                ms = drop_mostly_covered(ms, already_covered)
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
        result.payment_failed = bool(payment_fail and not any_success)
        if quota_fail and not any_success and not payment_fail:
            result.status = "quota"
            result.note = WEB_QUOTA_NOTE
        elif hard_fail and not any_success and result.matches_found == 0:
            result.status = "unavailable"
            result.note = WEB_PAYMENT_NOTE if payment_fail else WEB_UNAVAILABLE_NOTE
            if payment_fail:
                try:
                    from app.services.search_credits import notify_search_payment_failure

                    notify_search_payment_failure("web_search", str(result.note))
                except Exception:  # noqa: BLE001
                    pass
        elif hard_fail or quota_fail:
            result.status = "degraded"
            result.note = (
                (WEB_PAYMENT_NOTE if payment_fail else WEB_UNAVAILABLE_NOTE)
                if not any_success
                else None
            )
        else:
            result.status = "ok"

    except Exception as exc:
        logger.exception("run_web_search failed: %s", exc)
        result.status = "unavailable"
        result.note = (
            WEB_PAYMENT_NOTE if is_payment_search_error(exc) else WEB_UNAVAILABLE_NOTE
        )
        result.payment_failed = is_payment_search_error(exc)

    return result
