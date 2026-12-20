"""Общая логика источников для PDF/DOCX/HTML отчётов Markly."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

# Цвета источников (номер → badge / светлая подсветка)
SOURCE_BADGE = ["C2185B", "2459C9", "0B7A4B", "6D3FD4", "B45309", "0E7490"]
SOURCE_HL = ["FCE1EC", "DCE6FB", "D3F0E1", "E8DFFB", "FBE8D3", "D3EEF4"]
AI_HL = "D6E4FF"

SOURCE_TYPE_WEB = "web"
SOURCE_TYPE_PUB = "publication"
SOURCE_TYPE_REPO = "repo"
SOURCE_TYPE_OWN_INDEX = "own_index"

SOURCE_TYPE_LABEL = {
    SOURCE_TYPE_WEB: "Интернет",
    SOURCE_TYPE_PUB: "Публикация",
    SOURCE_TYPE_REPO: "Работа школы",
    SOURCE_TYPE_OWN_INDEX: "Интернет (индекс Markly)",
}

SOURCE_TYPE_LABEL_PLURAL = {
    SOURCE_TYPE_WEB: "Интернет",
    SOURCE_TYPE_PUB: "Публикации",
    SOURCE_TYPE_REPO: "Работы школы",
    SOURCE_TYPE_OWN_INDEX: "Интернет (индекс Markly)",
}


def resolve_source_type(match_kind: str | None, source_url: str | None) -> str:
    url = (source_url or "").strip()
    kind = (match_kind or "").strip()
    if kind in ("own_index", "own_index_exact", "own_index_semantic"):
        return SOURCE_TYPE_OWN_INDEX
    if kind in ("web", "web_paraphrase"):
        return SOURCE_TYPE_WEB
    if kind == "repo" or url.startswith("repo://"):
        return SOURCE_TYPE_REPO
    if url.startswith("http://") or url.startswith("https://"):
        # Веб-поиск всегда match_kind=web; http у корпуса → публикация
        if kind in ("exact", "paraphrase", "cross_lingual", "near", "semantic", ""):
            return SOURCE_TYPE_PUB
        return SOURCE_TYPE_WEB
    return SOURCE_TYPE_PUB


def source_group_key(source_url: str | None, source_title: str | None) -> str:
    url = (source_url or "").strip()
    title = (source_title or "").strip()
    return url or title or "unknown"


def display_domain(source_url: str | None, source_title: str | None) -> str:
    """Домен без www. или заголовок (для repo / без URL)."""
    url = (source_url or "").strip()
    title = (source_title or "").strip() or "Источник"
    if not url or url.startswith("repo://") or url.startswith("file://"):
        return title
    try:
        host = urlparse(url).netloc or url
    except Exception:
        host = url
    if host.lower().startswith("www."):
        host = host[4:]
    return host or title


def source_badge_color(num: int) -> str:
    return SOURCE_BADGE[(max(1, num) - 1) % len(SOURCE_BADGE)]


def source_hl_color(num: int) -> str:
    return SOURCE_HL[(max(1, num) - 1) % len(SOURCE_HL)]


@dataclass
class SourceRow:
    num: int
    key: str
    source_type: str
    domain: str
    title: str
    url: str | None
    share_percent: float  # доля текста работы
    badge: str
    highlight: str
    fragment: str = ""  # совпавший фрагмент (для <1% / отладки)


def _largest_remainder_ints(weights: list[float], total: int) -> list[int]:
    """Целые проценты, сумма = total."""
    if not weights or total <= 0:
        return [0] * len(weights)
    s = sum(weights) or 1.0
    raw = [w / s * total for w in weights]
    floors = [int(x) for x in raw]
    rem = total - sum(floors)
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - floors[i]), reverse=True)
    for i in order[:rem]:
        floors[i] += 1
    return floors


def build_source_rows(text: str, matches: list) -> list[SourceRow]:
    """Группировка по источнику + доля символов (эксклюзивно, длиннее побеждает)."""
    n = len(text or "")
    if n <= 0 or not matches:
        return []

    # owner[i] = (key, match_len)
    owner: list[tuple[str, int] | None] = [None] * n
    meta: dict[str, dict] = {}

    for m in matches:
        url = getattr(m, "source_url", None)
        title = getattr(m, "source_title", None) or "Источник"
        kind = getattr(m, "match_kind", None)
        st = getattr(m, "source_type", None) or resolve_source_type(kind, url)
        key = source_group_key(url, title)
        start = max(0, int(getattr(m, "start_char", 0)))
        end = min(n, int(getattr(m, "end_char", 0)))
        if end <= start:
            continue
        length = end - start
        frag = (text or "")[start:end]
        if key not in meta:
            meta[key] = {
                "source_type": st,
                "title": title,
                "url": url,
                "max_len": length,
                "fragment": frag[:240],
            }
        else:
            if length > meta[key]["max_len"]:
                meta[key]["max_len"] = length
                meta[key]["fragment"] = frag[:240]
            if not meta[key]["url"] and url:
                meta[key]["url"] = url
            if title and (not meta[key]["title"] or len(title) > len(meta[key]["title"])):
                meta[key]["title"] = title

        for i in range(start, end):
            cur = owner[i]
            if cur is None or length > cur[1]:
                owner[i] = (key, length)

    counts: dict[str, int] = {}
    for cell in owner:
        if cell is None:
            continue
        counts[cell[0]] = counts.get(cell[0], 0) + 1

    if not counts:
        return []

    covered = sum(counts.values())
    overall = int(round(100.0 * covered / n))
    keys_sorted = sorted(counts.keys(), key=lambda k: (-counts[k], k))
    weights = [float(counts[k]) for k in keys_sorted]
    ints = _largest_remainder_ints(weights, overall)

    # Источник с 0% после округления не показываем (иначе zenodo «0%» без фрагмента).
    # Если overall=0, но покрытие есть — оставляем с share 0 и фрагментом для «<1%».
    rows: list[SourceRow] = []
    num = 0
    for idx, key in enumerate(keys_sorted):
        share = float(ints[idx])
        info = meta.get(key, {})
        if share <= 0 and overall > 0:
            continue
        if share <= 0 and overall == 0 and not info.get("fragment"):
            continue
        num += 1
        url = info.get("url")
        title = info.get("title") or "Источник"
        st = info.get("source_type") or SOURCE_TYPE_PUB
        rows.append(SourceRow(
            num=num,
            key=key,
            source_type=st,
            domain=display_domain(url, title),
            title=title,
            url=url if url and (url.startswith("http://") or url.startswith("https://")) else None,
            share_percent=share,
            badge=source_badge_color(num),
            highlight=source_hl_color(num),
            fragment=str(info.get("fragment") or ""),
        ))
    return rows


def type_breakdown(rows: list[SourceRow]) -> dict[str, float]:
    """Сумма долей по типу источника."""
    out = {
        SOURCE_TYPE_WEB: 0.0,
        SOURCE_TYPE_PUB: 0.0,
        SOURCE_TYPE_REPO: 0.0,
        SOURCE_TYPE_OWN_INDEX: 0.0,
    }
    for r in rows:
        out[r.source_type] = out.get(r.source_type, 0.0) + r.share_percent
    return out


def source_num_map(rows: list[SourceRow]) -> dict[str, int]:
    return {r.key: r.num for r in rows}


def exclusive_highlight_spans(
    text: str, matches: list
) -> list[tuple[int, int, str, str, int | None]]:
    """Непересекающиеся спаны: каждый символ — у самого длинного совпадения.

    Возвращает (start, end, highlight_hex, label, source_num).
    """
    rows = build_source_rows(text, matches)
    if not rows or not text:
        return []
    num_by_key = source_num_map(rows)
    color_by_num = {r.num: r.highlight for r in rows}
    label_by_num = {r.num: f"{r.num}. {r.domain}" for r in rows}

    n = len(text)
    owner: list[tuple[str, int] | None] = [None] * n
    for m in matches:
        url = getattr(m, "source_url", None)
        title = getattr(m, "source_title", None) or "Источник"
        key = source_group_key(url, title)
        if key not in num_by_key:
            continue
        start = max(0, int(getattr(m, "start_char", 0)))
        end = min(n, int(getattr(m, "end_char", 0)))
        if end <= start:
            continue
        length = end - start
        for i in range(start, end):
            cur = owner[i]
            if cur is None or length > cur[1]:
                owner[i] = (key, length)

    spans: list[tuple[int, int, str, str, int | None]] = []
    i = 0
    while i < n:
        cell = owner[i]
        if cell is None:
            i += 1
            continue
        key = cell[0]
        j = i + 1
        while j < n and owner[j] is not None and owner[j][0] == key:
            j += 1
        num = num_by_key[key]
        spans.append((i, j, color_by_num[num], label_by_num[num], num))
        i = j
    return spans


def estimate_pages(chars: int, page_count: int | None = None) -> int:
    if page_count and page_count > 0:
        return page_count
    return max(1, (chars + 1799) // 1800)


def expand_spans_to_paragraphs(text: str, spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Если в абзаце/окне ≥~90 слов есть ИИ-фрагмент — помечаем весь блок."""
    if not text or not spans:
        return []
    from app.services.text_structure import windows_for_ai

    windows = windows_for_ai(text, min_words=90)
    if not windows:
        # fallback: абзацы по пустым строкам
        from app.services.text_structure import paragraphs_with_spans

        windows = [(s, e, t) for s, e, t in paragraphs_with_spans(text)]
    hit: list[tuple[int, int]] = []
    for ps, pe, _t in windows:
        if any(not (e <= ps or s >= pe) for s, e in spans):
            hit.append((ps, pe))
    return hit


def count_ai_paragraphs(text: str, ai_span_ranges: list[tuple[int, int]]) -> tuple[int, int]:
    """(ai_paragraphs, total_paragraphs) — те же окна, что для подсветки."""
    if not text:
        return 0, 0
    from app.services.text_structure import windows_for_ai, paragraphs_with_spans

    windows = windows_for_ai(text, min_words=90)
    if not windows:
        windows = [(s, e, t) for s, e, t in paragraphs_with_spans(text)]
    if not windows:
        return 0, 0
    ai = 0
    for ps, pe, _t in windows:
        for s, e in ai_span_ranges:
            if e > ps and s < pe:
                ai += 1
                break
    return ai, len(windows)


def count_ai_words(text: str, ai_span_ranges: list[tuple[int, int]]) -> tuple[int, int]:
    """(ai_words, total_words) — та же база, что span_coverage_percent / главный % ИИ."""
    from app.services.match_rules import _CharSpan, covered_word_indices, word_spans

    if not text:
        return 0, 0
    words = word_spans(text)
    if not words:
        return 0, 0
    covered = covered_word_indices(
        text, [_CharSpan(s, e) for s, e in ai_span_ranges]
    )
    return len(covered), len(words)
