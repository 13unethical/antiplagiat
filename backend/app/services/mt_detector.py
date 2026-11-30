"""
Детектор машинной перегонки / MT-wash — heuristic v1.

Ловит не конкретный язык-пивот (ZH/RU/…), а след цепочки
«прогнать через переводчик»: ровная длина предложений, бедный дискурс,
кальки, неестественная гладкость. RU→UZ сигналы сохранены как доп. слой.

Вызывать через asyncio.to_thread из processor.
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field


@dataclass
class MTSegmentResult:
    start_char: int
    end_char: int
    probability: float
    mt_kind: str = "generic"


@dataclass
class MTDetectorResult:
    mt_percent: float  # 0–100
    segments: list[MTSegmentResult] = field(default_factory=list)
    model_version: str = "mt-wash-v1"
    wash_score: float = 0.0  # 0–1 документный сигнал перегонки


_MODEL = "mt-wash-v1"

_RU_LOAN_PATTERN = re.compile(
    r"\b\w+(?:tsiya|siya|izm|izatsiya|ifikatsiya|logiya|grafiya|nomiya|metrika)\b",
    re.IGNORECASE,
)

_CALQUE_PATTERNS_UZ = [
    r"\bko[\''ʻ']rib chiq",
    r"\be[\''ʻ']tibor berish",
    r"\bamalga oshirish",
    r"\bta[\''ʻ']minlash maqsadida",
    r"\bquyidagilarni amalga",
    r"\bta[\''ʻ']kidlash lozim",
    r"\bo[\''ʻ']zaro bog[\''ʻ']liq",
    r"\bhulosa qilib aytganda",
    r"\bshuni ta[\''ʻ']kidlash joiz",
]
_CALQUE_RX_UZ = [re.compile(p, re.IGNORECASE) for p in _CALQUE_PATTERNS_UZ]

# Типичные «переводческие» академические клише после любой перегонки
_WASH_PHRASES = re.compile(
    "|".join(
        [
            r"в современном мире",
            r"следует отметить",
            r"необходимо подчеркнуть",
            r"на основании вышеизложенного",
            r"играет важную роль",
            r"в рамках данного",
            r"можно сделать вывод",
            r"shuni ta[\''ʻ']kidlash",
            r"muhim ahamiyatga ega",
            r"xulosa qilib aytish",
            r"hozirgi kunda",
            r"shu bois",
            r"it is important to note",
            r"in conclusion",
            r"plays an important role",
            r"in today's world",
            r"it should be noted",
        ]
    ),
    re.IGNORECASE,
)

_DISCOURSE_UZ = {
    "ammo", "lekin", "biroq", "shuning uchun", "shuningdek", "bundan tashqari",
    "ya'ni", "masalan", "xususan", "jumladan", "natijada", "garchi", "agar",
}
_DISCOURSE_RU = {
    "однако", "тем не менее", "поэтому", "следовательно", "таким образом",
    "при этом", "в частности", "например", "в результате", "хотя", "если",
}
_DISCOURSE_EN = {
    "however", "therefore", "moreover", "although", "whereas", "meanwhile",
    "for example", "in particular", "nevertheless", "furthermore",
}

_CONJ = {"va", "и", "and", "hem", "yoki", "или", "or", "hamda"}
_WORD_RE = re.compile(r"\w+", re.UNICODE)


def _sentence_split(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if len(s.strip()) > 20]


def _word_count(s: str) -> int:
    return len(_WORD_RE.findall(s))


def _cv(values: list[float]) -> float:
    if len(values) < 3:
        return 1.0
    mean = statistics.mean(values)
    if mean == 0:
        return 1.0
    return statistics.stdev(values) / mean


def _ttr(words: list[str]) -> float:
    if len(words) < 20:
        return 0.5
    window = words[:400]
    return len(set(window)) / len(window)


def _discourse_set(language: str) -> set[str]:
    lang = (language or "").lower()
    if lang.startswith("ru"):
        return _DISCOURSE_RU
    if lang.startswith("en"):
        return _DISCOURSE_EN
    if lang.startswith("uz"):
        return _DISCOURSE_UZ
    return _DISCOURSE_UZ | _DISCOURSE_RU | _DISCOURSE_EN


def _doc_wash_score(text: str, sentences: list[str], language: str) -> float:
    """Документный 0..1: след multi-hop перегонки, язык пивота не важен."""
    if len(sentences) < 4:
        return 0.0
    words = _WORD_RE.findall(text.lower())
    if len(words) < 80:
        return 0.0

    lengths = [float(_word_count(s)) for s in sentences]
    cv = _cv(lengths)
    score = 0.0

    # Сверхровные длины предложений — классика MT/wash
    if cv < 0.22:
        score += 0.35
    elif cv < 0.30:
        score += 0.22
    elif cv < 0.38:
        score += 0.10

    # Средняя длина «учебниковая» (13–22 слова) + низкий CV
    mean_len = statistics.mean(lengths)
    if 13 <= mean_len <= 22 and cv < 0.35:
        score += 0.12

    # Бедный дискурс на длинном тексте
    markers = _discourse_set(language)
    lower = text.lower()
    marker_hits = sum(1 for m in markers if m in lower)
    marker_per_sent = marker_hits / len(sentences)
    if marker_per_sent < 0.15 and len(sentences) >= 6:
        score += 0.18
    elif marker_per_sent < 0.25:
        score += 0.08

    # Клише после перегонки
    wash_hits = len(_WASH_PHRASES.findall(text))
    if wash_hits >= 3:
        score += 0.2
    elif wash_hits >= 1:
        score += 0.1

    # Лексика: после wash часто «среднее» TTR без живых вкраплений
    ttr = _ttr(words)
    informal = len(re.findall(
        r"\b(ну|вот|кстати|типа|aslo|xo['ʻ']p|aha|wow|yeah)\b|\.\.\.|!!",
        text,
        re.IGNORECASE,
    ))
    if 0.35 <= ttr <= 0.55 and informal == 0 and len(words) > 200:
        score += 0.12

    # Мало «живой» пунктуации
    punct_kinds = sum(1 for ch in "—…!?;:()" if ch in text)
    if punct_kinds <= 1 and len(words) > 150:
        score += 0.1

    return min(score, 1.0)


def _score_sentence(sentence: str, language: str) -> tuple[float, str]:
    score = 0.0
    mt_kind = "generic"
    lower = sentence.lower()
    words = sentence.split()
    lang = (language or "").lower()

    if not words:
        return 0.0, mt_kind

    if "uz" in lang:
        loans = len(_RU_LOAN_PATTERN.findall(sentence))
        loan_ratio = loans / len(words)
        if loan_ratio > 0.12:
            score += 0.28
            mt_kind = "ru_to_uz"
        elif loan_ratio > 0.06:
            score += 0.14

        calques = sum(1 for rx in _CALQUE_RX_UZ if rx.search(lower))
        if calques >= 2:
            score += 0.28
            mt_kind = "ru_to_uz"
        elif calques == 1:
            score += 0.14

    if _WASH_PHRASES.search(sentence):
        score += 0.22
        if mt_kind == "generic":
            mt_kind = "wash"

    if len(words) >= 12:
        markers = _discourse_set(language)
        if not any(m in lower for m in markers):
            score += 0.12

    comma_count = sentence.count(",")
    if len(words) >= 18 and comma_count == 0:
        score += 0.1
    if len(words) >= 10 and comma_count / len(words) > 0.25:
        score += 0.08

    conj_count = sum(1 for w in words if w.lower() in _CONJ)
    if conj_count / max(len(words), 1) > 0.1:
        score += 0.1

    # Очень «ровное» предложение средней длины без эмоции
    if 14 <= len(words) <= 24 and not re.search(r"[!?…]|—", sentence):
        score += 0.08
        if mt_kind == "generic":
            mt_kind = "wash"

    return min(score, 1.0), mt_kind


def detect_mt(text: str, language: str = "unknown") -> MTDetectorResult:
    sentences = _sentence_split(text)
    if not sentences:
        return MTDetectorResult(mt_percent=0.0, model_version=_MODEL)

    wash = _doc_wash_score(text, sentences, language)
    lengths = [float(_word_count(s)) for s in sentences]
    cv = _cv(lengths)
    doc_uniformity_bonus = max(0.0, (0.35 - cv) / 0.35) * 0.22
    wash_bonus = wash * 0.25

    segments: list[MTSegmentResult] = []
    flagged = 0
    pos = 0
    for sent in sentences:
        idx = text.find(sent, pos)
        if idx == -1:
            pos = min(pos + len(sent) + 5, len(text))
            continue
        end = idx + len(sent)

        prob, mt_kind = _score_sentence(sent, language)
        prob = min(prob + doc_uniformity_bonus + wash_bonus, 1.0)

        # Ниже порог при сильном документном wash
        threshold = 0.28 if wash >= 0.35 else 0.32
        if prob >= threshold:
            flagged += 1
            if wash >= 0.4 and mt_kind == "generic":
                mt_kind = "wash"
            segments.append(MTSegmentResult(
                start_char=idx,
                end_char=end,
                probability=round(prob, 3),
                mt_kind=mt_kind,
            ))
        pos = end

    mt_percent = round(flagged / len(sentences) * 100, 1) if sentences else 0.0
    # Документный wash поднимает процент, даже если сегментов мало
    if wash >= 0.45:
        mt_percent = max(mt_percent, round(25 + wash * 55, 1))
    elif wash >= 0.30:
        mt_percent = max(mt_percent, round(15 + wash * 40, 1))

    mt_percent = min(mt_percent, 100.0)

    return MTDetectorResult(
        mt_percent=mt_percent,
        segments=segments,
        model_version=_MODEL,
        wash_score=round(wash, 3),
    )


def ai_floor_from_mt(mt_percent: float, wash_score: float = 0.0) -> float:
    """
    Пол AI при следе перегонки: метод wash не должен давать «чистый» отчёт.
    """
    # Нужен явный MT% или сильный документный wash — иначе человеческий текст не трогаем
    if mt_percent < 20 and wash_score < 0.40:
        return 0.0
    strength = max(mt_percent, wash_score * 100.0)
    floor = 38.0 + 0.55 * strength
    if wash_score >= 0.45 or mt_percent >= 30:
        floor = max(floor, 55.0)
    if wash_score >= 0.60 or mt_percent >= 50:
        floor = max(floor, 68.0)
    return round(min(floor, 88.0), 1)
