"""Локализация PDF/HTML-отчётов: ru / uz / en по языку работы."""
from __future__ import annotations

from typing import Literal

ReportLang = Literal["ru", "uz", "en"]

_STRINGS: dict[str, dict[ReportLang, str]] = {
    "doc_fallback": {
        "ru": "Документ",
        "uz": "Hujjat",
        "en": "Document",
    },
    "kind_plagiarism": {
        "ru": "Отчёт о совпадениях",
        "uz": "Mosliklar hisoboti",
        "en": "Similarity report",
    },
    "kind_ai": {
        "ru": "Отчёт по ИИ",
        "uz": "SI hisoboti",
        "en": "AI report",
    },
    "kind_flagged": {
        "ru": "Отчёт по обходу",
        "uz": "Chetlab o‘tish hisoboti",
        "en": "Bypass report",
    },
    "check_id": {
        "ru": "ID проверки {sid}",
        "uz": "Tekshiruv ID {sid}",
        "en": "Check ID {sid}",
    },
    "student": {"ru": "Студент", "uz": "Talaba", "en": "Student"},
    "group": {"ru": "Группа", "uz": "Guruh", "en": "Group"},
    "file": {"ru": "Файл", "uz": "Fayl", "en": "File"},
    "checked": {"ru": "Проверено", "uz": "Tekshirildi", "en": "Checked"},
    "student_id": {"ru": "ID студента", "uz": "Talaba ID", "en": "Student ID"},
    "pages": {"ru": "Страниц", "uz": "Sahifalar", "en": "Pages"},
    "words": {"ru": "Слов", "uz": "So‘zlar", "en": "Words"},
    "chars": {"ru": "Символов", "uz": "Belgilar", "en": "Characters"},
    "similarity_label": {
        "ru": "совпадений",
        "uz": "moslik",
        "en": "similarity",
    },
    "similarity_hint": {
        "ru": "Такая часть работы совпадает с другими текстами, повторы засчитаны один раз",
        "uz": "Ishning shu qismi boshqa matnlar bilan mos keladi; takrorlar bir marta hisoblangan",
        "en": "This share of the work matches other texts; repeats are counted once",
    },
    "by_source_type": {
        "ru": "По типу источника",
        "uz": "Manba turiga ko‘ra",
        "en": "By source type",
    },
    "bypass_signs": {
        "ru": "Признаки обхода",
        "uz": "Chetlab o‘tish belgilari",
        "en": "Bypass signs",
    },
    "sources_heading": {
        "ru": "Источники · процент — доля текста работы",
        "uz": "Manbalar · foiz — ish matni ulushi",
        "en": "Sources · percent is share of the work text",
    },
    "no_matches": {
        "ru": "Совпадений не найдено.",
        "uz": "Moslik topilmadi.",
        "en": "No matches found.",
    },
    "inet_sources": {
        "ru": "Интернет-источники: {pct}%",
        "uz": "Internet manbalari: {pct}%",
        "en": "Internet sources: {pct}%",
    },
    "repo_sources": {
        "ru": "База работ: {pct}%",
        "uz": "Ishlar bazasi: {pct}%",
        "en": "Paper database: {pct}%",
    },
    "repo_none": {
        "ru": "База работ: совпадений нет",
        "uz": "Ishlar bazasi: moslik yoʻq",
        "en": "Paper database: no matches",
    },
    "verify": {
        "ru": "Проверить подлинность отчёта: {url}",
        "uz": "Hisobot haqiqiyligini tekshirish: {url}",
        "en": "Verify report authenticity: {url}",
    },
    "work_text": {
        "ru": "Текст работы",
        "uz": "Ish matni",
        "en": "Work text",
    },
    "plagiarism_body_hint": {
        "ru": "Номер у фрагмента — источник из списка на первой странице, цвет подсветки — цвет источника. Цитаты в кавычках и список литературы не исключались",
        "uz": "Fragment yonidagi raqam — birinchi sahifadagi manba; rang — manba rangi. Qo‘shtirnoqdagi iqtiboslar va adabiyotlar ro‘yxati chiqarilmagan",
        "en": "The number marks a source from page one; highlight colour matches the source. Quoted text and the bibliography were not excluded",
    },
    "ai_label": {
        "ru": "похоже на текст ИИ · бета",
        "uz": "SI matniga o‘xshash · beta",
        "en": "looks like AI text · beta",
    },
    "ai_hint": {
        "ru": "Насколько текст по стилю похож на написанный нейросетью. Это оценка вероятности, а не доказательство",
        "uz": "Matn uslubi neyrotarmoq yozganiga qanchalik o‘xshash. Bu ehtimol bahosi, isbot emas",
        "en": "How closely the style matches text written by a neural net. This is a probability score, not proof",
    },
    "ai_paras": {
        "ru": "{pct}% текста · {n} из {total} слов",
        "uz": "{pct}% matn · {n} / {total} so‘z",
        "en": "{pct}% of text · {n} of {total} words",
    },
    "ai_paras_of": {
        "ru": "{n} из {total} слов",
        "uz": "{n} / {total} so‘z",
        "en": "{n} of {total} words",
    },
    "ai_paras_detail": {
        "ru": "{n} из {total} абзацев",
        "uz": "{n} / {total} xatboshi",
        "en": "{n} of {total} paragraphs",
    },
    "sty_cap": {
        "ru": "стилометрия",
        "uz": "stilometriya",
        "en": "stylometry",
    },
    "sty_none": {
        "ru": "нет работ для сравнения",
        "uz": "taqqoslash uchun ish yo‘q",
        "en": "no papers to compare",
    },
    "sty_cap_none": {
        "ru": "стилометрия: нет работ для сравнения",
        "uz": "stilometriya: taqqoslash uchun ish yo‘q",
        "en": "stylometry: no papers to compare",
    },
    "sty_cap_diff": {
        "ru": "стилометрия: отличие от прошлых работ студента",
        "uz": "stilometriya: talabaning oldingi ishlaridan farq",
        "en": "stylometry: difference from the student’s past work",
    },
    "mt_yes": {"ru": "да", "uz": "ha", "en": "yes"},
    "mt_no": {"ru": "нет", "uz": "yo‘q", "en": "no"},
    "mt_cap_yes": {
        "ru": "перегонка через переводчик (любая цепочка языков)",
        "uz": "tarjimon orqali qayta haydash (istalgan tillar)",
        "en": "translator-chain wash (any language hops)",
    },
    "mt_cap_no": {
        "ru": "перегонки через переводчик не видно",
        "uz": "tarjimon orqali haydash belgilari yo‘q",
        "en": "no translator-chain wash signs",
    },
    "warn_title": {
        "ru": "Нужна проверка учителем",
        "uz": "O‘qituvchi tekshiruvi kerak",
        "en": "Teacher review needed",
    },
    "warn_body": {
        "ru": "Оценка ИИ вероятностная и может ошибаться, особенно на коротких и шаблонных текстах. Не используйте её как единственное основание для решения о работе студента.",
        "uz": "SI bahosi ehtimoliy va xato qilishi mumkin, ayniqsa qisqa va shablon matnlarda. Uni talaba ishi bo‘yicha yagona asos sifatida ishlatmang.",
        "en": "The AI score is probabilistic and can be wrong, especially on short or formulaic texts. Do not use it as the sole basis for a decision about the student’s work.",
    },
    "ai_body_hint": {
        "ru": "Голубым подсвечены абзацы, которые по стилю похожи на текст ИИ",
        "uz": "Uslubi SI matniga o‘xshash xatboshilar ko‘k rangda belgilangan",
        "en": "Blue highlights mark paragraphs whose style looks like AI text",
    },
    "flag_quotes": {
        "ru": "Кавычки",
        "uz": "Qo‘shtirnoqlar",
        "en": "Quotes",
    },
    "flag_homoglyph": {
        "ru": "Подмена букв",
        "uz": "Harf almashtirish",
        "en": "Homoglyph substitution",
    },
    "flag_hidden": {
        "ru": "Скрытый текст",
        "uz": "Yashirin matn",
        "en": "Hidden text",
    },
    "flag_invisible": {
        "ru": "Невидимые символы",
        "uz": "Ko‘rinmas belgilar",
        "en": "Invisible characters",
    },
    "flag_spaced": {
        "ru": "Разрядка",
        "uz": "Harf oralig‘i",
        "en": "Letter spacing",
    },
    "bypass_hint": {
        "ru": "Список найденных признаков с уровнем риска. Процент обхода не выводится — смотрите признаки ниже.",
        "uz": "Topilgan belgilar va xavf darajasi. Chetlab o‘tish foizi ko‘rsatilmaydi.",
        "en": "Detected bypass signs with risk level. No bypass percentage is shown.",
    },
    "sev_high": {"ru": "высокий риск", "uz": "yuqori xavf", "en": "high risk"},
    "sev_medium": {"ru": "средний риск", "uz": "o‘rtacha xavf", "en": "medium risk"},
    "sev_low": {"ru": "низкий риск", "uz": "past xavf", "en": "low risk"},
    "none": {"ru": "нет", "uz": "yo‘q", "en": "none"},
    "ai_prob_disclaimer": {
        "ru": "ИИ-оценка — вероятность, не доказательство",
        "uz": "SI bahosi — ehtimollik, isbot emas",
        "en": "AI score is a probability, not proof",
    },
    "type_web": {"ru": "Интернет", "uz": "Internet", "en": "Internet"},
    "type_pub": {"ru": "Публикация", "uz": "Nashr", "en": "Publication"},
    "type_repo": {"ru": "Работа школы", "uz": "Maktab ishi", "en": "School paper"},
    "type_own_index": {
        "ru": "Интернет (индекс Markly)",
        "uz": "Internet (Markly indeks)",
        "en": "Internet (Markly index)",
    },
    "type_web_pl": {"ru": "Интернет", "uz": "Internet", "en": "Internet"},
    "type_pub_pl": {"ru": "Публикации", "uz": "Nashrlar", "en": "Publications"},
    "type_repo_pl": {"ru": "Работы школы", "uz": "Maktab ishlari", "en": "School papers"},
    "type_own_index_pl": {
        "ru": "Интернет (индекс Markly)",
        "uz": "Internet (Markly indeks)",
        "en": "Internet (Markly index)",
    },
    "source_fallback": {"ru": "Источник", "uz": "Manba", "en": "Source"},
    "page_of": {
        "ru": "Стр. {page} из {total}",
        "uz": "{page} / {total}",
        "en": "Page {page} of {total}",
    },
}


def report_lang(check_language: str | None) -> ReportLang:
    """Язык отчёта = язык работы (uz-Latn/uz-Cyrl → uz)."""
    lang = (check_language or "").strip().lower()
    if lang.startswith("uz"):
        return "uz"
    if lang.startswith("en"):
        return "en"
    if lang.startswith("ru"):
        return "ru"
    return "ru"


def t(key: str, lang: ReportLang, **vars: object) -> str:
    forms = _STRINGS.get(key)
    if not forms:
        return key
    s = forms.get(lang) or forms["ru"]
    if vars:
        try:
            return s.format(**vars)
        except (KeyError, ValueError):
            return s
    return s


def source_type_label(source_type: str, lang: ReportLang, *, plural: bool = False) -> str:
    from app.services.report_sources import (
        SOURCE_TYPE_OWN_INDEX,
        SOURCE_TYPE_PUB,
        SOURCE_TYPE_REPO,
        SOURCE_TYPE_WEB,
    )

    key = {
        SOURCE_TYPE_WEB: "type_web_pl" if plural else "type_web",
        SOURCE_TYPE_PUB: "type_pub_pl" if plural else "type_pub",
        SOURCE_TYPE_REPO: "type_repo_pl" if plural else "type_repo",
        SOURCE_TYPE_OWN_INDEX: "type_own_index_pl" if plural else "type_own_index",
    }.get(source_type)
    return t(key, lang) if key else source_type
