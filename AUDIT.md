# AUDIT.md — технический аудит Markly (антиплагиат + ИИ-детектор)

Дата аудита: 2026-11-30  
Объект: `/Users/nazirov/Desktop/antiplagiat`  
Метод: только чтение кода и документов (`SPEC.md`, `PROJECT_STATUS.md`, `OPS_AI_DETECTOR.md`, сервисы, API, фронт). Код не менялся.

---

## 1. Карта проекта

### Стек (факт по коду)

| Слой | Технология | Где |
|---|---|---|
| Backend | FastAPI + SQLAlchemy 2 async + asyncpg + Alembic | `backend/app/` |
| Frontend | Next.js App Router + TypeScript + Tailwind | `frontend/src/` |
| БД | PostgreSQL 16 | `docker-compose.yml` → `postgres` |
| Auth | JWT (access/refresh) + bcrypt; API-ключ школы (`X-API-Key`) | `core/security.py`, `api/deps.py` |
| Точный поиск | **In-memory шинглы + Postgres `corpus_documents`**, не OpenSearch-клиент | `services/corpus.py` |
| Семантика | Qdrant (URL или локальный path) + fastembed | `services/embedder.py`, `semantic_search.py` |
| Веб-поиск | Brave Search API + trafilatura + rapidfuzz | `services/web_search.py` |
| ИИ | ONNX (RU/UZ) / DocMaxxing HTTP (EN) / heuristic fallback | `ai_detector.py`, `ai_model.py`, `en_ai_detector.py` |
| Очередь | Redis list + `worker_checks.py`; fallback `BackgroundTasks` | `check_queue.py`, `checks.py` |
| Файлы | локальный `UPLOAD_DIR` (`./uploads`) | `config.py`, `checks.py` |
| LMS | LTI 1.3 + Moodle plagiarism plugin + Canvas originality | `api/v1/lti.py`, `integrations/` |

**Важно:** `docker-compose.yml` поднимает **OpenSearch**, а `PROJECT_STATUS.md` / docstring в `plagiarism.py` всё ещё говорят про OpenSearch/BM25. Фактический индекс — `_CACHE` в `corpus.py` («без Docker/OpenSearch»). OpenSearch в админ-status пингуется (`admin.py` → `localhost:9200`), но пайплайн к нему не ходит. Дефолтный `EMBED_MODEL` в `config.py` — `paraphrase-multilingual-MiniLM-L12-v2`, не BGE-M3 (BGE упоминается в доках).

### Структура

```
antiplagiat/
├── SPEC.md, PROJECT_STATUS.md, OPS_AI_DETECTOR.md, README.md, DEPLOY.md
├── docker-compose.yml          # postgres, opensearch, qdrant; backend/frontend --profile prod
├── start.sh / stop.sh
├── integrations/moodle, canvas
├── backend/
│   ├── app/main.py, config.py, database.py
│   ├── app/api/v1/             # auth, checks, org, admin, invitations, corpus, groups, lti
│   ├── app/services/           # processor + parse/flag/norm/plagiarism/web/ai/mt/...
│   ├── app/models/, schemas/, alembic/
│   ├── worker_checks.py, ml/   # обучение/оценка/экспорт ONNX
│   └── app/ml_model/           # локальные веса ONNX (в .gitignore)
└── frontend/src/app/           # login, invite, verify, (app)/checks|admin|super|...
```

### Как запускается

- Dev: `./start.sh` → docker postgres/opensearch/qdrant → uvicorn `:8000` + `npm run dev` `:3000` (см. `README.md` / `CLAUDE.md`).
- Prod: `docker compose --profile prod up` (backend/frontend).
- Очередь: при наличии Redis — `enqueue_check` + отдельный `python worker_checks.py`; иначе `BackgroundTasks` в том же процессе API (`checks.create_check`).
- **Redis в `docker-compose.yml` отсутствует.**

### Очереди / фоновые задачи

| Механизм | Статус |
|---|---|
| Redis BRPOP worker | Реализован (`worker_checks.py`), опционален |
| Celery/Arq из SPEC | Не реализовано |
| Reclaim stuck `processing` | Есть на startup API и в worker |

### SPEC.md ↔ реализация

| Функция (SPEC) | Статус | Где в коде |
|---|---|---|
| Роли superadmin / school_admin / teacher | ✅ | `api/deps.py`, модели `User` |
| Лимит 10 учителей на бэкенде | ✅ | `org.py` `_get_seat_counts`, invite/create |
| Месячная квота org + personal_quota | ✅ | `checks.create_check`; `valid_until` → 403; предупреждение school_admin за 14 дн. |
| Парсинг docx/pdf + OCR + position_map | ✅ / ⚠️ | `parser.py` (OCR есть; флаг OCR в отчёт не пишется) |
| Flagged до нормализации | ✅ частично | `flagged.py` + `parser` hidden; нет PDF layer / OCR-only flag / синонимайзер |
| Нормализация NFC/апострофы/гомоглифы | ✅ | `normalizer.py` |
| Язык uz-Latn/uz-Cyrl/ru (+en) | ⚠️ эвристика | `language.py` (не fastText/GlotLID) |
| Шинглы + корпус | ✅ (in-memory) | `corpus.py`, `plagiarism.py` |
| OpenSearch BM25 / MinHash+LSH | ❌ (док устарел) | compose есть, клиент поиска нет |
| Исключения цитат/библио/шаблонов | ⚠️ | hardcoded в `plagiarism._is_excluded`; флаги формы `exclude_*` **не влияют на пайплайн** |
| Семантика / cross-lingual | ✅ | `semantic_search.py`, `embedder.py` |
| Brave live search + кэш + корпус | ✅ / ⚠️ | `web_search.py`; нет 429/ретраев/QPS |
| Репозиторий школы + маскировка чужой org | ✅ | `repository.py`, `_apply_match_filters` |
| Сравнение внутри группы явно | ❌ | только общий корпус/repo; нет group-scoped compare |
| Архив вуза пакетной загрузкой | ❌ | не найдено |
| ИИ: XLM-R / mDeBERTa + FPR≤1% | ⚠️ | ONNX DistilBERT в `ml_model` + train/eval; в проде зависит от `AI_MODEL_DIR` |
| EN AI DocMaxxing | ✅ | `en_ai_detector.py` |
| MT-детектор | ⚠️ heuristic | `mt_detector.py` |
| Стилометрия по студенту | ⚠️ | сравнивает с работами **того же `submitted_by` (учитель)**, не студента (`processor.py`) |
| Отчёты PDF/DOCX/JSON/text + verify QR | ✅ | `checks.py`, `html_pdf.py`, `/verify` |
| Side-by-side сравнение | ❌ UI | отчёт показывает matches + подсветку, не side-by-side |
| Dispute API + UI | ✅ | `POST .../dispute`, UI в `checks/[id]/page.tsx` |
| API-ключ hash + rotate | ✅ | `models/api_key.py`, `org.py` |
| Webhooks | ✅ | `webhook.py`, `processor._after_check` |
| Moodle / Canvas / LTI | ✅ каркас | `integrations/`, `api/v1/lti.py` |
| SSO вуза (SAML/OIDC campus) | ❌ | только LTI login flow |
| S3/MinIO | ❌ | локальные uploads |
| Redis+Celery из архитектуры SPEC | ⚠️ Redis list only | нет Celery |
| Тесты auth/checks | ❌ | проектных `tests/` / `test_*.py` нет |
| Удаление организации суперадмином | ❌ | эндпоинта нет |
| Audit log impersonation | ✅ | `admin.impersonate`, `audit_log` |
| Персданные в РУз / шифрование at rest | ❌ в коде | не реализовано |

---

## 2. Антиплагиат — пайплайн по шагам

Оркестратор: `backend/app/services/processor.py` → `process_check`.

### 2.1 Извлечение текста (docx/pdf), OCR, позиции

**Как сейчас**  
- DOCX: `parser._parse_docx` — python-docx, runs → visible/hidden (`w:vanish`, цвет `FFFFFF`, `sz≤4`), `position_map` по параграфам (`para_idx`, `start`, `end`, `preview`).  
- PDF: `parser._parse_pdf` — pypdf `extract_text`; если `<50` символов на странице → OCR через pypdfium2 + pytesseract (`uzb+uzb_cyrl+rus+eng`).  
- TXT: вставка текста.  
- `position_map` пишется в `CheckDocument.position_map`.  
- Dockerfile ставит `tesseract-ocr-uzb` / `uzb-cyrl` / `rus`.

**Проблема**  
- `ocr_used` есть в `ParseResult`, но processor **не сохраняет** его в Check и не создаёт Flagged «текст с картинки». В отчёте `ocr_used=False` захардкожено (`checks.py`).  
- PDF: нет сравнения текстового слоя с OCR (SPEC §6).  
- Подсветка в UI опирается на char offsets в **нормализованном** тексте, не на координаты в исходном PDF/DOCX.

**Риск**  
Обход «текст картинкой» / подмена PDF-слоя почти не детектируется; подсветка может «плыть» относительно файла.

**Что сделать**  
Персистить `ocr_used` + flag; для PDF — OCR всех страниц при расхождении с extract_text; хранить map file↔normalized.

### 2.2 Нормализация

**Как сейчас** (`normalizer.normalize_text`): NFC → апострофы → `ʻ` → удаление invisible → `fix_homoglyphs` по dominant script. Язык: `language.resolve_language` / `detect_language` (эвристика).

**Проблема**  
Нет lemmatization/стемминга uz (SPEC §5.2). Язык без LID-модели → ошибки ru vs uz-Cyrl / en vs uz-Latn.

**Риск**  
Пропуск совпадений после морфологии; неверный роутинг EN→DocMaxxing vs ONNX.

**Что сделать**  
GlotLID/fastText; стеммер uz + pymorphy3 для ru.

### 2.3 Куски для Brave

**Как сейчас** (`web_search.select_rare_fragments`): split по `.!?`, score = avg word length × length, отсев шаблонов RU/UZ (`_TEMPLATE_PHRASES_*`), `len>40`, dedup по 60 символам, до `WEB_SEARCH_MAX_QUERIES` (default **20**). Запрос: `"…"` первые **120** символов фрагмента, `count=5` результатов.

**Проблема**  
Фильтр шаблонов узкий (нет «Mavzuning dolzarbligi», «Актуальность темы» из SPEC в Brave-stopwords — часть есть в plagiarism templates). Размер куска = целое предложение (может быть очень длинным, обрезается до 120). Нет явного «15–30 редких» по IDF корпуса.

**Риск**  
Лишние платные запросы; пропуск плагиата на шаблонных работах или наоборот — шум.

**Что сделать**  
IDF по корпусу; единый список стоп-фраз SPEC; фиксированный budget 15–20 + jitter.

### 2.4 Кэш и воспроизводимость

**Как сейчас**  
- Кэш страниц: `{UPLOAD_DIR}/web_cache/{sha256(url)}.json` с `ts`, `text`, `url`, TTL `WEB_SEARCH_CACHE_TTL` (7 дней).  
- При матче: `_remember_page` → шинглы в memory corpus + `corpus_pages` → Postgres `CorpusDocument` (полный `content`, hash).  
- `WebSearchLog`: только `queries_count`, `urls_fetched`, `matches_found` — **без** текстов запросов и URL.

**Проблема**  
Нет снимка «какие URL/фрагменты дали этот отчёт» на момент проверки. Кэш диска эфемерен (TTL/локальный диск). SPEC: «из веба хранить отпечатки и короткие фрагменты» — сейчас в корпус кладётся **полный текст страницы**.

**Риск**  
Невоспроизводимый отчёт для комиссии; юридический риск полных копий сайтов.

**Что сделать**  
Таблица `web_search_hits` (query, url, fetched_at, excerpt, score); в корпус — fingerprint + excerpt.

### 2.5 Лимиты Brave (QPS, 429, ретраи, очередь)

**Как сейчас**  
`_brave_search`: один `httpx.get`, timeout 10; при `status != 200` → `[]`. Нет retry, backoff, 429-handling, глобального QPS, дневного лимита в суперадминке (SPEC §5.1). При ошибке — graceful empty.

**Проблема**  
При 200 работах/час × до 20 запросов = пик нагрузки на Brave; тихие пропуски без алерта.

**Риск**  
Заниженный % плагиата без видимой деградации; перерасход квоты API.

**Что сделать**  
Rate limiter + retry на 429; метрика «web_search degraded»; дневной cap на org/platform.

### 2.6 Собственная база / репозиторий / группа

**Как сейчас**  
- Корпус: Postgres + in-memory shingles (`corpus.py`), seed (`seed_corpus.py`).  
- Репозиторий: `save_to_repository` → `index_to_repository` (OpenSearch-имя в комментариях = фактически corpus+Qdrant) + `RepositoryDocument`.  
- Чужой org: маскировка «Работа из другой организации» (`_apply_match_filters`).  
- Группы/студенты: CRUD (`groups.py`), поля `student_name`/`group_name` на Check.

**Проблема**  
Нет загрузки архива вуза. Нет отдельного «сравнить только внутри группы». Стилометрия идёт по учителю, не по `student_id`.

**Риск**  
Слабая ценность для вуза с архивом дипломов; ложные стилометрические алерты.

**Что сделать**  
Admin bulk ingest; filter corpus by `group_id`/`student_id`; stylometry по student.

### 2.7 Смысл / эмбеддинги / межъязыковое

**Как сейчас**  
`detect_semantic_plagiarism` → `search_similar_chunks`; kinds `paraphrase` / `cross_lingual`. Пороги в docstring semantic_search (0.82 / 0.78). Модель из `EMBED_MODEL` (default MiniLM multilingual). Graceful empty если Qdrant/модель нет.

**Проблема**  
Default модель слабее заявленного BGE-M3; качество RU↔UZ не задокументировано метриками на размеченных парах (SPEC §5.3).

**Риск**  
Ложные/пропущенные cross-lingual совпадения.

**Что сделать**  
Поставить BGE-M3 в prod; eval на parallel pairs; цвет RU→UZ в UI уже частично есть (`dict.ts` «Межъязыковое»).

### 2.8 Процент совпадений

**Как сейчас**  
Покрытие **символов** без двойного счёта (`set` позиций) в `plagiarism` и финально в `processor`. Исключения в поиске: `<8` слов, quote-start, bibliography regex, template phrases — **всегда** в `_is_excluded`. При отображении: `min_match_words` (≈5 символов/слово), `excluded_sources`. Демо `example.org` отфильтровывается.

**Проблема**  
- SPEC: доля **слов**; код: доля **символов**.  
- `exclude_quotes` / `exclude_bibliography` с формы **сохраняются**, но в `detect_plagiarism` / `_apply_match_filters` **не читаются**.  
- `quote_abuse` флаг не отключает исключение цитат (SPEC требует).  
- `min_match_words` не передаётся в пайплайн детекции (только пост-фильтр отчёта).

**Риск**  
Расхождение с договором/настройками школы; неправильный % для комиссии.

**Что сделать**  
Считать по словам; прокинуть флаги Check в detector; quote_abuse → disable quote exclusion.

---

## 3. ИИ-детектор

### 3.1 Модели и данные

| Путь | Когда | Где |
|---|---|---|
| DocMaxxing DeBERTa HTTP `/score` | `language=="en"` | `en_ai_detector.py`, `DOCMAXXING_AI_*` |
| ONNX classifier | `AI_MODEL_DIR` задан | `ai_model.py` → `predict_ai_percent` |
| heuristic-v1 | fallback | `ai_detector.py` |
| MT-wash floor | после MT | `mt_detector.ai_floor_from_mt` в `processor` |

Локальные артефакты (на диске разработчика, `.gitignore`):  
`backend/app/ml_model/` — DistilBERT multilingual ONNX + `calibration.json` (T≈2.50).  
Val (из calib): overall acc≈0.89, auc≈0.95; ru auc≈0.97; uz-Latn auc≈0.94. **FPR@1% в calibration.json не зафиксирован.**

Датасеты в `backend/ml/data/` (локально):  
- `v3/train.jsonl` ≈ **17955** (≈8965 human / 8990 AI; ru≈9002, uz-Latn≈8953; **uz-Cyrl нет в v3**).  
- `v3/test` ≈2480, `val` ≈3565.  
- Корневой `train.jsonl` меньше/другой баланс.  
- AI generators: gpt-4o-mini, gemini-flash, qwen, deepseek, llama, claude, wash-* chains (`OPS_AI_DETECTOR.md`, `wash_ai.py`).  
- Human: ingest из `human_corpus` (~30k ru / ~4.6k uz-Latn по OPS; uz-Cyrl «не учим»).

**Обучение в рантайме API не происходит** — только инференс.

### 3.2 Оценка / holdout / FPR

**Есть:** `ml/eval.py`, `ml/train.py` (metrics + per-lang), LOMO через `--exclude-generator`, `export_onnx.py`, чеклист в `OPS_AI_DETECTOR.md`.  
**Не видно в репозитории отчёта:** зафиксированный FPR human ≤1% на прод-пороге; метрики на невидимых моделях/переводах как артефакт релиза в `model_versions` (API есть, наполнение — процесс).  
Heuristic **не** имеет eval-скрипта с FPR.

### 3.3 Гранулярность и калибровка

- Документный `%` + spans предложений (`ai_spans`, порог ONNX ≈0.45 / heuristic 0.5).  
- ONNX: temperature scaling из `calibration.json`.  
- EN: window 5–8 предложений, word-% , threshold с сервера (0.35) или env.

### 3.4 Что видит пользователь

Формулировки в UI/отчётах: «Оценка ИИ — это вероятность, а не доказательство…» (`dict.ts`, HTML/DOCX/text report в `checks.py`). Показываются `ai_percent`, `ai_model_version`, подсветка, MT flag. Бинарного вердикта «это ИИ» в тексте оговорки нет — хорошо.

**Проблемы / риски**  
- Без `AI_MODEL_DIR` / DocMaxxing — эвристика выглядит как «модель» для неподготовленного пользователя.  
- uz-Cyrl не в обучении v3 → высокий риск ошибок.  
- Текст студента (EN) уходит на внешний GCP DocMaxxing.

**Что сделать**  
Явно показывать `heuristic-v1` vs `distilbert…` vs `docmaxxing-…`; добрать uz-Cyrl; зафиксировать FPR≤1% и gate в CI; договор на передачу EN-текста.

---

## 4. Flagged / защита от обхода

| Приём (SPEC §6) | Статус | Где |
|---|---|---|
| Подмена латиница↔кириллица в слове | ✅ | `flagged._check_homoglyphs` |
| Zero-width / необычные пробелы | ✅ | `INVISIBLE_CHARS`, `_check_invisible_chars` |
| Белый / vanish / ≤2pt в docx | ✅ | `parser._parse_docx` → `_check_hidden_text` |
| Текст картинкой (доля OCR) | ❌ флаг | OCR есть, flagged нет |
| Подмена текстового слоя PDF | ❌ | не реализовано |
| Разрядка | ✅ | `_check_spaced_text` |
| Злоупотребление кавычками (>25%) | ✅ флаг | `_check_quote_abuse`; **не отключает** exclusion в plagiarism |
| Библиография только «похожие строки» | ⚠️ | regex строк; абзацы после заголовка всё ещё могут матчиться если не `^\d+\.` |
| Синонимайзер | ❌ | не реализовано |
| Текст под картинкой / tiny text boxes | ❌ | не реализовано |

---

## 5. Расходы (платные внешние вызовы)

| Сервис | Где вызывается | Раз на проверку | Логирование |
|---|---|---|---|
| **Brave Search** | `web_search._brave_search` ← `run_web_search` | до `WEB_SEARCH_MAX_QUERIES` (**20**), по 1 HTTP на фрагмент | `WebSearchLog` (счётчики); нет $ / нет списка query |
| **Fetch URL** (бесплатно, трафик) | `_fetch_text` | до `WEB_SEARCH_MAX_URLS` (**10**) | дисковый кэш |
| **DocMaxxing** (EN) | `en_ai_detector` POST `/score` | число окон ≈ #предложений (батчи texts) | нет cost-лога; только результат в check |
| LLM переводчики в **проде** | — | **0** | wash только в `ml/wash_ai.py` (обучение) |
| Облачный OCR | — | **0** (локальный Tesseract) | — |
| S3/облако storage | — | **0** | локальный диск |

**Оценка себестоимости одной проверки (Brave-часть):**  
`(N_brave × $0.005) + DocMaxxing + доля сервера`

Пример: N=20 → **$0.10** только Brave; типично меньше, если мало «редких» предложений или `BRAVE_API_KEY` пуст (тогда $0, слой off).  
EN: + стоимость GPU DocMaxxing (внешняя, в коде тарифа нет).  
Серверы: Postgres + (опц.) Qdrant + CPU ONNX + worker — **не учитываются** в БД.

**Учёт стоимости (P1-8)** ✅  
Таблица `check_costs`: `brave_queries`, `brave_cache_hits`, `docmaxxing_windows`, `parse_ms`/`ai_ms`/`search_ms`/`total_ms`, `estimated_cost_usd`.  
Цены: `BRAVE_QUERY_COST_USD` (default $0.005), `DOCMAXXING_WINDOW_COST_USD`. Cache hit = $0.  
Суперадминка: `/super/costs` ← `GET /api/v1/admin/costs?period=day|month`.

---

## 6. Роли и лимиты

### Seats = 10

✅ На бэкенде: `org.create_teacher` / `invite_teacher` считают active teachers + pending invitations vs `org.seats_limit` (`org.py`). Inactive не занимает (фильтр `status=="active"`).

### Месячные лимиты

✅ Org `monthly_quota` и teacher `personal_quota` → HTTP 429 в `create_check`.  
✅ `Organization.valid_until`: истёкший срок → HTTP 403 при `create_check`; school_admin видит предупреждение за 14 дней (`/org/stats`).

### Изоляция школ

| Эндпоинт | Изоляция |
|---|---|
| `GET/DELETE /checks`, detail, report, dispute | teacher — только `submitted_by`; school_admin — `org_id`; **superadmin проходит оба if** → доступ к любой проверке по UUID |
| `GET /checks` list | teacher свои; иначе `org_id` (superadmin без org → пусто/демо) |
| `GET /org/checks` | только school_admin своей org |
| API key | impersonates school_admin org → видит все проверки школы, не чужих |
| Public `GET /checks/{id}/verify` | без auth: title, %, words, language (не полный текст) |
| Repo cross-org | детали маскируются |

**Вывод:** учитель школы A не должен видеть работы школы B через обычные checks API при корректных ролях. Риск: утечка UUID + роль superadmin/api-key admin; публичный verify раскрывает метаданные.

### API-ключи

✅ Хранится только `sha256` (`ApiKey.key_hash`), prefix для UI, rotate в `org.py`. Сырой ключ один раз при создании.

---

## 7. Безопасность и данные

| Тема | Факт |
|---|---|
| Файлы | `{UPLOAD_DIR}/{check_id}/` на диске, без шифрования at rest |
| Секреты | `backend/.env`, `frontend/.env.local`, `ml/.env`, `lti_private.pem` в `.gitignore`; `SECRET_KEY` default в `config.py` опасен если забыли .env |
| Студенческий текст → третьи стороны | Фрагменты в **Brave**; EN-окна на **DocMaxxing GCP**; нет LLM в prod-пайплайне |
| Согласие репозитория | UI-текст + флаг `save_to_repository`; отдельной юридической фиксации consent в БД нет |
| Удаление | DELETE check; DELETE repo doc; **нет** полного export/wipe организации (GDPR/закон РУз) |
| Audit log | impersonate и admin actions |
| API request log | middleware по X-API-Key |
| Sentry | опционально `SENTRY_DSN` |
| Персданные в РУз | на уровне кода не enforced (зависит от хостинга; `CLOUD_OFF.md` → Hostinger) |

---

## 8. Отчёт

| Формат | Статус | Где |
|---|---|---|
| UI подсветка | ✅ | `checks/[id]/page.tsx` |
| PDF | ✅ (несколько kind) | `html_pdf.py` / `pdf_report.py`, кэш `report_cache.py` |
| DOCX | ✅ | `_render_docx_report` |
| JSON / text / html | ✅ | `get_report` |
| ID + verify URL/QR | ✅ | `/verify/[id]`, public API verify |
| Side-by-side с источником | ❌ | не реализовано |
| Оговорка ИИ | ✅ | ru/uz/en в dict + отчёты |

Для комиссии: сводка %, источники, флаги, MT — понятны при наличии подсветки; без side-by-side и без снимка веб-источника на дату — спорные кейсы слабее защищены.

---

## 9. Надёжность и производительность

| Вопрос | Оценка по коду |
|---|---|
| Время 10-стр. работы | Нет бенчмарка в репо. Порядок: parse + 3 поиска + AI; Brave до 20×(search+fetch) синхронно в thread → легко **десятки секунд–минуты**. ONNX spans по предложениям ранее отмечались как дорогие (кэш `ai_spans`). |
| 200 работ/час | Один процесс BackgroundTasks без Redis → очередь в памяти API, риск OOM/timeouts. С Redis+worker — лучше, но 200×20 Brave = 4000 req/h. In-memory corpus не масштабируется на большой архив. |
| Ошибки | `process_check` → status `failed` + message; внешние слои swallow → empty |
| Ретраи | Brave/DocMaxxing: по сути нет; worker reclaim stuck processing |
| Мониторинг | Sentry optional; status page (PG/OS/Qdrant/Brave/DocMaxxing) |
| Бэкапы | Не в коде (ответственность инфры) |
| Тесты | **Не реализованы** в проекте (нет pytest suite на auth/checks/flagged) |

---

## 10. Готовность к вузу

| Требование | Статус |
|---|---|
| Moodle plagiarism plugin | ✅ `integrations/moodle/` |
| Canvas / LTI 1.3 | ✅ `integrations/canvas/`, `api/v1/lti.py` (OIDC state in-memory — слабо для multi-node) |
| Вход через учётку вуза (campus SSO) | ❌ кроме LTI launch |
| Пакетная загрузка | ⚠️ UI multi-author на new check; нет zip-архива кафедры |
| Интерфейс на узбекском | ✅ `i18n.tsx` + `dict.ts` (ru/uz/en) |
| Выгрузка всех данных вуза | ❌ нет org-wide data export/delete pack |

---

## 11. ИТОГ — приоритеты

### P0 — блокирует продажу вузу

| # | Описание | Место | Как исправить | Сложность |
|---|---|---|---|---|
| P0-1 | ИИ для RU/UZ без гарантированного прод-артефакта и FPR≤1%; uz-Cyrl не в v3; риск heuristic в проде | `ai_detector.py`, `AI_MODEL_DIR`, `ml/` | Зафиксировать prod ONNX + calib FPR≤1%; дообучить uz-Cyrl; в UI явно версию; gate релиза | L |
| P0-2 | Студенческие тексты уходят в Brave (и EN в DocMaxxing) без прозрачного DPIA/согласия и без ограничения содержимого | `web_search.py`, `en_ai_detector.py` | Юр. оферта + опция «без веба»; маскировать ПДн; логировать third-party; контракт DocMaxxing | M |
| P0-3 | Нет воспроизводимости веб-находок / полные копии страниц в корпус | `web_search.py`, `processor.py`, `CorpusDocument` | Снапшот hit+excerpt+дата; не хранить full page без нужды | M |
| P0-4 | Масштаб: проверка блокирует/фоном в API; Redis не в compose; in-memory корпус | `check_queue.py`, `corpus.py`, `docker-compose.yml` | Redis+worker в prod compose; вынести индекс (OpenSearch/Postgres GIN); лимит concurrency | L |
| P0-5 | Настройки exclude_quotes/bibliography и quote_abuse не управляют детектором; % по символам ≠ SPEC | `plagiarism.py`, `checks.py`, `processor.py` | Прокинуть флаги; word-based %; quote_abuse disables quotes | M |

### P1 — нужно до пилота

| # | Описание | Место | Как исправить | Сложность |
|---|---|---|---|---|
| P1-1 | Brave: нет 429/QPS/дневного лимита/алертов | `web_search.py` | retry-after, token bucket, admin quota UI | M |
| P1-2 | ~~`valid_until` не enforced~~ ✅ | `create_check`, `/org/stats` | 403 + warning 14д | — |
| P1-3 | Flagged: нет PDF layer vs OCR, нет OCR-only flag | `parser.py`, `flagged.py` | сравнить слои; persist ocr_used | M |
| P1-4 | Стилометрия по учителю, не по студенту | `processor.py` | фильтр по `student_id`/`student_name` | S |
| P1-5 | Нет pytest на auth, isolation, seats, quota | — | AsyncClient suite | M |
| P1-6 | EMBED default ≠ BGE-M3; OpenSearch в compose мёртвый груз | `config.py`, docs, compose | выровнять модель/доки; убрать или подключить OS | S–M |
| P1-7 | Нет org data export / delete org | `admin.py` | эндпоинты + UI | M |
| P1-8 | ~~Учёт стоимости проверок~~ ✅ | `check_costs`, `/super/costs` | done | — |
| P1-9 | LTI OIDC state in-memory | `lti.py` | Redis state store | S |
| P1-10 | Публичный verify раскрывает метаданные по UUID | `checks.verify_check` | подписанный token / меньше полей | S |

### P2 — потом

| # | Описание | Место | Как исправить | Сложность |
|---|---|---|---|---|
| P2-1 | Side-by-side сравнение | frontend report | UI панель источник↔фрагмент | M |
| P2-2 | Архив вуза / bulk ZIP | admin/corpus | ingest pipeline | L |
| P2-3 | Сравнение строго внутри группы | plagiarism filters | scope flag | M |
| P2-4 | Campus SSO (SAML) | auth | IdP integration | L |
| P2-5 | S3/MinIO + encryption at rest | uploads | object storage | M |
| P2-6 | Синонимайзер flag; lemmatization uz | flagged / plagiarism | features | M |
| P2-7 | Настоящий LID (fastText) | `language.py` | model | S |
| P2-8 | Celery/Arq вместо самописной очереди | worker | optional | M |
| P2-9 | Удалить рассинхрон docstring «OpenSearch more_like_this» | `plagiarism.py` | документация = код | S |
| P2-10 | Binoculars / ансамбль SPEC §3.2 | ai | research | L |

---

## Краткая вердикт-строка

Продукт уже закрывает кабинет ролей, квоты seats/month, трёхслойный антиплагиат (шинглы+семантика+Brave), отчёты с verify, Moodle/Canvas-каркас и заготовку ML — но для продажи вузу критичны: честный и калиброванный ИИ (особенно uz-Cyrl), юридически безопасный веб/EN-инференс с воспроизводимостью источников, исправление логики %/исключений, и вынос очереди/индекса из «одного процесса + RAM-корпус».
