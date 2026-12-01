"""
Обнаружение плагиата по шинглам (Postgres corpus) + rapidfuzz.

Исключения и % совпадений — через match_rules (AUDIT P0-5):
  доля слов без двойного счёта; exclude_quotes / bibliography / min_match_words;
  quote_abuse отключает исключение цитат.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Optional

from app.services import corpus as corpus_service
from app.services.match_rules import (
    MatchOptions,
    should_exclude_sentence,
    similarity_percent_by_words,
)
from app.services.shingles import split_sentences, get_query_windows


@dataclass
class MatchResult:
    start_char: int
    end_char: int
    matched_text: str
    source_title: str
    source_url: Optional[str]
    source_lang: str
    corpus_doc_id: Optional[uuid.UUID]
    match_kind: str  # exact | paraphrase | cross_lingual | web
    score: float


@dataclass
class PlagiarismResult:
    similarity_percent: float
    sources_count: int
    matches: list[MatchResult] = field(default_factory=list)


def detect_plagiarism(
    normalized_text: str,
    language: Optional[str] = None,
    top_k: int = 10,
    options: Optional[MatchOptions] = None,
) -> PlagiarismResult:
    """
    Запускает антиплагиат для нормализованного текста.
    Работает синхронно — вызывать через asyncio.to_thread из async-кода.
    """
    opts = options or MatchOptions()
    if not normalized_text or len(normalized_text.split()) < 10:
        return PlagiarismResult(similarity_percent=0.0, sources_count=0)

    windows = get_query_windows(normalized_text, window_words=30, step_words=15)
    candidate_map: dict[str, dict] = {}

    for window in windows:
        hits = corpus_service.search_similar(window, language=language, top_k=top_k)
        for hit in hits:
            doc_id = hit["doc_id"]
            if doc_id not in candidate_map or hit["score"] > candidate_map[doc_id]["score"]:
                candidate_map[doc_id] = hit

    if not candidate_map:
        return PlagiarismResult(similarity_percent=0.0, sources_count=0)

    try:
        from rapidfuzz import fuzz
        from rapidfuzz import process as rfprocess
    except ImportError:
        return PlagiarismResult(similarity_percent=0.0, sources_count=0)

    query_sentences = split_sentences(normalized_text)
    sentence_positions: list[tuple[int, int]] = []
    pos = 0
    for sent in query_sentences:
        idx = normalized_text.find(sent, pos)
        if idx == -1:
            idx = pos
        sentence_positions.append((idx, idx + len(sent)))
        pos = idx + len(sent)

    all_matches: list[MatchResult] = []

    for candidate in candidate_map.values():
        corpus_text = candidate.get("content", "")
        if not corpus_text:
            continue

        corpus_sentences = split_sentences(corpus_text)
        if not corpus_sentences:
            continue

        source_title = candidate.get("title", "") or ""
        source_url = candidate.get("url") or None
        # Архив вуза — человекочитаемый заголовок
        if source_url and str(source_url).startswith("archive://"):
            from app.services.corpus import archive_display_title

            source_title = archive_display_title(
                year=candidate.get("year"),
                group_name=candidate.get("group_name"),
                work_type=candidate.get("work_type"),
            )

        for q_sent, (start, end) in zip(query_sentences, sentence_positions):
            if should_exclude_sentence(q_sent, opts):
                continue

            best = rfprocess.extractOne(
                q_sent,
                corpus_sentences,
                scorer=fuzz.token_sort_ratio,
                score_cutoff=70,
            )
            if best is None:
                continue

            matched_corpus_sent, score, _ = best
            score_norm = score / 100.0

            exact_score = fuzz.ratio(q_sent, matched_corpus_sent)
            match_kind = "exact" if exact_score >= 90 else "paraphrase"

            raw_id = candidate.get("doc_id", "")
            try:
                corp_doc_id = uuid.UUID(str(raw_id))
            except (ValueError, AttributeError):
                corp_doc_id = None

            all_matches.append(
                MatchResult(
                    start_char=start,
                    end_char=end,
                    matched_text=q_sent[:500],
                    source_title=source_title,
                    source_url=source_url,
                    source_lang=candidate.get("language", "ru"),
                    corpus_doc_id=corp_doc_id,
                    match_kind=match_kind,
                    score=score_norm,
                )
            )

    similarity_percent = similarity_percent_by_words(normalized_text, all_matches)
    sources = {m.source_title for m in all_matches if m.source_title}

    return PlagiarismResult(
        similarity_percent=similarity_percent,
        sources_count=len(sources),
        matches=all_matches,
    )
