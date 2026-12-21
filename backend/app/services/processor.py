"""
Оркестратор обработки одной проверки.

Порядок обработки:
1. Парсинг файла
2. Flagged-проверки на сыром тексте
3. Нормализация
4. Определение языка
5. Подсчёт слов
6. Антиплагиат (OpenSearch + rapidfuzz)
6b. ИИ-детектор
7. Семантический поиск (Qdrant + BGE-M3)
8. Веб-поиск (Brave Search API)
9. Детектор машинного перевода (heuristic)
10. Стилометрия (сравнение с предыдущими работами)
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from types import SimpleNamespace
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.check import Check, CheckDocument, CheckFlag
from app.models.check_cost import CheckCost
from app.models.match import CheckMatch
from app.models.mt_segment import MTSegment
from app.models.organization import Organization
from app.models.repository_document import RepositoryDocument
from app.models.web_search_hit import WebSearchHit
from app.models.web_search_log import WebSearchLog
from app.services.ai_detector import ai_spans, detect_ai, save_ai_spans
from app.services.flagged import flagged_coverage_percent, run_flagged_checks
from app.services.language import resolve_language
from app.services.match_rules import (
    MatchOptions,
    drop_boilerplate_matches,
    drop_insignificant_matches,
    drop_mostly_covered,
    quote_abuse_report_note,
    similarity_percent_by_words,
    span_coverage_percent,
)
from app.services.mt_detector import detect_mt
from app.services.normalizer import normalize_text
from app.services.parser import parse_file
from app.services.plagiarism import detect_plagiarism
from app.services.repository import index_to_repository
from app.services.semantic_search import detect_semantic_plagiarism
from app.services.stylometry import compute_stylometry
from app.services.web_search import WEB_DEFERRED_NOTE, run_web_search
from app.services.webhook import build_check_payload, fire_webhook

logger = logging.getLogger(__name__)

async def process_check(check_id: uuid.UUID) -> None:
    """Точка входа воркеров: lock от дублей + пропуск уже готовых проверок."""
    from app.services.check_queue import release_check_lock, try_acquire_check_lock

    token = await asyncio.to_thread(try_acquire_check_lock, check_id)
    if token is None:
        return  # другой воркер уже обрабатывает эту проверку

    async def _refresh_lock() -> None:
        from app.services.check_queue import refresh_check_lock

        while True:
            await asyncio.sleep(60)
            await asyncio.to_thread(refresh_check_lock, check_id, token)

    refresher = asyncio.create_task(_refresh_lock())
    try:
        async with AsyncSessionLocal() as db:
            row = (await db.execute(
                select(Check.status).where(Check.id == check_id)
            )).scalar_one_or_none()
            if row == "done":
                has_doc = (await db.execute(
                    select(CheckDocument.id).where(CheckDocument.check_id == check_id)
                )).scalar_one_or_none()
                if has_doc:
                    return  # повторная постановка в очередь уже готовой проверки
        await _process_check_locked(check_id)
    finally:
        refresher.cancel()
        await asyncio.to_thread(release_check_lock, check_id, token)


async def _settle_credits(db, check: Check, word_count: int) -> None:
    """Оценка слов до очереди без OCR могла занизить объём: доплата за длинную работу."""
    from app.services.billing import InsufficientCredits, charge, credits_for_words

    extra = credits_for_words(word_count) - (check.credits_charged or 0)
    if extra <= 0:
        return
    try:
        await charge(db, check.submitted_by, check.id, extra)
        check.credits_charged = (check.credits_charged or 0) + extra
        await db.commit()
    except InsufficientCredits:
        logger.warning("check %s: %d words, extra %d credits not available", check.id, word_count, extra)


async def _process_check_locked(check_id: uuid.UUID) -> None:
    after: Check | None = None
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Check).where(Check.id == check_id))
        check = result.scalar_one_or_none()
        if not check:
            return

        try:
            t0 = time.perf_counter()

            # 1. Парсинг (CPU-bound → выносим в поток)
            t_parse = time.perf_counter()
            parse_result = await asyncio.to_thread(parse_file, check.file_path, check.filename)

            # API: оплачены только выбранные услуги (None = все, как у обычных проверок)
            svc = set(check.api_services.split(",")) if check.api_services else None
            use_ai = svc is None or "ai" in svc
            use_plag = svc is None or "plagiarism" in svc
            use_bypass = svc is None or "bypass" in svc

            # 2. Flagged-проверки на СЫРОМ тексте
            if use_bypass:
                flags = await asyncio.to_thread(
                    run_flagged_checks, parse_result.raw_text, parse_result
                )
            else:
                flags = []

            # 3. Нормализация
            normalized = await asyncio.to_thread(normalize_text, parse_result.raw_text)
            parse_ms = int((time.perf_counter() - t_parse) * 1000)

            # 4. Язык (авто или ручная подсказка ru/uz/en с формы)
            language = await asyncio.to_thread(
                resolve_language, normalized, check.language
            )

            # 5. Слова — тот же tokenizer, что в % ИИ / отчёте
            from app.services.match_rules import word_spans as _word_spans

            word_count = len(_word_spans(normalized))
            if check.billing == "credits":
                await _settle_credits(db, check, word_count)

            # Настройки проверки → детекторы (AUDIT P0-5)
            quote_abuse = any(f.type == "quote_abuse" for f in flags)
            match_opts = MatchOptions(
                exclude_quotes=bool(check.exclude_quotes),
                exclude_bibliography=bool(check.exclude_bibliography),
                min_match_words=int(check.min_match_words or 8),
                quote_abuse=quote_abuse,
            )
            if quote_abuse:
                for flag in flags:
                    if flag.type == "quote_abuse":
                        details = dict(flag.details or {})
                        qp = float(details.get("quoted_percent") or 0)
                        details["note"] = quote_abuse_report_note(qp)
                        details["exclude_quotes_disabled"] = True
                        flag.details = details

            org_q = await db.execute(
                select(Organization).where(Organization.id == check.org_id)
            )
            org = org_q.scalar_one_or_none()
            org_web_on = True if org is None else bool(org.web_search_enabled)

            # 6–8. ИИ-детектор ∥ поиск (корпус → семантика ∥ веб): ИИ — CPU (ONNX),
            # веб — в основном сеть; последовательно 20k слов шли > 10 мин.
            def _ai_detect_and_spans():
                if not use_ai:
                    return SimpleNamespace(model_version="", docmaxxing_windows=0, spans=[]), [], 0
                t0_ai = time.perf_counter()
                # Шапка % ИИ = доля слов в окнах ~200 слов выше порога документа.
                result = detect_ai(normalized, language, score_document=False)
                from app.services.ai_detector import report_ai_spans

                spans, _base = report_ai_spans(normalized, language)
                return result, spans, int((time.perf_counter() - t0_ai) * 1000)

            def _search_chain():
                from concurrent.futures import ThreadPoolExecutor

                if not use_plag:
                    from app.services.plagiarism import PlagiarismResult
                    from app.services.web_search import WebSearchResult

                    zero = {"plagiarism_ms": 0, "semantic_ms": 0, "web_ms": 0, "own_index_ms": 0}
                    return PlagiarismResult(0.0, 0), [], WebSearchResult(), [], zero, 0

                t0_chain = time.perf_counter()
                plag = detect_plagiarism(normalized, language, 10, match_opts)
                t_plag = time.perf_counter()
                shingle_covered = {
                    i for m in plag.matches for i in range(m.start_char, m.end_char)
                }

                def _semantic():
                    res = detect_semantic_plagiarism(
                        normalized, language, shingle_covered, match_opts
                    )
                    return res, time.perf_counter()

                def _web():
                    res = run_web_search(
                        normalized,
                        language,
                        shingle_covered,
                        match_opts,
                        org_id=str(check.org_id),
                        org_web_search_enabled=org_web_on,
                        student_name=check.student_name,
                    )
                    return res, time.perf_counter()

                def _own_index():
                    from app.services.own_index import match_own_index

                    t0 = time.perf_counter()
                    try:
                        res = match_own_index(normalized, language, shingle_covered)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("own_index match in processor: %s", exc)
                        res = []
                    return res, time.perf_counter() - t0

                with ThreadPoolExecutor(max_workers=3) as ex:
                    f_sem, f_web, f_own = (
                        ex.submit(_semantic),
                        ex.submit(_web),
                        ex.submit(_own_index),
                    )
                    semantic, t_sem = f_sem.result()
                    web, t_web = f_web.result()
                    own_matches, own_s = f_own.result()
                semantic_covered = {
                    i for m in semantic for i in range(m.start_char, m.end_char)
                }
                web.matches = drop_mostly_covered(web.matches, semantic_covered)
                kept_excerpts = {(m.matched_text or "")[:500] for m in web.matches}
                web.hits = [h for h in web.hits if h.match_excerpt in kept_excerpts]
                if own_matches:
                    own_matches = drop_mostly_covered(own_matches, semantic_covered)
                t_end = time.perf_counter()
                timings = {
                    "plagiarism_ms": int((t_plag - t0_chain) * 1000),
                    "semantic_ms": int((t_sem - t_plag) * 1000),
                    "web_ms": int((t_web - t_plag) * 1000),
                    "own_index_ms": int(own_s * 1000),
                }
                return plag, semantic, web, own_matches, timings, int((t_end - t0_chain) * 1000)

            (ai_result, ai_span_ranges, ai_ms), (
                plagiarism_result, semantic_matches, web_result, own_matches, stage_ms, search_ms
            ) = await asyncio.gather(
                asyncio.to_thread(_ai_detect_and_spans),
                asyncio.to_thread(_search_chain),
            )
            logger.info(
                "check %s stages: parse=%dms ai=%dms plagiarism=%dms semantic=%dms web=%dms own_index=%dms",
                check_id, parse_ms, ai_ms, stage_ms["plagiarism_ms"],
                stage_ms["semantic_ms"], stage_ms["web_ms"],
                stage_ms.get("own_index_ms", 0),
            )
            # Подсветка = окна ~200 слов с ИИ; переводы аннотаций и литература — вне % ИИ
            from app.services.text_structure import ai_exclude_spans, mask_spans

            excl = ai_exclude_spans(normalized)
            ai_span_ranges = mask_spans(ai_span_ranges, excl)
            try:
                save_ai_spans(check_id, ai_span_ranges)
            except Exception:  # noqa: BLE001
                pass
            flagged_pct = flagged_coverage_percent(parse_result.raw_text, flags)

            all_matches = plagiarism_result.matches + semantic_matches
            if web_result.matches:
                all_matches = all_matches + web_result.matches
            if own_matches:
                all_matches = all_matches + list(own_matches)
            all_matches = await asyncio.to_thread(
                drop_boilerplate_matches, normalized, all_matches
            )
            all_matches = drop_insignificant_matches(normalized, all_matches)
            from app.services.text_structure import drop_header_matches

            all_matches = drop_header_matches(normalized, all_matches)

            # Дневной лимит Brave исчерпан → не молча без веба: отчёт готов
            # по базе, веб-часть уходит в ночную очередь и допишется сама.
            web_deferred = bool(
                getattr(web_result, "quota_exhausted", False)
                or web_result.status == "quota"
            ) and settings.WEB_DEFERRED_ENABLED
            if web_deferred:
                check.web_search_status = "deferred"
                check.web_search_note = WEB_DEFERRED_NOTE
                check.web_deferred_at = datetime.now(timezone.utc)
                check.web_completed_at = None
            else:
                check.web_search_status = web_result.status
                check.web_search_note = web_result.note
                if web_result.status in ("ok", "degraded"):
                    check.web_completed_at = datetime.now(timezone.utc)

            # 8b. Снимок hits для отчёта (воспроизводимость)
            for hit in web_result.hits:
                db.add(
                    WebSearchHit(
                        check_id=check_id,
                        query_text=hit.query_text[:500],
                        url=hit.url[:2000],
                        fetched_at=hit.fetched_at,
                        match_excerpt=(hit.match_excerpt or "")[:500],
                        score=float(hit.score or 0),
                        source_title=(hit.source_title or None),
                    )
                )

            # 8c. В корпус — отпечаток + excerpt, не полный текст страницы
            web_corpus_doc_ids: list[str] = []
            if web_result.corpus_pages:
                import hashlib
                from app.models.corpus import CorpusDocument

                existing_hashes = set(
                    (
                        await db.execute(select(CorpusDocument.content_hash))
                    ).scalars().all()
                )
                for page in web_result.corpus_pages:
                    h = page.content_hash or hashlib.sha256(
                        page.text.encode("utf-8")
                    ).hexdigest()
                    if h in existing_hashes:
                        continue
                    existing_hashes.add(h)
                    doc_id = uuid.uuid5(uuid.NAMESPACE_URL, page.url)
                    web_corpus_doc_ids.append(str(doc_id))
                    db.add(
                        CorpusDocument(
                            id=doc_id,
                            title=(page.title or page.url)[:500],
                            url=page.url[:1000],
                            language=page.language or language or "other",
                            source_type="web",
                            content_hash=h,
                            content=page.text,  # fingerprint + excerpt
                            word_count=len(page.text.split()),
                            opensearch_id=str(doc_id),
                        )
                    )

            # Финальный пересчёт покрытия — по словам, без двойного счёта
            from app.services.report_format import sources_count_for_report

            if all_matches:
                combined_sim = similarity_percent_by_words(normalized, all_matches)
                combined_sources = sources_count_for_report(normalized, all_matches)
            else:
                combined_sim = 0.0
                combined_sources = 0

            # 7. Сохраняем документ
            doc = CheckDocument(
                check_id=check_id,
                raw_text=parse_result.raw_text,
                normalized_text=normalized,
                position_map=parse_result.position_map,
            )
            db.add(doc)

            # Сохраняем флаги
            for flag in flags:
                db.add(
                    CheckFlag(
                        check_id=check_id,
                        type=flag.type,
                        severity=flag.severity,
                        count=flag.count,
                        details=flag.details,
                    )
                )

            # Сохраняем совпадения (шинглы + семантика).
            # Демо example.org и битые corpus_doc_id отбрасываем — иначе FK валит всю проверку.
            from app.models.corpus import CorpusDocument

            wanted_ids = {
                m.corpus_doc_id for m in all_matches if m.corpus_doc_id
            }
            existing_ids: set[uuid.UUID] = set()
            if wanted_ids:
                existing_ids = set(
                    (
                        await db.execute(
                            select(CorpusDocument.id).where(
                                CorpusDocument.id.in_(wanted_ids)
                            )
                        )
                    ).scalars().all()
                )

            kept_matches = []
            for match in all_matches:
                url = (match.source_url or "").lower()
                if "example.org" in url or "example.com" in url:
                    continue
                cid = match.corpus_doc_id if match.corpus_doc_id in existing_ids else None
                kept_matches.append(match)
                db.add(
                    CheckMatch(
                        check_id=check_id,
                        corpus_doc_id=cid,
                        start_char=match.start_char,
                        end_char=match.end_char,
                        matched_text=match.matched_text,
                        source_title=match.source_title,
                        source_url=match.source_url,
                        source_lang=match.source_lang,
                        match_kind=match.match_kind,
                        score=match.score,
                    )
                )

            # Пересчёт % без демо-совпадений (по словам)
            if len(kept_matches) != len(all_matches):
                combined_sim = similarity_percent_by_words(normalized, kept_matches)
                combined_sources = sources_count_for_report(normalized, kept_matches)

            # 9. Детектор машинного перевода
            if use_bypass:
                mt_result = await asyncio.to_thread(detect_mt, normalized, language)
            else:
                mt_result = SimpleNamespace(segments=[], mt_percent=0.0, wash_score=0.0)

            # 10. Стилометрия — только если у автора (student_name) есть прошлые работы.
            # Для API/self без имени студента не сравниваем с чужими проверками аккаунта.
            prev_texts: list[str] = []
            if use_bypass and check.student_name and check.origin in ("teacher", "org"):
                prev_texts_q = await db.execute(
                    select(CheckDocument.normalized_text)
                    .join(Check, Check.id == CheckDocument.check_id)
                    .where(
                        Check.org_id == check.org_id,
                        Check.student_name == check.student_name,
                        Check.id != check_id,
                        Check.status == "done",
                    )
                    .order_by(Check.completed_at.desc())
                    .limit(5)
                )
                prev_texts = [t for t in prev_texts_q.scalars().all() if t]
            # Стилометрия только при явном имени автора и ≥2 прошлых работах
            author = (check.student_name or "").strip()
            if use_bypass and author and prev_texts:
                stylometry_result = await asyncio.to_thread(compute_stylometry, normalized, prev_texts)
            else:
                stylometry_result = SimpleNamespace(score=None)

            # Лог веб-поиска (всегда — в т.ч. disabled/unavailable)
            db.add(WebSearchLog(
                check_id=check_id,
                org_id=check.org_id,
                queries_count=web_result.queries_count,
                urls_fetched=web_result.urls_fetched,
                matches_found=web_result.matches_found,
                status=web_result.status,
                note=web_result.note,
            ))

            # Сохраняем сегменты машинного перевода
            for seg in mt_result.segments:
                db.add(MTSegment(
                    check_id=check_id,
                    start_char=seg.start_char,
                    end_char=seg.end_char,
                    probability=seg.probability,
                    mt_kind=seg.mt_kind,
                ))

            # % ИИ = доля слов тела (аннотации/refs уже вычтены в report_ai_spans)
            from app.services.ai_detector import blank_excluded

            _ai_base = blank_excluded(normalized, excl) if excl else normalized
            from app.services.match_rules import word_spans as _ws_ai
            from app.services.ai_detector import AI_MIN_SCORE_WORDS

            if len(_ws_ai(_ai_base)) < AI_MIN_SCORE_WORDS:
                ai_pct = 0.0
                ai_span_ranges = []
            else:
                ai_pct = span_coverage_percent(_ai_base, ai_span_ranges)
            mt_pct = float(mt_result.mt_percent or 0.0)
            wash = float(getattr(mt_result, "wash_score", 0.0) or 0.0)
            ai_version = str(ai_result.model_version or "")[:50]
            if wash >= 0.40 or mt_pct >= 15.0:
                if "+mt-wash" not in ai_version:
                    # String(50): обрезаем хвост, тег wash сохраняем
                    ai_version = (ai_version[:42].rstrip("+") + "+mt-wash")[:50]

            # Обновляем запись проверки
            check.status = "done"
            check.word_count = word_count
            check.language = language
            check.similarity_percent = combined_sim if use_plag else None
            check.similarity_sources_count = combined_sources if use_plag else None
            check.ai_percent = ai_pct if use_ai else None
            check.ai_model_version = ai_version if use_ai else None
            check.flagged_percent = flagged_pct if use_bypass else None
            check.mt_flag = (mt_pct >= 15.0 or wash >= 0.40) if use_bypass else None
            check.mt_percent = mt_pct if use_bypass else None
            check.stylometry_score = stylometry_result.score
            check.completed_at = datetime.now(timezone.utc)

            # Учёт стоимости (P1-8): Serper и Brave раздельно
            brave_q = int(getattr(web_result, "brave_queries", 0) or 0)
            serper_q = int(getattr(web_result, "serper_queries", 0) or 0)
            # Старый код писал всё в queries_count как Brave — совместимость
            if brave_q == 0 and serper_q == 0 and web_result.queries_count:
                brave_q = int(web_result.queries_count)
            brave_cache = int(getattr(web_result, "cache_hits", 0) or 0)
            dx_windows = int(getattr(ai_result, "docmaxxing_windows", 0) or 0)
            total_ms = int((time.perf_counter() - t0) * 1000)
            cost_usd = (
                brave_q * float(settings.BRAVE_QUERY_COST_USD)
                + serper_q * float(settings.SERPER_QUERY_COST_USD)
                + dx_windows * float(settings.DOCMAXXING_WINDOW_COST_USD)
            )
            db.add(
                CheckCost(
                    check_id=check_id,
                    org_id=check.org_id,
                    brave_queries=brave_q,
                    serper_queries=serper_q,
                    brave_cache_hits=brave_cache,
                    docmaxxing_windows=dx_windows,
                    parse_ms=parse_ms,
                    ai_ms=ai_ms,
                    search_ms=search_ms,
                    total_ms=total_ms,
                    estimated_cost_usd=round(cost_usd, 6),
                )
            )
            await db.commit()

            # Автопополнение own-index: только URL (источники + сноски), без текста работы
            try:
                from app.services.own_index import collect_index_urls, push_urls_to_own_index
                from app.services.web_search import extract_reference_urls

                index_urls = collect_index_urls(
                    match_urls=[m.source_url for m in all_matches if m.source_url],
                    reference_urls=extract_reference_urls(normalized, limit=40),
                )
                if index_urls:
                    await asyncio.to_thread(push_urls_to_own_index, index_urls)
            except Exception:  # noqa: BLE001
                pass

            # Новые веб-документы корпуса — сразу в семантику (статус в БД)
            for _web_doc_id in web_corpus_doc_ids:
                try:
                    from app.services import semantic_index

                    await asyncio.to_thread(
                        semantic_index.index_one_doc, _web_doc_id
                    )
                except Exception:  # noqa: BLE001
                    pass

            if web_deferred:
                from app.services.check_queue import enqueue_web_deferred

                await asyncio.to_thread(enqueue_web_deferred, check_id)

            # Сохранить в репозиторий школы (после коммита, graceful).
            # Самопроверка и API-разработчики (origin=self/api) в базу сравнения не попадают никогда.
            if check.save_to_repository and check.origin not in ("self", "api"):
                repo_doc_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"repo:{check_id}"))
                await asyncio.to_thread(
                    index_to_repository,
                    repo_doc_id,
                    str(check.org_id),
                    check.work_title or check.filename,
                    normalized,
                    language,
                )
                # Save repository metadata
                db.add(RepositoryDocument(
                    id=uuid.UUID(repo_doc_id),
                    org_id=check.org_id,
                    check_id=check_id,
                    submitted_by=check.submitted_by,
                    work_title=check.work_title,
                    student_name=check.student_name,
                    group_name=check.group_name,
                    word_count=word_count,
                    language=language,
                ))
                await db.commit()

            after = check

        except Exception as exc:
            try:
                await db.rollback()
            except Exception:  # noqa: BLE001
                pass
            try:
                import sentry_sdk
                sentry_sdk.capture_exception(exc)
            except Exception:  # noqa: BLE001
                pass
            result = await db.execute(select(Check).where(Check.id == check_id))
            check = result.scalar_one_or_none()
            if not check:
                return
            check.status = "failed"
            check.error_message = str(exc)[:500]
            if check.credits_charged:
                from app.services.billing import refund

                await refund(db, check.id)
                check.credits_charged = 0
            if check.api_cost_sum and check.billing == "api_balance":
                from app.models.user import User

                dev = await db.get(User, check.submitted_by)
                if dev:
                    dev.api_balance_sum += check.api_cost_sum
                check.api_cost_sum = 0
            await db.commit()
            after = check

    # Вне сессии и вне try/failed: webhook/PDF не должны откатывать результат
    if after is not None:
        try:
            await _after_check(after)
        except Exception as exc:  # noqa: BLE001
            print(f"[after_check] {after.id}: {exc}")


async def process_deferred_web_check(check_id: uuid.UUID) -> str:
    """Ночная доводка: веб-поиск для проверки со статусом deferred.

    Отчёт уже готов (status=done); здесь только добавляем веб-совпадения,
    пересчитываем % и помечаем web_completed_at. Возвращает:
    done | quota (снова лимит — остаётся на следующую ночь) |
    retry (веб недоступен — следующая ночь) | skip.
    """
    from datetime import timedelta
    from types import SimpleNamespace

    async with AsyncSessionLocal() as db:
        check = (await db.execute(select(Check).where(Check.id == check_id))).scalar_one_or_none()
        if not check or check.status != "done":
            return "skip"
        stale = (
            check.web_deferred_at is not None
            and datetime.now(timezone.utc) - check.web_deferred_at > timedelta(minutes=30)
        )
        if check.web_search_status == "deferred_processing" and not stale:
            return "skip"
        if check.web_search_status not in ("deferred", "deferred_processing"):
            return "skip"
        # claim: deferred -> deferred_processing (второй воркер увидит и пропустит)
        check.web_search_status = "deferred_processing"
        check.web_deferred_at = datetime.now(timezone.utc)
        await db.commit()

        doc = (await db.execute(
            select(CheckDocument).where(CheckDocument.check_id == check_id)
        )).scalar_one_or_none()
        if not doc:
            check.web_search_status = "deferred"
            await db.commit()
            return "skip"
        normalized = doc.normalized_text
        org = (await db.execute(
            select(Organization).where(Organization.id == check.org_id)
        )).scalar_one_or_none()
        existing = list((await db.execute(
            select(CheckMatch).where(CheckMatch.check_id == check_id)
        )).scalars().all())
        covered = {i for m in existing for i in range(m.start_char, m.end_char)}
        match_opts = MatchOptions(
            exclude_quotes=bool(check.exclude_quotes),
            exclude_bibliography=bool(check.exclude_bibliography),
            min_match_words=int(check.min_match_words or 8),
        )
        web_result = await asyncio.to_thread(
            run_web_search, normalized, check.language or "other", covered, match_opts,
            org_id=str(check.org_id),
            org_web_search_enabled=True if org is None else bool(org.web_search_enabled),
            student_name=check.student_name,
        )

        if getattr(web_result, "quota_exhausted", False) or web_result.status == "quota":
            check.web_search_status = "deferred"
            check.web_search_note = WEB_DEFERRED_NOTE
            check.web_deferred_at = datetime.now(timezone.utc)
            await db.commit()
            return "quota"
        if web_result.status == "unavailable":
            check.web_search_status = "deferred"
            check.web_search_note = WEB_DEFERRED_NOTE
            await db.commit()
            return "retry"

        seen = {(m.start_char, m.end_char, (m.source_url or "")) for m in existing}
        kept = []
        for m in web_result.matches:
            key = (m.start_char, m.end_char, (m.source_url or ""))
            if key in seen:
                continue
            seen.add(key)
            kept.append(m)
            db.add(CheckMatch(
                check_id=check_id, corpus_doc_id=None,
                start_char=m.start_char, end_char=m.end_char,
                matched_text=m.matched_text, source_title=m.source_title,
                source_url=m.source_url, source_lang=m.source_lang,
                match_kind=m.match_kind, score=m.score,
            ))
        for hit in web_result.hits:
            db.add(WebSearchHit(
                check_id=check_id, query_text=hit.query_text[:500],
                url=hit.url[:2000], fetched_at=hit.fetched_at,
                match_excerpt=(hit.match_excerpt or "")[:500],
                score=float(hit.score or 0), source_title=(hit.source_title or None),
            ))
        db.add(WebSearchLog(
            check_id=check_id, org_id=check.org_id,
            queries_count=web_result.queries_count, urls_fetched=web_result.urls_fetched,
            matches_found=web_result.matches_found, status=web_result.status,
            note=web_result.note,
        ))
        all_spans = [SimpleNamespace(start_char=m.start_char, end_char=m.end_char,
                                     source_url=m.source_url, source_title=m.source_title,
                                     match_kind=m.match_kind)
                     for m in existing] + kept
        from app.services.text_structure import drop_header_matches

        all_spans = drop_header_matches(normalized, all_spans)
        if all_spans:
            from app.services.report_format import sources_count_for_report

            check.similarity_percent = similarity_percent_by_words(normalized, all_spans)
            check.similarity_sources_count = sources_count_for_report(normalized, all_spans)
        check.web_search_status = web_result.status
        check.web_search_note = web_result.note
        check.web_completed_at = datetime.now(timezone.utc)
        # Отчёт дописан ночным веб-поиском -> новая версия + уведомление
        from app.services.report_updates import (
            bump_report_version,
            make_report_updated_notification,
        )

        bump_report_version(check)
        db.add(
            make_report_updated_notification(
                check, similarity_percent=check.similarity_percent
            )
        )
        await db.commit()
        after = check

    try:
        await _after_check(after, event="check.web_updated")
    except Exception as exc:  # noqa: BLE001
        print(f"[deferred web] webhook {check_id}: {exc}")
    return "done"


async def _after_check(check: Check, event: str = "check.completed") -> None:
    """Fire LMS webhook and Canvas originality. PDF — только при скачивании."""
    secret: str | None = None
    async with AsyncSessionLocal() as db:
        org_q = await db.execute(select(Organization).where(Organization.id == check.org_id))
        org = org_q.scalar_one_or_none()
        if org:
            secret = org.webhook_secret

    if check.webhook_url:
        await fire_webhook(check.webhook_url, build_check_payload(check), secret=secret, event=event)

    try:
        from app.services.canvas_report import push_originality_report
        await push_originality_report(check)
    except Exception as exc:  # noqa: BLE001
        print(f"[LTI] Canvas originality report failed for {check.id}: {exc}")
