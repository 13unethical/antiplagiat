"""Собственный индекс Markly: discover URL + /match шинглов в отчёт."""
from __future__ import annotations

import logging
import re
from typing import Iterable
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")


def _norm_url(url: str) -> str | None:
    u = (url or "").strip()
    if not u:
        return None
    if u.startswith("//"):
        u = "https:" + u
    try:
        p = urlparse(u)
    except Exception:  # noqa: BLE001
        return None
    if p.scheme not in ("http", "https") or not p.netloc or "." not in p.netloc:
        return None
    return u


def collect_index_urls(
    *,
    match_urls: Iterable[str] | None = None,
    reference_urls: Iterable[str] | None = None,
    limit: int = 80,
) -> list[str]:
    """Дедуп URL из совпадений поиска и сносок/литературы."""
    seen: set[str] = set()
    out: list[str] = []
    for raw in list(match_urls or []) + list(reference_urls or []):
        u = _norm_url(raw)
        if not u or u in seen:
            continue
        seen.add(u)
        out.append(u)
        if len(out) >= limit:
            break
    return out


def _own_index_base_and_token() -> tuple[str, str] | None:
    from app.config import settings

    base = (settings.OWN_INDEX_URL or "").rstrip("/")
    token = (settings.OWN_INDEX_TOKEN or "").strip()
    if not base:
        return None
    if base.endswith("/discover"):
        base = base[: -len("/discover")].rstrip("/")
    if not token:
        return None
    return base, token


def _own_index_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Api-Token": token,
        "Content-Type": "application/json",
    }


def push_urls_to_own_index(urls: list[str]) -> dict:
    """POST /discover на OWN_INDEX_URL. Ошибки глотаем — проверка не должна падать."""
    cfg = _own_index_base_and_token()
    if not urls:
        return {"skipped": True, "reason": "disabled_or_empty"}
    if not cfg:
        from app.config import settings

        if (settings.OWN_INDEX_URL or "").strip() and not (settings.OWN_INDEX_TOKEN or "").strip():
            logger.warning("OWN_INDEX_URL set but OWN_INDEX_TOKEN empty — skip")
            return {"skipped": True, "reason": "no_token"}
        return {"skipped": True, "reason": "disabled_or_empty"}

    base, token = cfg
    try:
        import httpx
    except ImportError:
        return {"skipped": True, "reason": "no_httpx"}

    endpoint = f"{base}/discover"
    try:
        resp = httpx.post(
            endpoint,
            headers=_own_index_headers(token),
            json={"urls": urls},
            timeout=8.0,
            verify=False,  # self-signed TLS на index VM
        )
        if resp.status_code >= 400:
            logger.warning("own_index discover HTTP %s: %s", resp.status_code, resp.text[:200])
            return {"ok": False, "status": resp.status_code}
        data = resp.json() if resp.content else {}
        return {
            "ok": True,
            "accepted": data.get("accepted"),
            "rejected": data.get("rejected"),
            "domains": data.get("domains"),
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("own_index discover failed: %s", exc)
        return {"ok": False, "error": str(exc)[:200]}


def fetch_own_index_stats() -> dict:
    """GET /stats с index VM. Для superadmin-прокси; ошибки возвращаем в теле."""
    cfg = _own_index_base_and_token()
    if not cfg:
        from app.config import settings

        if not (settings.OWN_INDEX_URL or "").strip():
            return {"ok": False, "error": "OWN_INDEX_URL not configured"}
        return {"ok": False, "error": "OWN_INDEX_TOKEN not configured"}

    base, token = cfg
    try:
        import httpx
    except ImportError:
        return {"ok": False, "error": "httpx not installed"}

    try:
        resp = httpx.get(
            f"{base}/stats",
            headers=_own_index_headers(token),
            timeout=12.0,
            verify=False,
        )
        if resp.status_code >= 400:
            return {
                "ok": False,
                "status": resp.status_code,
                "error": (resp.text or "")[:300],
            }
        data = resp.json() if resp.content else {}
        if isinstance(data, dict):
            data.setdefault("ok", True)
            return data
        return {"ok": False, "error": "unexpected response"}
    except Exception as exc:  # noqa: BLE001
        logger.warning("own_index stats failed: %s", exc)
        return {"ok": False, "error": str(exc)[:200]}


def _optional_minilm_embeddings(text: str, max_chunks: int = 16) -> list[list[float]]:
    """MiniLM embeddings для Qdrant на index VM. Любая ошибка → []."""
    from app.config import settings

    if not getattr(settings, "OWN_INDEX_SEMANTIC_ENABLED", False):
        return []
    try:
        from app.services.shingles import split_sentences
    except Exception:  # noqa: BLE001
        split_sentences = None  # type: ignore[assignment]
    try:
        from fastembed import TextEmbedding
    except Exception as exc:  # noqa: BLE001
        logger.info("own_index semantic skip (no fastembed): %s", exc)
        return []

    chunks: list[str] = []
    if split_sentences:
        for sent in split_sentences(text):
            s = (sent or "").strip()
            if len(s) >= 40:
                chunks.append(s[:800])
            if len(chunks) >= max_chunks:
                break
    if not chunks:
        words = text.split()
        for i in range(0, min(len(words), 400), 40):
            chunk = " ".join(words[i : i + 60]).strip()
            if len(chunk) >= 40:
                chunks.append(chunk)
            if len(chunks) >= max_chunks:
                break
    if not chunks:
        return []

    model_name = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    try:
        model = TextEmbedding(model_name=model_name)
        vecs = list(model.embed(chunks))
        out: list[list[float]] = []
        for v in vecs:
            arr = list(map(float, v))
            if len(arr) == 384:
                out.append(arr)
        return out
    except Exception as exc:  # noqa: BLE001
        logger.warning("own_index MiniLM embed failed: %s", exc)
        return []


def _fragment_to_matches(
    document_text: str,
    *,
    source_url: str,
    source_title: str,
    fragments: list[dict],
    shingle_score: float,
    covered: set[int] | None,
    match_kind: str,
) -> list:
    """Привязка фрагментов index /match к спанам в тексте работы."""
    from app.services.plagiarism import MatchResult

    try:
        from rapidfuzz import fuzz as _fuzz
    except ImportError:
        _fuzz = None

    matches = []
    sentences = [s for s in _SENT_SPLIT.split(document_text) if len(s.strip()) >= 40]
    if not sentences:
        return matches

    for frag in fragments:
        frag_text = (frag.get("text") or "").strip()
        if len(frag_text) < 30:
            continue
        kind = (frag.get("kind") or "").strip()
        sem_score = frag.get("score")
        best_sent = None
        best_score = 0.0
        if _fuzz is not None:
            for sent in sentences:
                sc = float(_fuzz.token_set_ratio(sent, frag_text))
                if sc > best_score:
                    best_score = sc
                    best_sent = sent
            if best_sent is None or best_score < 62:
                continue
            start = document_text.find(best_sent)
            if start < 0:
                continue
            end = start + len(best_sent)
            if covered and sum(1 for i in range(start, end) if i in covered) > 0.8 * (end - start):
                continue
            mk = "own_index_semantic" if kind == "semantic" or match_kind.endswith("semantic") else "own_index"
            score = round((sem_score if isinstance(sem_score, (int, float)) else best_score / 100.0), 4)
            matches.append(
                MatchResult(
                    start_char=start,
                    end_char=end,
                    matched_text=best_sent[:500],
                    source_title=source_title,
                    source_url=source_url,
                    source_lang=None,
                    corpus_doc_id=None,
                    match_kind=mk,
                    score=max(score, shingle_score),
                )
            )
        else:
            # Без rapidfuzz — точное вхождение куска фрагмента
            needle = frag_text[:120]
            start = document_text.find(needle)
            if start < 0:
                continue
            end = start + len(needle)
            matches.append(
                MatchResult(
                    start_char=start,
                    end_char=end,
                    matched_text=needle[:500],
                    source_title=source_title,
                    source_url=source_url,
                    source_lang=None,
                    corpus_doc_id=None,
                    match_kind="own_index",
                    score=shingle_score,
                )
            )
    return matches


def match_own_index(
    document_text: str,
    language: str | None = None,
    covered: set[int] | None = None,
) -> list:
    """Шинглы (+ опц. MiniLM) → POST /match. Ошибки глотаем → []."""
    del language  # язык пока не уходит в /match
    from app.config import settings
    from app.services.corpus import shingle_hashes
    from app.services.plagiarism import MatchResult

    if not getattr(settings, "OWN_INDEX_MATCH_ENABLED", False):
        return []
    cfg = _own_index_base_and_token()
    if not cfg:
        return []
    text = (document_text or "").strip()
    if len(text.split()) < 20:
        return []

    hashes = shingle_hashes(text)[:1000]
    if not hashes:
        return []

    embeddings = _optional_minilm_embeddings(text)
    base, token = cfg
    try:
        import httpx
    except ImportError:
        return []

    payload = {
        "shingle_hashes": hashes,
        "embeddings": embeddings,
        "top_k": int(getattr(settings, "OWN_INDEX_MATCH_TOP_K", 15) or 15),
        "min_shingle_hits": int(getattr(settings, "OWN_INDEX_MATCH_MIN_HITS", 2) or 2),
        "min_overlap_pct": float(getattr(settings, "OWN_INDEX_MATCH_MIN_OVERLAP_PCT", 0.5) or 0.5),
        "include_fragments": True,
        "max_query_shingles": 1000,
    }
    timeout = float(getattr(settings, "OWN_INDEX_MATCH_TIMEOUT_SEC", 25.0) or 25.0)
    try:
        resp = httpx.post(
            f"{base}/match",
            headers=_own_index_headers(token),
            json=payload,
            timeout=timeout,
            verify=False,
        )
        if resp.status_code >= 400:
            logger.warning("own_index match HTTP %s: %s", resp.status_code, resp.text[:200])
            return []
        data = resp.json() if resp.content else {}
    except Exception as exc:  # noqa: BLE001
        logger.warning("own_index match failed: %s", exc)
        return []

    sources = data.get("sources") or []
    out: list[MatchResult] = []
    for src in sources:
        url = (src.get("url") or "").strip()
        if not url:
            continue
        title = (src.get("title") or url)[:500]
        hits = int(src.get("shingle_hits") or 0)
        pct = float(src.get("shingle_overlap_pct") or 0.0)
        shingle_score = round(min(1.0, max(pct / 100.0, hits / 50.0)), 4)
        frags = src.get("fragments") or []
        frag_dicts = []
        for f in frags:
            if isinstance(f, dict):
                frag_dicts.append(f)
            else:
                frag_dicts.append(
                    {
                        "text": getattr(f, "text", "") or "",
                        "kind": getattr(f, "kind", "") or "",
                        "score": getattr(f, "score", None),
                    }
                )
        if frag_dicts:
            out.extend(
                _fragment_to_matches(
                    text,
                    source_url=url,
                    source_title=title,
                    fragments=frag_dicts,
                    shingle_score=shingle_score,
                    covered=covered,
                    match_kind="own_index",
                )
            )
        elif hits >= 8:
            # Нет фрагментов — пометим один абзац-заглушку по первому предложению,
            # чтобы источник попал в список (доля будет низкой).
            sentences = [s for s in _SENT_SPLIT.split(text) if len(s.strip()) >= 60]
            if not sentences:
                continue
            sent = sentences[0]
            start = text.find(sent)
            if start < 0:
                continue
            out.append(
                MatchResult(
                    start_char=start,
                    end_char=start + len(sent),
                    matched_text=sent[:500],
                    source_title=title,
                    source_url=url,
                    source_lang=None,
                    corpus_doc_id=None,
                    match_kind="own_index",
                    score=shingle_score,
                )
            )

    # Дедуп по (url, start, end)
    out.sort(key=lambda m: m.score, reverse=True)
    kept: list[MatchResult] = []
    seen_spans: set[tuple[str, int, int]] = set()
    for m in out:
        key = (m.source_url or "", m.start_char, m.end_char)
        if key in seen_spans:
            continue
        seen_spans.add(key)
        kept.append(m)
    return kept
