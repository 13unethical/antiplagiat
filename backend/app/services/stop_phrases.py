"""
Единый список стоп-/шаблонных фраз для всех слоёв антиплагиата
(шинглы, семантика, веб-поиск). ru + uz.

Короткие заголовки разделов («Кириш», «Xulosa», «Введение») матчятся
только как почти целое предложение, а не как подстрока внутри абзаца.
"""
from __future__ import annotations

import re

# Длинные шаблоны — подстрока в предложении
STOP_PHRASES: tuple[str, ...] = (
    # RU
    "в данной работе",
    "целью данной работы",
    "в ходе работы",
    "данная работа посвящена",
    "в заключение можно сказать",
    "таким образом",
    "следует отметить",
    "необходимо отметить",
    "как известно",
    "в настоящее время",
    "в современных условиях",
    "в соответствии с",
    "на основании вышеизложенного",
    "в связи с этим",
    "можно сделать вывод",
    "актуальность темы",
    "цель работы",
    "задачи исследования",
    "объект исследования",
    "предмет исследования",
    "методология исследования",
    "степень изученности",
    "научная новизна",
    "практическая значимость",
    "структура работы",
    # Подписи/ссылки на таблицы и рисунки, указание источника данных
    "результаты расчета представлены",
    "результаты расчёта представлены",
    "результаты расчетов представлены",
    "результаты расчётов представлены",
    "представлены в таблице",
    "представлены на рисунке",
    "приведены в таблице",
    "приведены на рисунке",
    "представлено в таблице",
    "представлено на рисунке",
    "составлено автором",
    "рассчитано автором",
    "разработано автором",
    "составлено автором на основе",
    "источник: ",
    # UZ
    "ushbu ishda",
    "ushbu tadqiqot",
    "xulosa qilib aytish mumkin",
    "mavzuning dolzarbligi",
    "tadqiqot maqsadi",
    "tadqiqot vazifalari",
    "hozirgi vaqtda",
    "shunday qilib",
    "ta'kidlash kerak",
    "ta’kidlash kerak",
    "yuqoridagilardan kelib chiqib",
    "shunga ko'ra",
    "shunga ko‘ra",
    "muallif tomonidan tuzilgan",
    "muallif tomonidan hisoblangan",
    "muallif ishlanmasi",
    "jadvalda keltirilgan",
    "rasmda keltirilgan",
    "manba: ",
    "муаллиф томонидан тузилган",
    "жадвалда келтирилган",
    "манба: ",
)

# Короткие заголовки — только если предложение ≈ заголовок
_SECTION_HEADINGS: tuple[str, ...] = (
    "введение",
    "заключение",
    "выводы",
    "kirish",
    "xulosa",
    "xulosalar",
    "introduction",
    "conclusion",
)

_HEADING_RE = re.compile(
    r"^\s*(?:" + "|".join(re.escape(h) for h in _SECTION_HEADINGS) + r")\s*\.?\s*$",
    re.IGNORECASE,
)


def contains_stop_phrase(text: str) -> bool:
    lower = (text or "").strip().lower()
    if not lower:
        return False
    if _HEADING_RE.match(lower):
        return True
    return any(ph in lower for ph in STOP_PHRASES)
