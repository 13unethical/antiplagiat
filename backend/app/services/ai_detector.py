"""
Детектор ИИ-сгенерированного текста — усиленная эвристика (heuristic-v1).

Это НЕ обученная модель: оценка строится на наборе статистических признаков,
характерных для машинного текста, и объединяется логистической функцией.
Поддерживает русский и узбекский (латиница/кириллица). Для production-точности
нужен дообученный XLM-RoBERTa (см. SPEC.md разделы 3–4).

Выход:
  ai_percent     — 0..100, вероятная доля ИИ-текста
  model_version  — версия для аудита
"""
from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass


@dataclass
class AiDetectorResult:
    ai_percent: float
    model_version: str
    spans: list[tuple[int, int]] | None = None
    docmaxxing_windows: int = 0
    # True: язык без замера FPR≤1% — UI не показывает % как основной результат
    experimental: bool = False


_MODEL_VERSION = "heuristic-v1"

# Как в обучении v6: классификатор смотрит окно ~200 слов, не одно предложение.
AI_WINDOW_WORDS = 200
AI_WINDOW_MIN_TAIL = 40
# Хвост длинного текста короче этого не оцениваем: короткий хвост часто даёт ложный плюс.
AI_WINDOW_MIN_WORDS = 120
# Короткий цельный текст от 100 слов оцениваем одним окном. Порог 200 обнулял
# holdout 100–199 слов, хотя модель на них даёт высокий скор.
AI_MIN_SCORE_WORDS = 100


def is_experimental_version(version: str | None) -> bool:
    return bool(version) and "experimental" in str(version).lower()

# Шаблонные академические фразы (ru/uz) — частый маркер ИИ
_AI_PHRASES = [
    r"следует отметить", r"необходимо подчеркнуть", r"таким образом",
    r"на основании вышеизложенного", r"в заключение можно сказать",
    r"данная работа посвящена", r"актуальность (данной )?темы",
    r"в рамках настоящего исследования", r"играет важную роль",
    r"в современном мире", r"стоит отметить, что", r"важно отметить",
    r"с одной стороны", r"с другой стороны", r"кроме того",
    r"shu bilan birga", r"quyidagilarni ta'kidlash", r"xulosa qilib aytish mumkin",
    r"muhim ahamiyatga ega", r"shuni ta'kidlash joizki",
]
_AI_PHRASE_RE = re.compile("|".join(_AI_PHRASES), re.IGNORECASE)

# Связки/дискурсивные маркеры — ИИ любит их расставлять равномерно
_CONNECTIVES = [
    "однако", "таким образом", "следовательно", "кроме того", "поэтому",
    "тем не менее", "в частности", "более того", "в результате", "итак",
    "biroq", "shuningdek", "demak", "bundan tashqari", "natijada",
]
_CONN_RE = re.compile(r"\b(" + "|".join(_CONNECTIVES) + r")\b", re.IGNORECASE)

_WORD_RE = re.compile(r"\w+", re.UNICODE)
_SENT_RE = re.compile(r"[^.!?…]+[.!?…]*")


def _sentences(text: str) -> list[tuple[int, int, str]]:
    out = []
    for m in _SENT_RE.finditer(text):
        s = m.group().strip()
        if len(s) >= 15:
            out.append((m.start(), m.end(), s))
    return out


def _words(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def _ngram_repetition(words: list[str], n: int) -> float:
    """Доля повторяющихся n-грамм (0..1). У ИИ часто выше."""
    if len(words) < n + 1:
        return 0.0
    grams = [" ".join(words[i : i + n]) for i in range(len(words) - n + 1)]
    if not grams:
        return 0.0
    uniq = len(set(grams))
    return 1.0 - uniq / len(grams)


def _logistic(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-z))


def _features(text: str) -> dict[str, float]:
    sents = _sentences(text)
    words = _words(text)
    n_sent = len(sents)
    n_words = len(words)
    if n_sent < 2 or n_words < 40:
        return {}

    # 1. Burstiness: разброс длин предложений (в словах). Низкий → ИИ.
    lens = [len(_words(s)) for _, _, s in sents]
    mean_len = statistics.mean(lens)
    cv = (statistics.pstdev(lens) / mean_len) if mean_len else 1.0

    # 2. Лексическое разнообразие (TTR) на окне 400 слов.
    window = words[:400]
    ttr = len(set(window)) / len(window) if window else 0.0

    # 3. Повторяемость би- и триграмм.
    rep2 = _ngram_repetition(words, 2)
    rep3 = _ngram_repetition(words, 3)

    # 4. Плотность шаблонных фраз (на 1000 слов).
    phrase_hits = len(_AI_PHRASE_RE.findall(text))
    phrase_density = phrase_hits / n_words * 1000

    # 5. Плотность связок (на предложение).
    conn_density = len(_CONN_RE.findall(text)) / n_sent

    # 6. Разнообразие пунктуации: ИИ редко использует …, —, !, ?, ;, скобки.
    punct_kinds = sum(1 for ch in "—…!?;:()«»\"'" if ch in text)
    informal = len(re.findall(r"\.{3}|—|!!|\?!|\bну\b|\bвот\b|\bкстати\b", text, re.IGNORECASE))

    # 7. Средняя длина слова (ИИ чуть «книжнее»).
    avg_word_len = sum(len(w) for w in words) / n_words

    return {
        "cv": cv,
        "ttr": ttr,
        "rep2": rep2,
        "rep3": rep3,
        "phrase_density": phrase_density,
        "conn_density": conn_density,
        "punct_kinds": float(punct_kinds),
        "informal": float(informal),
        "avg_word_len": avg_word_len,
        "n_words": float(n_words),
    }


def _score_from_features(f: dict[str, float]) -> float:
    """Логистическая комбинация признаков → вероятность ИИ (0..1)."""
    if not f:
        return 0.0
    z = -1.8  # по умолчанию склоняемся к «человек»; ИИ нужно «доказать»

    # Шаблонные академические фразы — самый надёжный маркер ИИ.
    z += 0.6 * min(f["phrase_density"], 10)
    # Равномерно расставленные связки.
    z += 1.1 * min(f["conn_density"], 1.5)
    # Низкая вариативность длин предложений (только явно низкая).
    z += 1.8 * max(0.0, (0.42 - min(f["cv"], 0.42)) / 0.42)
    # Повторяемость триграмм.
    z += 3.0 * min(f["rep3"], 0.25)
    # Очень бедная пунктуация.
    z += 0.5 * max(0.0, (3 - f["punct_kinds"]) / 3)
    # Нет неформальных маркеров в длинном тексте.
    if f["informal"] == 0 and f["n_words"] > 200:
        z += 0.4
    # Высокое лексическое разнообразие в длинном тексте — в сторону человека.
    if f["ttr"] > 0.6 and f["n_words"] > 150:
        z -= 0.6

    return _logistic(z)


def is_heuristic_version(version: str | None) -> bool:
    return bool(version) and str(version).startswith("heuristic")


_INTRO_HEAD = re.compile(r"^(введение|кириш|kirish|introduction)$", re.IGNORECASE)
_TOC_HEAD = re.compile(r"^(содержание|оглавление|мундарижа|mundarija|contents|table of contents)$",
                       re.IGNORECASE)
_BIB_HEAD = re.compile(
    r"^(список\s+(использованной\s+|использованных\s+)?(литературы|источников)"
    r"(\s+и\s+литературы)?|библиографический\s+список|библиография|"
    r"фойдаланилган\s+адабиётлар(\s+рўйхати)?|адабиётлар(\s+рўйхати)?|"
    r"foydalanilgan\s+adabiyotlar(\s+ro.?yxati)?|adabiyotlar(\s+ro.?yxati)?|"
    r"references|bibliography|literature)$",
    re.IGNORECASE,
)
_APPENDIX_HEAD = re.compile(r"^(приложени[ея]|иловалар|илова|ilovalar|ilova|appendix|appendices)\b",
                            re.IGNORECASE)
_CAPTION = re.compile(
    r"^(таблица|табл\.|рисунок|рис\.|диаграмма|схема|jadval|rasm|diagramma|table|figure|fig\.)"
    r"\s*[\d.]+|^(источник|составлено|рассчитано|manba|muallif tomonidan)\b",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)
_NUM_TOKEN = re.compile(r"^[\d.,%‰+\-–—()]+$")


def _heading_key(para: str) -> str:
    """«ВВЕДЕНИЕ ........ 3» → «введение»."""
    s = re.sub(r"[.\s…·_]+\d+\s*$", "", para.strip())
    s = re.sub(r"^\s*(глава|bob|chapter)?\s*[\dIVX]+[.)]?\s*", "", s, flags=re.IGNORECASE)
    return s.strip(" .:").lower()


def _is_table_like(para: str) -> bool:
    toks = para.split()
    if not toks:
        return False
    if "\t" in para or para.count("|") >= 2:
        return True
    nums = sum(1 for t in toks if _NUM_TOKEN.match(t))
    return len(toks) <= 60 and nums >= 3 and nums / len(toks) >= 0.4


def ai_body_ranges(text: str) -> list[tuple[int, int]]:
    """Диапазоны «тела» работы для ИИ-детектора.

    Без титула/содержания (всё до настоящего «Введения»), списка литературы,
    приложений, табличных строк, подписей и сносок с URL — на них модель
    тратит время и даёт шум (канцелярит, цифры, библиография).
    """
    paras: list[tuple[int, int, str]] = []
    pos = 0
    for line in (text or "").split("\n"):
        start = pos
        pos += len(line) + 1
        if line.strip():
            paras.append((start, start + len(line), line))
    if not paras:
        return []

    total = len(text)
    begin = 0
    for i, (s, _e, p) in enumerate(paras):
        if s > total * 0.3:
            break
        if not _INTRO_HEAD.match(_heading_key(p)):
            continue
        nxt = paras[i + 1][2] if i + 1 < len(paras) else ""
        if len(nxt.split()) >= 25:
            begin = i + 1
    if begin == 0:
        for i, (s, _e, p) in enumerate(paras):
            if s > total * 0.15:
                break
            if _TOC_HEAD.match(_heading_key(p)):
                j = i + 1
                while j < len(paras) and len(paras[j][2].split()) < 15:
                    j += 1
                begin = j
                break

    end = len(paras)
    for i in range(begin, len(paras)):
        s, _e, p = paras[i]
        if s < total * 0.5 or len(p.split()) > 8:
            continue
        key = _heading_key(p)
        if _BIB_HEAD.match(key) or _APPENDIX_HEAD.match(key):
            end = i
            break

    ranges: list[tuple[int, int]] = []
    for s, e, p in paras[begin:end]:
        if _is_table_like(p) or _CAPTION.match(p.strip()):
            continue
        if _URL_RE.search(p) and len(p.split()) <= 80:
            continue
        if ranges and s - ranges[-1][1] <= 1:
            ranges[-1] = (ranges[-1][0], e)
        else:
            ranges.append((s, e))
    body_words = sum(len(text[a:b].split()) for a, b in ranges)
    if body_words < 0.4 * len(text.split()):
        return [(paras[0][0], paras[-1][1])]
    return ranges


def detect_ai(text: str, language: str = "unknown", score_document: bool = True) -> AiDetectorResult:
    """score_document=False — только версия модели без оконного прохода:
    процесс проверки считает % по окнам ~200 слов (ai_spans)."""
    if not text or len(text.strip()) < 100:
        return AiDetectorResult(ai_percent=0.0, model_version=_MODEL_VERSION)

    # 0. English → DocMaxxing DeBERTa (windowed /score).
    # Без нашего holdout FPR — всегда experimental в UI.
    if language == "en":
        try:
            from app.services.en_ai_detector import detect_en
            en = detect_en(text)
            if en is not None:
                # checks.ai_model_version = String(50): короткая метка, не полный VERSION с сервера
                raw = (en.model_version or "deberta").strip()
                if raw.startswith("docmaxxing-"):
                    raw = raw[len("docmaxxing-") :]
                # auto_20261117_all-202611170747 → auto_20261117
                short = raw.split("_all-", 1)[0][:24] or "deberta"
                ver = f"docmaxxing-{short}+experimental"[:50]
                return AiDetectorResult(
                    ai_percent=en.ai_percent,
                    model_version=ver,
                    spans=list(en.spans or []),
                    docmaxxing_windows=int(getattr(en, "windows", 0) or 0),
                    experimental=True,
                )
        except Exception:  # noqa: BLE001
            pass

    # 1. Обученная ONNX-модель, если настроена (AI_MODEL_DIR).
    try:
        from app.services.ai_model import (
            get_model_info,
            is_experimental_lang,
            predict_ai_percent,
        )
        if score_document:
            ml = predict_ai_percent(text)
        else:
            ml = 0.0 if get_model_info().available else None
        if ml is not None:
            info = get_model_info()
            experimental = is_experimental_lang(language)
            ver = info.version
            if experimental and "experimental" not in ver.lower():
                ver = f"{ver}+experimental"
            return AiDetectorResult(
                ai_percent=ml,
                model_version=ver,
                experimental=experimental,
            )
    except Exception:  # noqa: BLE001
        pass
    # 2. Эвристика heuristic-v1 (fallback).
    f = _features(text)
    if not f:
        return AiDetectorResult(ai_percent=0.0, model_version=_MODEL_VERSION)
    prob = _score_from_features(f)
    return AiDetectorResult(ai_percent=round(prob * 100, 1), model_version=_MODEL_VERSION)


def _sentence_ai_score(sent: str, doc_cv: float) -> float:
    """Оценка одного предложения (0..1) — для подсветки в отчёте."""
    w = _words(sent)
    if len(w) < 6:
        return 0.0
    z = -1.1
    if _AI_PHRASE_RE.search(sent):
        z += 1.7
    if _CONN_RE.search(sent):
        z += 0.9
    z += 2.2 * min(_ngram_repetition(w, 2), 0.3)
    # лёгкий вклад общей равномерности документа
    z += 0.9 * max(0.0, (0.42 - min(doc_cv, 0.42)) / 0.42)
    return _logistic(z)


# Кэш подсветки ИИ — PDF иначе гоняет ONNX по предложениям дважды (~30–60 с).
_AI_SPANS_CACHE: dict[str, list[tuple[int, int]]] = {}
_AI_SPANS_CACHE_MAX = 64


def _ai_spans_disk_path(check_id) -> "Path":
    from pathlib import Path
    from app.config import settings
    return Path(settings.UPLOAD_DIR) / str(check_id) / "ai_spans.json"


def save_ai_spans(check_id, spans: list[tuple[int, int]]) -> None:
    import json
    path = _ai_spans_disk_path(check_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([[int(a), int(b)] for a, b in spans]), encoding="utf-8")


def load_ai_spans(check_id) -> list[tuple[int, int]] | None:
    import json
    path = _ai_spans_disk_path(check_id)
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return [(int(a), int(b)) for a, b in raw]
    except Exception:  # noqa: BLE001
        return None


def _ai_windows(text: str) -> list[tuple[int, int, str]]:
    """Непересекающиеся окна ~200 слов с символьными границами."""
    from app.services.match_rules import word_spans

    spans = word_spans(text)
    if not spans:
        return []
    n = len(spans)
    out: list[tuple[int, int, str]] = []
    i = 0
    while i < n:
        j = min(i + AI_WINDOW_WORDS, n)
        if n - j < AI_WINDOW_MIN_TAIL:
            j = n
        start, end = spans[i][0], spans[j - 1][1]
        out.append((start, end, text[start:end]))
        i = j
    return out


def ai_spans(
    text: str,
    language: str = "unknown",
    check_id=None,
    ranges: list[tuple[int, int]] | None = None,
) -> list[tuple[int, int]]:
    """Char-спаны окон, похожих на ИИ-текст — шапка % и подсветка в отчёте.

    ONNX оценивает окна ~200 слов порогом документа. Иначе — эвристика.
    ranges — оценивать только окна внутри этих диапазонов.
    """
    if check_id is not None:
        disk = load_ai_spans(check_id)
        if disk is not None:
            return disk

    if not text or len(text.strip()) < 100:
        return []
    from app.services.match_rules import word_spans as _ws

    if len(_ws(text)) < AI_MIN_SCORE_WORDS:
        return []

    import hashlib
    cache_key = hashlib.sha256(
        f"{language}\0{ranges}\0{text}".encode("utf-8", errors="ignore")
    ).hexdigest()
    cached = _AI_SPANS_CACHE.get(cache_key)
    if cached is not None:
        return list(cached)

    result = _ai_spans_uncached(text, language, ranges)
    if len(_AI_SPANS_CACHE) >= _AI_SPANS_CACHE_MAX:
        # простой FIFO: выкинуть первый ключ
        _AI_SPANS_CACHE.pop(next(iter(_AI_SPANS_CACHE)), None)
    _AI_SPANS_CACHE[cache_key] = result
    if check_id is not None:
        try:
            save_ai_spans(check_id, result)
        except Exception:  # noqa: BLE001
            pass
    return list(result)


def blank_excluded(text: str, exclude: list[tuple[int, int]]) -> str:
    if not text or not exclude:
        return text
    chars = list(text)
    for s, e in exclude:
        for i in range(max(0, s), min(e, len(chars))):
            if not chars[i].isspace():
                chars[i] = " "
    return "".join(chars)


def report_ai_spans(
    text: str, language: str = "unknown", check_id=None
) -> tuple[list[tuple[int, int]], str]:
    """Спаны для шапки отчёта + база % (без аннотаций/литературы/авторов).

    Если тела меньше одного оцениваемого окна — не обвиняем (пустые спаны).
    """
    from app.services.match_rules import word_spans
    from app.services.text_structure import ai_exclude_spans, mask_spans

    excl = ai_exclude_spans(text or "")
    base = blank_excluded(text or "", excl)
    if len(word_spans(base)) < AI_MIN_SCORE_WORDS:
        return [], base
    spans = ai_spans(text, language, check_id=check_id)
    spans = mask_spans(spans, excl)
    return spans, base


def _ai_spans_uncached(
    text: str, language: str, ranges: list[tuple[int, int]] | None = None
) -> list[tuple[int, int]]:
    if language == "en":
        try:
            from app.services.en_ai_detector import detect_en
            en = detect_en(text)
            if en is not None:
                return en.spans
        except Exception:  # noqa: BLE001
            pass

    windows = _ai_windows(text)
    if ranges is not None:
        windows = [
            w for w in windows
            if any(not (w[1] <= rs or w[0] >= re) for rs, re in ranges)
        ]
    if not windows:
        return []

    # ONNX по окнам ~200 слов (порог документа из calibration.json).
    # Важно: predict_ai_prob по одному — int8-батч даёт другие логиты и ломает %.
    try:
        from app.services.ai_model import doc_threshold_for_lang, predict_ai_prob

        doc_thr = doc_threshold_for_lang(language)
        onnx_spans: list[tuple[int, int]] = []
        used_onnx = False
        for start, end, chunk in windows:
            n_words = len(_words(chunk))
            # Короткий хвост длинного текста пропускаем. Цельный короткий текст — нет.
            if n_words < AI_WINDOW_MIN_WORDS and not (
                len(windows) == 1 and n_words >= AI_MIN_SCORE_WORDS
            ):
                continue
            p = predict_ai_prob(chunk, max_len=512)
            if p is None:
                break
            used_onnx = True
            if p >= doc_thr:
                onnx_spans.append((start, end))
        if used_onnx:
            return onnx_spans
    except Exception:  # noqa: BLE001
        pass

    spans: list[tuple[int, int]] = []
    for start, end, chunk in windows:
        n_words = len(_words(chunk))
        if n_words < AI_WINDOW_MIN_WORDS and not (
            len(windows) == 1 and n_words >= AI_MIN_SCORE_WORDS
        ):
            continue
        feats = _features(chunk)
        if feats and _score_from_features(feats) >= 0.5:
            spans.append((start, end))
    return spans
