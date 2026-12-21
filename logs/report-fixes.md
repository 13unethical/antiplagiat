# report-fixes

Поток: `feature/report-fixes` · worktree `/Users/nazirov/Desktop/antiplagiat-report-fixes` · база `d50a85c`.
Прод, калибровка, `ops/deploy.sh` не трогались. Текст для ИИ не менялся (`AI_PDF_STRUCTURE=false`).

## 2026-12-21

**Сделано**
1. Гомоглифы: латиница внутри кириллицы — флаг `homoglyph`, отчёт пишет «текст не чистый».
2. PDF: строки склеиваются в абзацы на рендере (C654: 286 строк → 37 абзацев). Парсер/ИИ не трогали.
3. Колонтитулы, ISSN, ©, номера страниц исключены из подсчёта совпадений.
4. Обход: экран и PDF — признаки + риск; 60% не показывается, если единственный признак — средний риск цитат. PDF обхода — свой шаблон.
5. Источник с 0% не показывается.
6. Стилометрия без прошлых работ: «нет работ для сравнения».
7. Слова везде через `count_words` / `word_spans` (C654: split 1910 → 2137).

**Тесты:** `backend/tests/test_report_fixes.py` — 7 passed.

**Скрины:** `reports/report-fixes/screens/`.

**Не доделано:** коммит/пуш не делались; кабинет локально не был запущен (localhost:3000 недоступен).

**Трогал:** worktree `feature/report-fixes`; backend report/flagged/parser flag; frontend check page. Прод нет.
