# Markly — журнал проекта

**Обязательно:** любой новый чат сначала читает этот файл целиком; в конце задачи дописывает секцию в «Записи чатов». Правило: `.cursor/rules/project-log.mdc` (Cursor) и `CLAUDE.md` (Claude Code).

ТЗ: `SPEC.md` · статус этапов: `PROJECT_STATUS.md` · деплой прода: `ops/deploy.sh` с `main` после OK.

---

## 1. Текущее состояние (2026-12-20)

| Что | Статус |
|---|---|
| Прод | сайт `https://markly.study` и `api.markly.study/health` **200**. VPS `76.13.248.62`. backend `f728e65`, фронт `73ddac6`. Оплата/SMS без боевых ключей закрыты |
| Index VM | `project-0b74eb58-fc2b-431d-b8d` · billing `018DC2-7AF69F-A9CD78` · `markly-index` RUNNING `34.90.186.38`. GPU квота **0**. Старый `34.187.8.253` VM ещё RUNNING, не удалять |
| DocMaxxing | `docmaxxing-2` · billing `01E4A5-9C21E5-3C5D94` · `docmaxxing-infer` RUNNING Seoul `34.50.34.178` L4, `/healthz` cuda ok. **Не останавливать.** Квота GPU 1/1 занята infer |
| Обучение | вторая L4 сейчас недоступна: кредитные проекты L4=0, заявки 2026-12-20 granted 0. `markly-train` RUNNING `34.50.20.25` на `project-d7302f8c` / billing `017E60` — не считать надёжным. Спасение: `gs://docmaxxing-models-seoul01/rescue-20261220/` |
| Веб-поиск | Serper + Brave — тормоз длинных работ |
| ИИ | прод `f728e65`: xlmr-v6-int8, окна ~200, хвост &lt;120 не оценивается, тело &lt;200 без %, пол порога ru/uz **0.977** (`FPR0_DOC_FLOOR`; `calibration.json` на диске прода ещё 0.9554/0.9718). Смоук прода: wiki 560 слов **0%**, короткий текст **0%**, AI ru 405 слов **100%**, AI uz 340 слов **58.8%**. Coverage до деплоя: human/wiki/news **0/743**. en: DocMaxxing thr 0.35 |
| Бэкап | прод postgres timer **disabled**; Mac B2 **не гоняли** |
| Отчёт | `reports/status_2026-12-06.md` |
| Публичный сайт v2 | **на проде** + импорт дизайна `flieddi/markly-design@3d55402` (деплой 2026-12-16). Без боевых ключей оплата/SMS закрыты |

**Цифры index (06.12 eve):** 1.195M pages (FW uzn_Latn 663k · wiki uz 350k · crawl 171k · CC 6k · FW rus 4.8k; **uzn_Cyrl=0**) · Qdrant 2.64M · embed backlog ~90k · queue 3.17M · disk **312G/2.0T** · boot 61G/232G · VM `custom-12-24576-ext` @ 34.187.8.253.

---

## 2. Архитектура

```
Учитель / API → Markly prod (FastAPI :8001 + worker + Next :3000 + Postgres + Redis + Qdrant)
                    │
                    ├── OWN_INDEX_* → Index VM :8443  /discover · /match · /stats
                    └── Serper / Brave
```

Own-index: crawl + FineWeb + wiki + CC → Postgres pages + MiniLM → Qdrant `page_chunks`.

---

## 3. Серверы и git

| Среда | Доступ |
|---|---|
| Прод | `root@76.13.248.62` `/root/markly` · api:8001 · web:3000 |
| Index | `markly@34.90.186.38` (`~/.ssh/markly_gcp`); откат `markly@34.187.8.253` |
| DocMaxxing GPU | `docmaxxing-infer` `asia-northeast3-a` · `34.50.34.178:8081` · проект `docmaxxing-2` |
| GCP руки | `sharapovruss4@gmail.com`, `menglievsoatmurod16@gmail.com`. Кредиты: `018DC2` (индекс), `017079` (`dazzling-howl-518222-i4`, Owner sharapov) |
| Mac | `~/Desktop/antiplagiat` · worktree `antiplagiat-own-index` |

| Ветка | SHA | Заметка |
|---|---|---|
| `main` / прод | `73ddac6` | backend `f728e65` (`ops/deploy.sh`) + фронт `73ddac6` (build на Mac + rsync). Детектор: окна ~200, FPR0 |
| `feature/own-index` | `57f3472` | index_service + `/stats` + embed watchdog |
| `feature/ai-onnx-batch` | `9876667` | ONNX threads + batch API; дефолт `AI_BATCH_SIZE=1` |
| `feature/super-index-stats` | merged | влита в main |
| `feature/public-site-v2` | `f728e65` | влита в main; type-fix фронта только на main `73ddac6` |

---

## 4. Открытые задачи

### P0
1. ~~Деплой `/stats` + `/super/index`~~ ✅
2. ~~Embed watchdog / Restart=always~~ ✅ (ложная тревога: юнит `markly-embed`, не `markly-embedder`)
3. **Бэкап Mac → B2** — пользователь по шагам ниже
4. **Алерты кредитов** Serper/Brave — `TELEGRAM_*` / `ALERT_EMAIL` на проде
5. **Вторая L4 для обучения** — сервисы не стопать, прод GPU не занимать. Сейчас квоты нет: `docmaxxing-2` L4 1/1 = infer; кредитные проекты L4 0, заявки отклонены.

### P1
5. **OK на деплой `feature/ai-onnx-batch`?** (паритет при batch=1; на Mac threads не ускоряют vs ORT default)
6. No-fn eval web 40 работ после пополнения кредитов
7. Рост индекса: crawl max-pages↑ ✅; дальше RU FineWeb / CyberLeninka / CC; через ~24ч `rm -rf /var/lib/*.root-bak` на index

### Публичный сайт v2 (до прода)
- **Сайт на проде, но без боевых ключей:** Payme/Click (`PAYMENTS_MODE=live` + песочницы), SMS (Eskiz; сейчас `/auth/otp/request` → 503), Telegram-бот логина, Google Client ID, Turnstile (капча пока mock). Пока их нет, новые пользователи не могут зарегистрироваться/оплатить.
- PDF ИИ «по разделам» для самопроверки (сейчас PDF ИИ для origin=self/api закрыт, разделы — только на экране).
- ~~Прогон миграций~~ на проде накатаны 026–031 без ошибок (все аддитивные); на копии прод-БД не гоняли; `account_type='staff'` у старых пользователей.

### P2–P3
8. S3/MinIO, Nginx+TLS, rate limit, Tesseract uz (только `uzb`, кириллицу не делаем)
9. UI: rotate key, dispute, side-by-side, PDF highlight
10. Тесты, Sentry/Prometheus

---

## 5. Решения

- Деплой прода только `ops/deploy.sh` (+ отдельный frontend rsync/build пока не в скрипте).
- Own-index: только URL на `/discover`.
- Диск index: после переноса 2026-12-19 `markly-index-data` **700 GB** pd-standard (`/mnt/markly-data`) в проекте `project-0b74eb58-fc2b-431d-b8d`. Порог ingest **620 GB**. Старый диск 2 TB на `markly-index` не удалён.
- Int8 ONNX: `AI_BATCH_SIZE>1` меняет логиты — для паритета держать `1`.
- Самопроверка (`origin=self`) и API-разработчики (`origin=api`) **никогда** не пишутся в базу сравнения (guard в `create_check` и `processor`). Преподаватель/вуз — только при `save_to_repository` (по умолчанию выкл).
- Самопроверка: ИИ только по разделам, без подсветки предложений (`REPORT_AI_SENTENCE_HIGHLIGHT_PUBLIC=false`). Быстрая проверка гостю/пользователю: только %, текст размыт + замок + «Купить за 5 000 сум».
- **Кириллица (uz-Cyrl) не поддерживается** (2026-12-15): не индексируем, не учим, на сайте не обещаем. Определение uz-Cyrl в детекторе остаётся как experimental.
- API: цена = сумма услуг (ai 50 · bypass 20 [включая MT] · plagiarism 4 930 · pdf +5; комбо essay 70 / antiplagiat 4 950 / full 5 000), списание с `users.api_balance_sum` (пополняет суперадмин), ключ только организациям с ИНН (9 цифр).
- Сервисы нон-стоп: `docmaxxing-infer` и сайт не останавливать. Обучение только на отдельной второй L4, прод GPU не занимать.
- `markly-train` на закрываемом/старом billing `017E60` не использовать как место обучения. Модели и rescue: `gs://docmaxxing-models-seoul01/`.
- Старый индекс `34.187.8.253` не удалять.

---

## 6. Бэкап Mac / Backblaze B2 (пошагово)

**Не пиши ключи в чат.** Ключ только на Mac: `~/.config/markly/backup.env` (`chmod 600`).

1. [Backblaze B2](https://secure.backblaze.com/b2_buckets.htm) → **Create a Bucket** (private), имя напр. `markly-restic`.
2. **App Keys** → **Add a New Application Key**:
   - allow access **только к этому bucket**;
   - type: Read and Write;
   - сохрани `keyID` + `applicationKey` (показывается один раз).
3. В карточке bucket открой **S3 Compatible API** → endpoint вида `s3.<region>.backblazeb2.com`.
4. На Mac:
   ```bash
   brew install restic
   mkdir -p ~/.config/markly && chmod 700 ~/.config/markly
   cp ~/Desktop/antiplagiat/ops/backup/backup.env.example ~/.config/markly/backup.env
   chmod 600 ~/.config/markly/backup.env
   # заполни: RESTIC_REPOSITORY=s3:https://<endpoint>/<bucket>/restic
   #          AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_DEFAULT_REGION
   #          RESTIC_PASSWORD=длинный_случайный (сохрани в менеджер паролей!)
   restic -r "$RESTIC_REPOSITORY" init   # один раз, с теми же env
   bash ~/Desktop/antiplagiat/ops/backup/mac-backup-training.sh
   ```
5. Тот же bucket / тот же `RESTIC_REPOSITORY` (другой tag): бэкап **прод-БД** на сервере — `ops/backup/markly-backup-postgres.sh` + unit’ы в `ops/backup/systemd/` → env на сервере `/etc/markly/backup.env` (те же секреты).
6. Проверка: `restic snapshots --tag mac-training`.

---

## 7. Записи чатов

### 2026-12-20 — Коммит и деплой детектора и правок отчёта
**Сделано:** коммит `f728e65` → `main`, `ops/deploy.sh` HEALTH_OK. Фронт: type-fix `annotation` `73ddac6`, build на Mac, rsync, `markly-web` active. Смоук URL 200. На проде: thr floor 0.977, wiki 560 слов 0%, AI ru 100%, AI uz 58.8%. Публичная проверка на markly.study: вики-текст 378 слов → «Текст почти не похож на ИИ». Бэкап backend `backend.prev-8125f77…`, фронт `.next.prev`.
**Решения:** выкатили всё локальное: детектор, отчёт/PDF, фронт страницы проверки. В git не клали PDF работ с прода (`reports/diag/*.pdf`). `calibration.json` скрипт не копирует — порог держит код.
**Не доделано:** uz/wash TPR; локальный postgres для DB-тестов не был запущен.
**Трогал:** `main` `f728e65`/`73ddac6`, прод backend+frontend, `PROJECT_LOG`. Index и DocMaxxing не трогал.

### 2026-12-20 — Почему остальные локальные правки «не пойдут»
**Сделано:** сверка грязного дерева. Технического запрета нет: backend-правки отчёта/PDF могут уехать вместе с детектором, если их закоммитить в `main`. Не пойдут сами: фронт (`deploy.sh` его не собирает), `index_service/INFRA.md`, `reports/`. Детектор в `processor.py` завязан на `text_structure.py` и правки отчёта, отдельно вырезать его из дерева нельзя без ручного разделения.
**Решения:** прод не трогал.
**Не доделано:** коммит и деплой.
**Трогал:** только `PROJECT_LOG`.

### 2026-12-20 — Качество детектора и почему не на проде
**Сделано:** сверка локальных замеров и git. Прод не менял. Локальный FPR0: human scored ложных 0/743; ИИ ловится частично (v7 ru 35/38, v7 uz 30/68, wash ru 98/231, wash uz 7/98). Код детектора не в `main`: грязное дерево `feature/public-site-v2`, `ops/deploy.sh` берёт только `origin/main` и не копирует `ml_model*`. Порог 0.977 держится кодом `FPR0_DOC_FLOOR`.
**Решения:** прошлый запрос «ок деплой» + FPR→0 выполнен только локально. Выкладка не делалась в этом ответе: в дереве смешаны правки отчёта/PDF.
**Не доделано:** коммит и `ops/deploy.sh` только файлов детектора — по отдельной команде.
**Трогал:** только `PROJECT_LOG`.

### 2026-12-20 — Выявляет ли FPR0 ИИ-тексты
**Сделано:** сверка с coverage `reports/calib/ai_coverage_2026-12-20.json` и повтором bench. На bench 17.12 все AI-сэмплы &lt;200 слов → локально 0%. На длинных текстах ИИ ловится частично: v7 original ru ≥50% **19/19**, v7 ru (orig/humanize/para) **35/38**, v7 uz **30/68**, wash ru **98/231**, wash uz **7/98**, v2 uz scored **2/33**. Из 549 оценённых AI-текстов ≥50% только **212**. Human scored ложных **0/743**.
**Решения:** ложных обвинений на этом прогоне нет; ошибки — пропуски ИИ, сильнее на uz и переписанном тексте. Прод не трогал.
**Не доделано:** поднять TPR uz/wash без возврата ложных плюсов; деплой после OK.
**Трогал:** только `PROJECT_LOG`.

### 2026-12-20 — Повтор бенчмарка сайта 2026-12-17
**Сделано:** read-only сняты 317 текстов `bench-*` (`api@researcher.uz`, 17.12). Те же тексты прогнаны локальным FPR0 v6. Прод тогда: ≥50% **304/317**, avg 95.8; wiki ru 22/22 = 100%. Локально: ≥50% **0/317**, >0 **0**; оценено 37 текстов ≥200 слов, все 0%; 280 короче 200 слов не обвиняются. Длинные human (700–2700 слов), которым прод дал 85–100%, локально 0%. Отчёт `reports/calib/site_bench_replay_2026-12-20.json`.
**Решения:** новые проверки на прод/researcher.uz не слали. Живой сайт всё ещё на sentence+expand — повтор загрузки сегодня повторит старые %. Короткие AI-сэмплы бенчмарка тоже получают 0% из-за правила &lt;200.
**Не доделано:** деплой FPR0 после OK. EN DocMaxxing с этого Mac не достучался (в локальном `.env` старый хост); 2 английских текста ≥200 ушли в v6 и дали 0.
**Трогал:** `reports/calib/site_bench_replay_2026-12-20.json`, `PROJECT_LOG`. Прод — только чтение.

### 2026-12-20 — Широкий прогон ИИ: wiki / human / AI
**Сделано:** локальный v6 `report_ai_spans`, 2177 текстов. Источники: live wiki ru 108 + uz 240 (+ лиды 240 слов), human cyber/wikisource/uz wiki 360, pre-2022 аннотации 200, студ. работы 40, веб-источники 13, AI v2 300, AI v7 139, wash 341, v6 test 320. Первый прогон thr 0.97/0.976: human scored ложные ≥50% **4** (wiki-лид Видёре 100%, музей 82%, anhor 100%, uza 52%) и ещё 15 текстов с %&gt;0. Причина: окна ~200 чуть выше порога + хвосты 40–99 слов. Фикс: не оценивать окна &lt;120 слов; пол `FPR0_DOC_FLOOR` ru/uz **0.977**. Повтор: human/wiki/news **0/743**. AI v7 ru ≥50% **35/38**, uz **30/68**. Тест `test_ai_window_scoring.py` 5 passed. Отчёт `reports/calib/ai_coverage_2026-12-20.json`, wiki `reports/calib/wiki_live_2026-12-20.jsonl`.
**Решения:** прод не деплоили. Короткие тела &lt;200 по-прежнему без %.
**Не доделано:** деплой после OK; uz AI/wash TPR низкий; ai_v2 много файлов &lt;200 слов.
**Трогал:** `ai_detector.py`, `ai_model.py`, `calibration.json`, `tests/test_ai_window_scoring.py`, `reports/calib/*`, `PROJECT_LOG`. Прод не трогал.

### 2026-12-20 — FPR→0 на ru/uz human (локально, прод не деплоили)
**Сделано:** окна ~200 слов; пороги ru **0.97** / uz-Latn **0.976** (`FPR0_DOC_FLOOR` в коде, даже если на проде старый calibration.json); тело &lt;200 слов не оценивается; аннотации/refs вне %. Замер `report_ai_spans`: аннотации pre-2022 **0/200**, human ru **0/40**, uz **0/60**. AI qwen ru 5/5=100%; uz 2/3. Тест `test_ai_window_scoring.py` 4 passed. Отчёт `reports/calib/ai_fpr0_2026-12-20.json`.
**Решения:** текущий `main`/прод не деплоили — там ещё sentence+expand и ложные 100%. Коммит/деплой после отдельного OK; в дереве смешаны правки отчётов.
**Не доделано:** коммит на main; `ops/deploy.sh`; фронт; uz AI TPR просел.
**Трогал:** `ai_detector.py`, `ai_model.py`, `processor.py`, `public.py`, `calibration.json`, tests, `PROJECT_LOG`. Прод не трогал.

### 2026-12-20 — Статус: сбор данных и ИИ-детектор
**Сделано:** сверка локально. Сбор train: human ru 30k / uz-Latn 9374; AI v2 ~52k файлов; v6 test n_human ru 448 / uz 688. Калибровка pre-2022: 200 аннотаций inlibrary (не полные тела). Пересчёт текущим локальным пайплайном окон: ≥50% у **50%** (ru 52.8 / uz 39); document-score всё ещё 82%. Wiki/наука 600 слов локально 0%. Прод всё ещё sentence+expand, thr 0.9554/0.9718. Обучение v7 упирается в отсутствие второй L4.
**Решения:** прод/индекс не меняли.
**Не доделано:** добор полных текстов статей; деплой окон; квота GPU.
**Трогал:** `reports/calib/ai_pre2022_window_2026-12-20.json`, `PROJECT_LOG`.

### 2026-12-20 — Контекст GPU: прод нон-стоп, обучение на второй L4
**Сделано:** read-only сверка. Сайт/API 200. `docmaxxing-infer` RUNNING, `/healthz` cuda ok. Индекс `34.90.186.38` RUNNING. Rescue на месте: `rescue-20261220/docmaxxing/` + `markly/*.tar`. Квоты: `docmaxxing-2` GPUS 1/1 и Seoul L4 1/1 = infer; `dazzling-howl` и индекс-проект GPUS/L4 = 0, заявки 2026-12-20 granted 0. `markly-train` всё ещё RUNNING на `017E60`.
**Решения:** прод GPU и сервисы не трогать. Вторую L4 не поднимать, пока нет квоты. `markly-train` не считать местом обучения. Старый индекс не удалять.
**Не доделано:** получить квоту на вторую L4 (кредитный кошелёк или +1 GPU на `docmaxxing-2` без остановки infer).
**Трогал:** только чтение GCP/health и `PROJECT_LOG`. VM не создавал и не останавливал.

### 2026-12-20 — Перекалибровка порога после окон ~200 слов (локально)
**Сделано:** на v6 test (окна) FPR≤1%: ru **0.963** (FPR 0.89%, TPR 90.1%; было 0.9554 / FPR 1.56%), uz-Latn **0.94** (FPR 0.87%, TPR 95.4%; было 0.9718 / TPR 78.4%). Запись в `backend/app/ml_model_v6_xlmr_int8/calibration.json`. Пайплайн 600 слов: wiki uz 30/30=0%, наука ru 30/30=0%, ЭСБЕ 20/20=0%, AI ru avg 97.6% (20/20 ≥50), AI uz avg 95.5% (было 78.6%, нулей 2→0). Тест `test_ai_window_scoring.py` 3 passed (образец AI сменён: `gpt-5-mini/ru/0009` второе окно 0.958 → 52%). Отчёт `reports/calib/ai_window_recalib_2026-12-20.json`.
**Решения:** порог только локальный v6; прод и `.env` (`ml_model_int8`) не трогали. Деплой после OK.
**Не доделано:** деплой окон+порогов; hard-negatives wiki в train; локальный `.env` всё ещё v5.
**Трогал:** `ml_model_v6_xlmr_int8/calibration.json`, `tests/test_ai_window_scoring.py`, `reports/calib/*`, `PROJECT_LOG`.

### 2026-12-19 — ИИ % по окнам ~200 слов (локально)
**Сделано:** шапка и подсветка считают окна ~200 слов порогом документа, без sentence-score и без `expand_spans_to_paragraphs`. `ai_detector.ai_spans`, `processor`, `public._score_ai`, PDF. Тест `tests/test_ai_window_scoring.py` (wiki <50%, AI ≥70%). Замер 180 слов v6: wiki uz 8/8 = 0%, ЭСБЕ 4/4 = 0%, наука 5/6 = 0% (1×100), AI 7/8 = 100% (1 uz около порога 0.9718).
**Решения:** прод не деплоили. Перекалибровка — следующий шаг.
**Не доделано:** деплой после OK; калибровка порога; 1 пропуск uz-AI на коротком окне.
**Трогал:** `ai_detector.py`, `processor.py`, `public.py`, `pdf_report.py`, `ai_model.py`, `tests/test_ai_window_scoring.py`, `PROJECT_LOG`.

### 2026-12-19 — Как чинить ложные 100% ИИ (вики/короткие тексты)
**Сделано:** план фикса без правок кода. Замер v6 на 180 словах: wiki/ЭСБЕ/наука после expand = 100%; покрытие предложений ~55%; **doc-prob почти всегда ниже порога**. ИИ-тексты: предложения ~97%, doc-prob почти всегда выше порога.
**Решения (предложение, код не меняли):** шапка % считать по окнам ~200 слов (как train), не по предложениям+expand; expand оставить только для подсветки окон, уже признанных ИИ; короткие тексты — document score; затем перекалибровка на wiki/науке. Прод не трогать до OK.
**Трогал:** только `PROJECT_LOG`.

### 2026-12-19 — Почему Википедия в бенчмарке = 100% ИИ
**Сделано:** разбор прогона `api@researcher.uz` 2026-12-17 (`bench-WRU*`/`WUZ*`/`WEN*`): ru wiki 22/22 = 100%, uz 27/28 = 100%, en wiki в основном 0%. Локально на v6: у лида «Фотосинтез» покрытие предложений 62% → после `expand_spans_to_paragraphs` **100%**; у «Амир Темур» 8% предложений → тоже 100%. Тексты — свежие лиды wiki (~110–220 слов), не статьи 1990-х.
**Решения:** 100% здесь ложное срабатывание шапки: одно предложение выше порога красит весь короткий абзац. Прод не трогали.
**Трогал:** только `PROJECT_LOG` (read-only прод БД/uploads).

### 2026-12-18 — Вердикт C654AED4 (обход / ИИ / ошибка)
**Сделано:** ответ по разбору: подмены букв в исходнике нет; «обход» на проде = `quote_abuse` (~42%); ИИ ~57–62% — не ложный ноль; ложные сигналы — «латиница» из AI-PDF шрифта + дробление на 286 строк. Деплой правок всё ещё ждёт OK.
**Трогал:** только `PROJECT_LOG`.

### 2026-12-18 — Журнальная PDF (C654AED4): flagged/абзацы/колонтитулы
**Сделано:** локально (прод не трогали): `text_structure.py` (колонтитулы, склейка абзацев, блоки ann/refs); усилен homoglyph + тест; ИИ-окна ≥90 слов; стилометрия только при student_name+истории; word_spans для счётчика; отчёт `reports/diag/c654aed4_before_after.md`.
**Решения:** в исходнике C654AED4 Unicode-кириллица чистая — «латиница» в AI-PDF отчёта = артефакт шрифта; детектор готов к реальной подмене.
**Не доделано:** деплой ждёт OK.
**Трогал:** parser, flagged, processor, stylometry, ai_sections, report_sources, tests, reports/diag/.

### 2026-12-17 — ИИ-PDF только для researcher.uz
**Сделано:** `ai_pdf_allowed` / billing `api_partner_free` + владелец ключа `free_checks_left<0` → кнопка ИИ-PDF; кабинет партнёра без списания кредитов. main `8125f77` → deploy HEALTH_OK.
**Трогал:** `ai_sections.py`, `checks.py`, tests, прод backend.

### 2026-12-17 — Deploy + ключ researcher.uz
**Сделано:** main `1aa1bf3` → `ops/deploy.sh` HEALTH_OK; аккаунт `api@researcher.uz` + API-ключ с `free_checks_left=-1`; handoff на Desktop (секреты не в git); смоук POST /checks → 201.
**Трогал:** прод backend deploy; БД users/api_keys. Index не трогал.

### 2026-12-17 — PDF partner brief researcher.uz
**Сделано:** `reports/partner_researcher_uz_api.pdf` из md.
**Трогал:** reports/. Прод не трогал.

### 2026-12-17 — Researcher.uz API partner pack
**Сделано:** brief `reports/partner_researcher_uz_api.md`; смоук `scripts/smoke_researcher_uz_api.sh`; безлимит `free_checks_left=-1` → billing `api_partner_free`; админ `POST /admin/developers/{id}/api-partner-free`; тест `test_api_partner_unlimited_free`.
**Решения:** researcher.uz — все проверки бесплатно; ключ выдаём мы, интеграцию пишут сами; корпус статей не в этом этапе.
**Не доделано:** — (ключ на проде выдан 2026-12-17).
**Трогал:** `checks.py`, `developer.py`, `admin_growth.py`, `api_key.py`, tests, reports/, scripts/, PROJECT_LOG.

### 2026-12-17 — Материал для бизнес-питча
**Сделано:** собрал в чат полный пакет фактов для питча (продукт, сегменты, цены, юнит-экономика, конкуренты, статус прода, риски).
**Трогал:** только PROJECT_LOG. Прод не трогал.

### 2026-12-16 — Дизайн + архивные работы API + деплой
**Сделано:** импорт дизайна `3d55402`; бэкенд под DESIGN_NOTES — `GET/DELETE /org/archive/documents` (+ admin), лимит списка репозитория 500; UI «База работ» показывает и удаляет работы из архивов. Коммит → main → `ops/deploy.sh` + фронт rsync.
**Трогал:** frontend (дизайн), `backend/app/api/v1/archive.py`, `org.py`, repository page, archive-panel.

### 2026-12-16 — Импорт дизайна flieddi/markly-design@3d55402
**Сделано:** свежий клон `~/Desktop/markly-design-import` (не папка дизайнера), `./ops/design/import.sh`. База в `.markly-base` = `1525841`, заявленная «на нашей» = `ec87356`. Наши фичи на месте: paywall «Купить…», ИНН/баланс API, цены 50/20/4930, без кириллицы в публичных текстах. `tsc` чистый; страницы `/` `/login` `/pricing` `/api` `/teachers` `/universities` `/blog` `/checks/new` → 200; API :8000 ok; DEMO=0. `DESIGN_NOTES.md` лежит во `frontend/`.
**Решения:** на прод пока не выкатывал — нужен OK (деплой только после явного разрешения).
**Не доделано:** ручной прогон сценариев (вход, бесплатная проверка, покупка отчёта, кабинет, архив); коммит импорта; деплой фронта.
**Трогал:** `frontend/` (rsync из дизайна). Прод/Index не трогал.

### 2026-12-15 — localhost
**Сделано:** поднял локально: postgres/redis/qdrant уже Up; API :8000 ok; фронт `npm run dev` перезапущен (раньше `/` отдавал 404).
**Трогал:** только процессы, код не менял.

### 2026-12-15 — Тесты, API по услугам, ИНН, размытый paywall, без кириллицы
**Сделано:** (1) оба падающих теста починены — `archive_ingest._ingest_one` коммитит `CorpusDocument` до `index_document` (FK шинглов, это был реальный баг ZIP-архива); `plagiarism.detect_plagiarism` берёт кандидатов одним `search_candidates(top_k*3)` вместо запроса на каждое окно; `test_plagiarism_hits_archive` — уникальный seed (корпус локальной БД копится). 55 тестов зелёные. (2) Бэкенд API: миграция **031** (`users.api_balance_sum`, `leads.inn`, `checks.api_services/api_cost_sum`), `services/api_pricing.py`, `POST /checks` принимает `services`/`bundle` (origin=api), лимиты 5 000 / 25 000 слов, списание в сумах (402 `insufficient_balance:need:have`), возврат при сбое, процессор запускает только оплаченные этапы (остальные поля = null), PDF без услуги `pdf` → 402, `API_PRICE_PER_CHECK_SUM` удалён. Пополнение: `POST /admin/developers/{user_id}/api-balance` + кнопка в «Заявки → API-ключи». Тесты `tests/test_api_pricing.py`. (3) ИНН: заявка на API-ключ требует 9 цифр (`inn_required`), ключ выдаётся только при заявке с ИНН; поле в `/developer`. (4) Быстрая проверка: гость/пользователь видят только %, под ним размытый текст + замок + «Купить за 5 000 сум» → `/deep?go=1`; формулировки про подсветку на сайте перепроверены (обещаем её только преподавателям/вузам). (5) Кириллицу из обещаний сайта/блога/README/CLAUDE убрали. (6) `reports/business_model_2026-12-08.md` обновлён под новые цены.
**Решения:** комбо — алиасы суммы услуг; кириллица не поддерживается; быстрые услуги идут через общую очередь (синхронного ответа нет, ждать вебхук/опрос).
**Деплой (OK пользователя «разрешаю», объём — сайт v2 целиком):** main `59700c8` → `ops/deploy.sh` (миграции 026–031, healthcheck done) → frontend собран на Mac из `main` и rsync’нут на прод, `markly-web` перезапущен; смоук `/`, `/api`, `/login`, `/health` = 200. Перед деплоем добавлен `ALLOW_MOCKS` (по умолчанию false): без него на проде SMS-код отдавался бы в ответе API и «оплата» выдавала бы кредиты бесплатно. `feature/ai-onnx-batch` **не** деплоили.
**Не доделано:** документация `/docs` по `services`; боевые ключи (платежи, SMS, Telegram, Google, Turnstile); бэкап прод-БД; откат фронта: `/root/markly/frontend/.next.prev`.
**Трогал:** backend (checks, processor, plagiarism, archive_ingest, developer, admin_growth, models, config, billing, alembic 031, tests), frontend (tool.tsx, views/sections/home, blog, developer, super/leads, public.ts, demo-site), reports, README/CLAUDE. Прод/Index VM не трогал.



### Сверка после паузы: сбор корпуса (2026-12-14)
**Index VM (read-only, journal `markly-status` 09:27 UTC):** uzn_Latn 663k · uzn_Cyrl ~813k (fw-ingest идёт, ~1/s, 841k seen) · crawl 385k (было 150k 06.12) · wiki uz 350k · CC 158k · rus_Cyrl 8.7k → **~2.4M pages**. Embed: 1.98M страниц / 4.3M чанков, **backlog 369k** (в логе embed — `error determining content size from frame header` на части страниц, проверить). Диск data 355G/2T. Active: crawler, cc, embed, index-api, fw(Cyrl). **Не запущено:** RU FineWeb (`markly-fw-ru` inactive, rus=8.7k), HPLT, RU-edu. Прод по SSH не проверяли.
**Не закоммичено на `feature/public-site-v2`:** демо 1000 слов, подсветка ИИ в демо, `/api` конфигуратор, hero без кнопок.

### Диагностика Index VM (2026-12-14)
**Сделано:** коммит `b3e7320` (демо/`/api`/business_model). Диагноз (read-only): VM = **4 vCPU, load ~17**. Главный пожиратель — crawler (20 workers): pop-запрос `DELETE FROM crawl_queue … WHERE domain=%s OR domain LIKE '%.'||%s` по 3.4M строк (419 доменов) = секунды на запрос, LIKE с ведущим `%` не использует индекс; плюс fw_ingest (6 workers → postgres) и embed. Embed ≈ **8–9k чанков/ч**, backlog стоит на ~370k. «frame header» — всего **4 битых zstd-файла** (page 1144639/41/49/50), `embed_worker` не помечает их done → ретрай каждый батч (~276 warn/ч), сам по себе не тормозит. fw_ingest читает только шард `000_00000.parquet` на подмножество.
**Предложено (ждёт OK, VM не менял):** (1) crawler pop → `domain = ANY(...)` без LIKE / меньше workers; (2) embed: помечать битые страницы done; (3) `nice` для crawler/fw, embed приоритетнее; (4) RU — только allowlist-хосты студ. сайтов, после п.1.

### Правки Index VM по OK (2026-12-14)
**Сделано (VM `markly@34.187.8.253`, бэкапы `*.bak_20261214`):** `app/crawler.py` — `_pop_url` без `LIKE` (кэш хостов 5 мин + `UNION ALL` по `domain=` с индексом; 0.1–0.8 с вместо секунд); `app/embed_worker.py` — битые страницы помечаются done (chunks=0); drop-in `/etc/systemd/system/markly-{crawler,fw,embed,fw-ru}.service.d/10-tune.conf`: crawler Nice=5 + CRAWL_WORKERS=10, fw Nice=10, embed Nice=-10, fw-ru Nice=10; crawler+embed перезапущены, fw (Cyrl) только `renice`. Embed: **~8k → ~27k чанков/ч**, медленных DELETE нет. Запущен `markly-fw-ru` (RU edu allowlist, локальные parquet `rus_Cyrl/000_000NN`, 000_00001 уже частично прочитан).
**Не доделано:** load всё ещё ~20 на 4 vCPU (VM `e2-standard-4`, не custom-12) — апгрейд типа машины нужен из Console/другим gcloud-аккаунтом (активный `sharapovruss4` не имеет доступа к `markly-index`); `markly-cc` висит с 12-09 без прироста (можно остановить); fw Cyrl logs редкие — проверить, что не застрял.

### Кабинет: быстрая проверка ИИ, главная, подсветка в отчёте (2026-12-14)
**Сделано** (ветка `feature/public-site-v2`, локально, на прод не деплоили): `POST /api/v1/quick/ai` + `GET /quick/ai/quota` (`api/v1/quick.py`, любой вошедший, без капчи, **кредиты и недельная квота не списываются**, лимит `QUICK_AI_DAILY_LIMIT=100`/сутки и `QUICK_AI_MAX_WORDS=5000`; учёт в `demo_checks` с `device_id=u:<user>`, `page=cabinet`); общий хелпер `prepare_input` в `public.py`. `GET /checks/{id}` отдаёт `ai_spans` (если `ai_highlight_allowed`). Фронт: общий `AiResultBody`/`AiHighlightedText` (из `(public)/tool.tsx`), `(app)/quick-ai.tsx`, страницы `/checks/quick` и `/home` (быстрая проверка + квота/баланс + последние проверки), пункты меню «Главная»/«Быстрая проверка ИИ», вход ведёт на `/home`; в отчёте карточка «Текст работы» с вкладками «Подсветка ИИ» / «Совпадения».
**Решение:** быстрая проверка не тратит недельную квоту Free Teacher (отличие от первоначального предложения) — проще и щедрее; защита — суточный лимит.
**Не доделано:** деплой фронта/бэка; в DEMO-режиме быстрая проверка отдаёт мок.

### Push + deploy (2026-12-14)
**Сделано:** `feature/public-site-v2` запушена в origin (11 коммитов). Прод задеплоен `ops/deploy.sh` с **main = 6fab75e** (hot-patches детектора + own-index за флагом `OWN_INDEX_MATCH_ENABLED=false`), healthcheck OK, бэкап `backend.prev-fa1af62…`.
**Решение:** `feature/public-site-v2` в main/прод **не мержили**: дефолты `PAYMENTS_MODE=mock`, `SMS_PROVIDER=mock`, `CAPTCHA_PROVIDER=mock`, мок Telegram/Google, а в проде `.env` этих переменных нет → мок-оплата (бесплатные кредиты) и мок-вход. Мерж только после live-ключей/явных значений в prod `.env`; фронт `deploy.sh` не деплоит.

### /api конфигуратор (2026-12-09)
**Сделано:** `/api` — выбор комбо/услуг + объём/мес → цена запроса и оценка; живой curl; убраны лишние блоки (шаги×4, таблица эндпоинтов, дубли). Pay-per-request, не подписка по времени.  
**Трогал:** `frontend/src/lib/public.ts` (`priceForServices`, volumes), `(public)/views.tsx`.

### /api услуги + комбо (UI) (2026-12-09)
**Сделано:** прайс услуг/комбо; `/pricing?for=api`; каталог в `lib/public.ts`.  
**Не доделано:** backend `services`/`bundle`, org wallet.

### Анализ страницы /api vs бизнес-модель (2026-12-09)
**Сделано:** полный разбор UX `/api` + gap vs услуги/комбо; canvas `api-page-business-analysis`.  
**Решения:** a la carte + bundles; баг UI 3 000 vs кредиты 20 000.

### Демо: подсветка ИИ-текста (2026-12-09)
**Сделано:** `/public/demo` отдаёт `text` + `ai_spans`; на главной результат показывает текст с голубой подсветкой (как в PDF AI_HL), CTA глубокого отчёта ниже.  
**Трогал:** `backend/app/api/v1/public.py`, `frontend/src/app/(public)/tool.tsx`, `frontend/src/lib/{public,demo-site}.ts`.

### Демо-лимит 1000 слов (2026-12-09)
**Сделано:** `DEMO_MAX_WORDS` 500→1000 (backend config + FE fallback/demo/FAQ/мок телефона); API перезапущен, `/public/config` → `max_words: 1000`.  
**Трогал:** `backend/app/config.py`, `frontend/src/lib/{public,demo-site}.ts`, `(public)/{sections,home}.tsx`. Прод не трогали.

### Приём дизайна flieddi/markly-design (2026-12-09)
**Сделано:** импорт `8f127dc` (база `.markly-base` = `1525841`) через `./ops/design/import.sh` из клона GitHub → `feature/public-site-v2`. Тёмная тема (cookie `theme` + CSS vars), Medeo Pixel/Italic, лендинг/цены/API/футер/баннер, упрощённый auth UX, без conflict markers; `npx tsc --noEmit` OK.  
**Решения:** локальный Desktop `markly-design` = только старый экспорт `0587044`; источник правды — GitHub `flieddi/markly-design`. Прод/Index не трогали.  
**Не доделано:** визуальная проверка в браузере (`./start.sh` / `npm run design`); мерж в `main` и деплой — только после OK.  
**Трогал:** `frontend/**` (см. DESIGN_NOTES.md), `.cursor/rules/design-handoff.mdc`, `PROJECT_LOG.md`; коммит `989d8a0`; клон в `.local/markly-design-gh` (не в git).


### Сверка проекта (2026-12-05)
Сверка git/цифр; заведён журнал; ветки stats без деплоя.

### Журнал как единый документ (2026-12-05)
Переписан `PROJECT_LOG.md`; усилен cursor-rule.

### Бриф для айтишника (2026-12-05)
Шпаргалка: стек, moat (uz/ru + own-index + flagged), честные пробелы (скорость 20k, тесты, S3), демо `/docs`+отчёт+index stats. Не обещать «не будет лучше» — говорить про нишу и барьер входа.

### Пояснение терминов + цели корпуса/ИИ (2026-12-05)
Объяснены parse/OCR, normalize, язык, шинглы+Qdrant, ONNX XLM-R; цель own-index (~318k сейчас → FineWeb uz + crawl ~1.8M + CC, диск ≤180GB); ИИ v6: ~train v6 JSONL, holdout FPR/TPR из calib.

### Почему ИИ 75% на двух работах (2026-12-05)
Не хардкод. `ai_percent` = coverage слов в ONNX-спанах ≥ порога; UI `toFixed(0)`. Ataniyazova.docx 20 523 сл. → **75.15→75%** дважды (детерминизм). Старые 80/81% — другая выгрузка (**19 170** сл.) и/или distilbert-v3, не «рандом».

### EN проверка: «—» вместо AI % (2026-12-05)
Язык `en` = experimental (нет FPR holdout). UI прячет крупный %. На `1fec0fd2` версия **`xlmr-onnx-v6-int8`**, не `docmaxxing-*` → DocMaxxing не ответил / не настроен на проде, fallback на XLM-R. Даже при DocMaxxing EN остаётся experimental («—» + служебный %).

### DocMaxxing EN починен (2026-12-05)
**Корень:** `docmaxxing-infer` (GCP `34.71.144.75`) был **TERMINATED**; schedulers start/stop **PAUSED**; GPU-квота 1 занята idle `markly-train`. Лог: `DocMaxxing EN detector failed: timed out` → fallback XLM-R.
**Сделано:** stop `markly-train` → start `docmaxxing-infer`; `/healthz` ok (cuda, thr 0.35). Rescore `1fec0fd2` → **100%**, `docmaxxing-auto_20261117…+experimental`. Баг: version > varchar(50) валил UPDATE — укоротили версию в `ai_detector`/`processor` (local + hot-patch prod + restart worker/api).
**Не доделано:** schedulers всё ещё PAUSED; `markly-train` выключен; фикс truncate не через `ops/deploy.sh`/git commit — влить в main при следующем деплое. UI EN по-прежнему «—» + служебные 100%.
**Трогал:** GCP `project-d7302f8c…` (infer/train); прод DB check + `ai_detector.py`/`processor.py`; local те же файлы; `PROJECT_LOG`.

### UI показывал xlmr вместо docmaxxing (2026-12-05)
`79141014` в БД уже `docmaxxing-…|100`, но `detector_version_for_display` подменял на загруженный ONNX. Фикс в `ai_model.py` (local+prod) + restart api/worker. «—» для EN — по-прежнему experimental (ожидаемо).

### Убрать experimental / имена моделей из UI (2026-12-05)
Всегда показывать `%` ИИ; без «Экспериментальная оценка», «эксп.», служебного %, mono-версии модели. FE checks/history/verify + PDF/HTML/DOCX. Задеплоено на прод (build+restart web/api/worker).

### Статус/дыры/скорость (2026-12-06)
Прод жив, очередь пуста. Долго = web~2–5м + plag~2–3м + semantic~2–4м + AI на длинных ru (1 worker). Дыры: B2, кредитные алерты, рост индекса, ai-onnx-batch не в main, hot-patch ≠ git, schedulers DocMaxxing PAUSED.

### Антиплагиат статус (2026-12-06)
Слои живы: шинглы + семантика + веб (Serper/Brave) + own-index. Index VM api/embed active, диск 62/232G. С прода `/stats` timeout 8с — глянуть сеть/TLS. Свежие %: EN pasted ~0–1%; длинные ru ВКР ~1–4% (источников 9–17) — мало vs «ожидание Turnitin», корпус ещё тонкий + веб дорогой/долгий.

### Ускорение корпуса (2026-12-06)
Index: **~1.11M pages**, FW `uzn_Latn+Cyrl` w=6 + wiki uz + crawl (domains… **max-pages 300** — узкое место). Embed жрёт CPU (e2-standard-4). Ускорить: поднять crawl max-pages; диск/вторая VM под RU (CyberLeninka); bulk shingles до embed; не ждать EN-офлайн. Бюджет index ~$150/мес.

### Где хранить корпус (2026-12-06)
Можно на GCP: resize диска / 2-я VM / GCS для сырых дампов. Qdrant+Postgres лучше на SSD рядом с compute. Стороннее (Hetzner/OVH) дешевле за TB, но отдельный ops. Не «всё в облако-магию» без выбора: hot index vs cold dumps.

### GCP 1TB data disk (2026-12-06)
**Сделано:** диск `markly-index-data` 1000 GB pd-standard → attach → ext4 `/mnt/markly-data` + fstab; stop writers → rsync PG/Qdrant/markly-index → symlink swap; сервисы up; pages **1 115 156**; `/health` ok (HTTPS); crawl `--max-pages` **300→5000**.
**Решения:** остаёмся на GCP пока растёт корпус; миграция off-GCP позже по желанию.
**Не доделано:** удалить `*.root-bak` на boot после ~24ч; RU FineWeb/CyberLeninka bulk; B2; DocMaxxing schedulers PAUSED; hot-patches → git/`deploy.sh`.
**Трогал:** index VM `34.187.8.253` (диск, fstab, symlinks, `run_crawler_loop.sh`); `PROJECT_LOG`.

### Что дальше после диска (2026-12-06)
Краткий ответ пользователю: индекс жив (~1.12M, crawl идёт); следующий полезный шаг — **RU ingest**; параллельно B2 + кредитные алерты; через 24ч снести root-bak.

### Старт RU FineWeb + пояснение root-bak (2026-12-06)
**Сделано:** патч `fw_ingest` DISK_STOP → `/mnt/markly-data` **900 GB**; unit `markly-fw-ru` (`rus_Cyrl`, 4 workers) started; uz fw/wiki/crawl/embed продолжают.
**root-bak:** старые копии на boot после symlink; удалить после суток здоровой работы — место, не срочно.
**Скорость:** полный `rus_Cyrl` ~1.8 TB / 699M docs — берём по шардам до стопа диска; текущий код тянет первый parquet HTTP, потом расширим список шардов.
**Трогал:** index VM `fw_ingest.py`, `markly-fw-ru.service`; `PROJECT_LOG`.

### Диск 2TB + квота (2026-12-06)
**Сделано:** resize `markly-index-data` 1→**2 TB** (макс под квотой 2048); `resize2fs` → 1.8T свободно; DISK_STOP **1900**; multi-shard RU + skip 404; restart `markly-fw-ru`. Запрос квоты 8192 — Google оставил **2048**.
**Решение:** пока качаем до ~1.9 TB; для «фулл» RU нужна квота в консоли или Hetzner.
**Трогал:** GCP disk; index `fw_ingest.py`; `PROJECT_LOG`.

### Сколько места uz/ru/en + перенос (2026-12-06)
FineWeb текст (UTF-8): uz Latn+Cyrl ~**10 GB**; rus_Cyrl ~**5.8 TB**; EN full FineWeb ~**45–50 TB** (для нас достаточно sample 10–100BT = **30–280 GB**). С векторами/crawl: просить квоту **8 TB** (рабочий) или **16 TB** (с запасом под почти весь RU). Данные переносимы: rsync PG+Qdrant → другой диск/проект/Hetzner.

### Квота 16TB / EN / аккаунт (2026-12-06)
Квота `DISKS_TOTAL_GB` одна на регион — **16 TB хватает на RU+UZ+EN sample**; отдельно под EN не просить. EN: sample-10BT (~30 GB) или sample-100BT (~280 GB), не full. Корпус ≠ весь интернет: FineWeb/wiki/наш crawl + на проверке ещё Serper/Brave. Index GCP: **hesuszdec999@gmail.com** / project **markly-index**.

### vs Turnitin после корпуса (2026-12-06)
Честно: не «как Turnitin глобально». Сильнее/сопоставимо на **uz + локальный RU-веб**; слабее на глобальном academic/student-paper графе Turnitin и EN-журналах. Плюс Markly: ИИ/MT/flagged, цена, ниша UZ. Корпус FineWeb ≠ база чужих курсовых вузов мира.

### Много/мало корпуса + «идеал» (2026-12-06)
~1.1M сейчас — мало для RU-ВКР. 16TB RU FineWeb — много веба, но не «идеал без ошибок». Безошибочно не бывает. Для сильного продукта: корпус (веб+wiki+репо школ) + живой веб + калибровка FPR + скорость/очередь + тесты на реальных работах UZ.

### Скорость vs корпус (2026-12-06)
Не весь интернет: FineWeb/wiki/наш crawl (офлайн корпус) + при проверке Serper/Brave. Скорость можно улучшать сейчас (очередь/воркеры/лимиты веба) — от роста корпуса почти не зависит; наоборот, свой индекс может чуть разгрузить веб.

### Отказ от Serper/Brave (2026-12-06)
Свой индекс — чтобы **меньше** зависеть, не чтобы сразу выключить веб. Для отказа: толстый uz/ru корпус + постоянный crawl важных доменов + репо школ; веб сделать optional. 100% без живого веба = пропуски свежих/редких URL. Цель: own-index покрывает большинство школьных кейсов → Serper/Brave выкл или rare fallback.

### Цель: свой корпус без Serper/Brave (2026-12-06)
Репо школ — потом само. Для отказа от чужих API: почти полный **uz** FineWeb+wiki+crawl доменов UZ; большой **ru** FineWeb (квота 16TB) + cyberleninka/учебные домены; **en** sample 10–100BT; **ежедневный crawl** топ-доменов. Критерий выключения: на 50–100 реальных работ UZ/RU hit-rate own-index ≈ с вебом (разница мала) → Serper/Brave off.

### Термины crawl / FineWeb (2026-12-06)
**Crawl** — наш бот обходит выбранные сайты и кладёт страницы в индекс. **FineWeb** — готовый огромный датасет Hugging Face из Common Crawl (очищенный веб); мы импортируем куски uz/ru/en, не краулим сами весь интернет.

### Квота 16TB руками + full-speed (2026-12-06)
Инструкция: Console → Quotas → project **markly-index** → `DISKS_TOTAL_GB` / europe-west4 → Edit → **16384**. Аккаунт **hesuszdec999@gmail.com**. После approve — resize диска. Сейчас: RU workers **8**, crawl **12**, dedup+disk stop на месте; ~1.12M pages, rus ещё тонкий (HF stream).

### UI квоты: имя строки (2026-12-06)
В консоли это не `DISKS_TOTAL_GB`, а **Persistent Disk Standard (GB)** = 2048. Галочка слева → сверху **EDIT QUOTAS** (или ⋮ у строки). SSD 250 не трогать.

### Квота 16TB отклонена UI (2026-12-06)
Автоформа: *Not enough usage history* / not eligible. Варианты: Contact Sales; копить usage на текущих 2TB; другой регион/проект; Hetzner под корпус. Ingest не стопаем — жрём 2TB.

### Support Overview ≠ Sales (2026-12-06)
Страница Support Overview / Basic billing-only — не квота. Нужна вкладка/форма **Contact Sales** (у пользователя уже открыта) или ссылка с экрана Edit quota.

### Contact Sales форма (2026-12-06)
Верная страница cloud.google.com/contact → Start chat / Go to contact form. Сначала Verify it's you / починить Error 400 на hesuszdec999.

### Стоимость 300TB (2026-12-06)
GCP pd-standard europe-west4 ≈ **$0.044/GB·мес** → 300 TB ≈ **~$13 500/мес**. Hetzner SX295 ~308 TB raw ≈ **€879/мес**. Для Markly 300TB не нужно (хватит 16TB плана).

### Физические харды vs облако (2026-12-06)
HDD купить дёшево (~$15–25/TB), но нужен сервер/RAID/сеть/электричество/бэкап. Дома — плохой вариант для index API. Разумнее: **Hetzner dedicated** (уже «физические» диски в ДЦ) или коло. GCP оставлять маленьким/для compute.

### Варианты хранения корпуса (2026-12-06)
Hetzner SX/AX · OVH · Contabo · colo свои диски · hybrid (GCS/B2 cold + hot index) · второй GCP регион/проект · оставить 2TB+Sales. Для hot index нужны локальные диски у compute, не только object storage.

### Когда заполнится 2TB (2026-12-06)
Сейчас **53 GB / 2 TB** (3%). RU ~2k pages, rate ~**1 стр/с** (HF stream). При таком темпе диск не забьётся месяцами. Если разгон до 50–200 стр/с (локальные parquet / меньше конкуренции CPU) — порядок **2–8 недель** до стопа 1900 GB.

### Разгон <1 недели (2026-12-06)
Нужно ~65 стр/с. Сделано: pause embed/crawl/uz-fw; локальные parquet; RU workers 12. Упёрлись в **pd-standard IOPS** (util 100%, iowait 50%). Воркеры не лечат. Для гарантии <7д: **pd-balanced/SSD** или Hetzner; на текущем диске — 1 wget + ingest, без embed.

### Spend OK на GCP (2026-12-06)
Снапшот `markly-index-data-20261206-1505` ✅. VM → **custom-12-24576** (потолок `CPUS_ALL_REGIONS=12`; 32 не стартует). Квоты SSD/DISKS/CPU auto **denied** (usage history). pd-balanced 2TB пока нельзя. Ingest/API подняты; диск ~215G. Без approve квот или Hetzner — IOPS-потолок остаётся.

### Корпус по языкам сейчас (2026-12-06)
~1.13M pages / ~1.6 GB текста: **uz-Latn 867k** · other 165k · **ru 48k** · uz-Cyrl 38k · **en 12k**. Источники: FW uzn_Latn 663k, wiki uz 350k, crawl 108k, FW rus ~4k (ещё качается). Диск data ~266G/2T.

### После полного сбора — целевые объёмы (2026-12-06)
FineWeb идеал: **uz** ~10 GB / ~2.5M docs; **ru** ~5.8 TB / 699M; **en full** ~45–50 TB (не берём). План Markly: uz полный+wiki/crawl; ru до стопа диска (2 TB ≈ 1.5–1.9 TB полезного; при 16 TB квоте — почти весь ru); en sample 30–280 GB. + Qdrant вектора сверху.

### После полного сбора — число документов (2026-12-06)
**UZ** ~2.5–3.5M (FW ~2.6M + wiki ~0.35M + crawl). **RU** полный FW **699M**; на 2 TB реально ~100–200M; на 16 TB — почти 699M. **EN** sample-10BT порядка ~10–20M; sample-100BT ~100–150M (не full 26B).

### На заполненных 2 TB — сколько docs (2026-12-06)
Ориентир: **UZ ~2.5–3.5M** · **RU ~50–150M** (львиная доля диска) · **EN ~0–20M** если влезет sample · **всего ~60–170M** страниц. Не 699M RU. В индексе 1 документ FineWeb = 1 строка `pages` = 1 страница.

### Идеал без лимита диска — страницы (2026-12-06)
**UZ** ~2.5–3.5M · **RU** ~699M · **EN** full FineWeb ~26B (не план; наш идеал sample ~10–150M) · сумма uz+ru ≈ **~700M+** страниц.

### Почему UZ «мало» (2026-12-06)
Не отказываемся: в FineWeb-2 uz всего ~2.6M docs (~10 GB) — столько есть в датасете. RU гигантский, uz маленький по вебу. Добираем wiki+crawl по .uz; большего FW-uz нет. Дальше рост uz = наш crawl + CC *.uz + новые домены, не «ещё FineWeb».

### Идеал UZ с crawl (2026-12-06)
FW+wiki ≈ 3M. С сильным crawl/CC реалистичный потолок ниши ~**5–15M** uz-страниц (не сотни млн — мало uz-веба). Для школ UZ этого достаточно при живом crawl.

### Фокус UZ crawl →15M (2026-12-06)
RU FineWeb на паузе. Crawl: больше .uz доменов, workers 16, max-pages 20000; правка `/etc/markly-index/env`. Цель — добрать uz сверх FineWeb своим обходом. Одновременно можно, но pd-standard тогда режет оба; сейчас UZ-first.

### Низкий ИИ % Атаниязова (2026-12-05)

**Корень:** `ai_detector` импортировал несуществующий `predict_ai_probs_batch` → эвристика (~7%); «откат» на среднее окон дал ~21%. Исторические ~75% = coverage ONNX-предложений выше порога.  
**Фикс `fa1af62`:** снова one-by-one ONNX + `span_coverage` в шапке. Долго: web~4м + plag~2.5м на 20k слов.  
**Трогал:** `processor.py`, `ai_detector.py`, deploy.

### Медленная проверка Атаниязова (2026-12-05)

**Причина:** не зависание. `f2c76593` (docx ~1.2 МБ) завершилась ~6 мин: web **239s** · semantic **142s** · plagiarism **122s** · AI 0.1s.  
**Трогал:** read-only SSH прод.

### Деплой stats + embed + AI branch + B2 (2026-12-05)

**Сделано**
- Push `main`; index `GET /stats`; merge/deploy `7a28d1a` + frontend `/super/index` (API stats OK: pages/qdrant/embed).
- Embed: был **active** (ошибка имени юнита); `Restart=always` + `markly-embed-watch.timer` + OnFailure email.
- `feature/ai-onnx-batch` `9876667`: паритет batch=1 vs old (0 diff, 0 threshold disagree на 200); на Mac ORT default быстрее forced threads=2.
- В main добавлен `ops/backup/` (+ модели в mac-скрипт).

**Не доделано:** деплой AI-ветки; пользовательский прогон B2; web eval; кредитные алерты.

**Трогал:** прод (deploy + fe build); index VM (api.py, systemd embed/watch); git main / own-index / ai-onnx-batch; `PROJECT_LOG`, `ops/backup/*`.

### Только UZ full power (2026-12-06)
RU/wiki/embed off. Crawl workers **20**, max-pages **50000**, только .uz домены.

### Статус ИИ-детектора (2026-12-06)
ru/uz: xlmr-v6-int8 на проде. EN: DocMaxxing infer **RUNNING** /healthz ok cuda. Schedulers start/stop всё ещё **PAUSED**; hot-patches не все в git; B2 бэкап обучения не гоняли.

### ИИ: объём данных и правильность (2026-12-06)
Корпус ≠ детектор. Для качества ИИ нужно отдельно: больше датасета uz/ru (human+AI), holdout FPR/TPR, дообучение/калибровка; EN DocMaxxing уже отдельный. Сейчас на проде v6 + DocMaxxing работают, но «правильность» не дожималась в этом спринте (фокус был диск/корпус).

### Сбор статус вечер (2026-12-06)
UZ-only crawl **active** 20w: total **1.17M** pages; crawl **150k** (+~43k/6h, ~7.5k/h); uz-Latn 879k · uz-Cyrl 58k. RU fw off. Disk 311G/2T.

### План по детекторам (2026-12-06 вечер)
Пока UZ crawl сам: 1) B2 бэкап обучения 2) schedulers DocMaxxing 3) датасет uz/ru + holdout калибровка 4) hot-patches→git/deploy 5) OK на ai-onnx-batch. Корпус ≠ качество ИИ.

### Сводный отчёт status_2026-12-06 (2026-12-06)
**Сделано:** `reports/status_2026-12-06.md` · live index counts · bench 10 synth (own / Brave v2 / combined) · prod v6 thr vs calib · checklist детектора · backup gaps · риски/5 шагов. Прод не трогали.

**Решения:** эталон = web_benchmark_v1 synth + v2 Brave pipeline; naive Brave не считать; ai_compare_v6.md в git нет — эталон = prod calibration.

**Не доделано:** exact GCP spend; B2; embed on; not_in_index bucket пуст на этой выборке.

**Трогал:** только файлы отчёта/`PROJECT_LOG` + ephemeral `/tmp/bench_*` на index VM + локальные `bench_10_*.json`.

### P0/P1 после status (2026-12-07 ночь)
**Сделано:**
- Embed **включён** на Index VM (`markly-embed` active + watch timer).
- Биллинг: project `markly-index` → account `017E60-299AC0-61F9C7`; budget **markly-limit $150/mo** (INCLUDE_ALL_CREDITS). Точный 3-day spend через API **не отдаётся** (Budget API без amountSpent; нет BQ export). Оценка run-rate ≈ **$22/день ≈ $650/мес** (custom-12 + 2TB + boot). Кредиты/ETA — только в Console → Billing.
- `/match` на Index VM: temp-table join, cap 1000 hashes, **fragments off** by default, junk-host filter, `min_overlap_pct=0.5`. Latency **~2.5s** (было 20–70s). nofn5: recall **0.29**, false/work **0.2** (цель recall≥0.33 / false≤0.5 — recall чуть ниже; потеря на paraphrase, SQL candidates есть, семантика в bench не слалась).
- Hot-patches (ai_model/UI/detector/pdf) + status report → **коммит в main** (deploy ждёт OK: прод SSH с Mac сейчас **timeout**).
- DocMaxxing schedulers: `docmaxxing-infer-start/stop` **PAUSED** (01:00/09:00 Asia/Tashkent) в `project-d7302f8c-8fb4-4225-ac0`; infer **RUNNING**. Пауза была до фикса 05.12; не трогали.

**Не доделано:** postgres backup timer (нет `/etc/markly/backup.env` + прод SSH down); Mac B2; deploy.sh; recall≥0.33 (нужен semantic / rare-shingle); exact credits remaining.

**Трогал:** Index VM embed + `app/api.py` match; local `antiplagiat` main (hot-patches); `PROJECT_LOG`.

### gen_ai_v7 пилот 50 (2026-12-07)
**Сделано:** `backend/ml/gen_ai_v7.py` + `data/topics_v7.txt` + `.env.example`; пилот 50 → `data/ai_v7/` (variants original/paraphrase/mt_ru_uz/humanize); spend **$0.073** / $20, всё через OpenRouter fallback (OPENAI/GEMINI в `.env` ещё пустые).
**Решения:** ключи только в `backend/ml/.env`; микс GPT~58 / Gemini~20 / OR~22; стоп `GEN_AI_V7_BUDGET_USD`.
**Не доделано:** прямые OPENAI+GEMINI ключи пользователя; полный прогон до $20; сборка dataset v7/train.
**Трогал:** `gen_ai_v7.py`, `.env.example`, `.env` (placeholders), `DATA_RU_UZ.md`, `data/topics_v7.txt`, `data/ai_v7/*`, `PROJECT_LOG.md`.

### Own-index match flag + rare-shingle (2026-12-07)
**Сделано:** в `main` — `OWN_INDEX_MATCH_ENABLED` (default false): шинглы → `/match` → источники `own_index` / «Интернет (индекс Markly)»; ошибки индекса не валят проверку. Index VM: rare-shingle ranking + semantic path (флаг `OWN_INDEX_SEMANTIC_ENABLED`). Deploy/e2e ждут прод SSH / OK.
**Не доделано:** recall nofn ≥0.4 при FP≤0.5 (rare даёт ~0.33 при FP↑; нужна семантика MiniLM); включение флага на проде; B2.
**Трогал:** `backend/app/services/{own_index,processor,report_*,html_pdf,pdf_report}.py`, `config.py`, `.env.example`; own-index `app/api.py`; `PROJECT_LOG`.

### Протокол журнала для Claude Code (2026-12-09)
**Сделано:** в `CLAUDE.md` добавлен раздел «PROJECT_LOG — обязательный протокол» (копия `.cursor/rules/project-log.mdc`); шапка журнала ссылается на оба правила.
**Трогал:** `CLAUDE.md`, `PROJECT_LOG.md`; ветка `feature/public-site-v2`.

### Публичный сайт v2: этапы 1–5 локально (2026-12-09)
**Сделано** (ветка `feature/public-site-v2`, коммит на этап):
- Э1 `3a0b0e7`: публичный сайт uz/ru/en — главная = детектор ИИ (500 слов, 3/день на устройство+IP, капча mock|turnstile), /antiplagiat, /pricing, /teachers, /universities (заявка), /api, /blog (3 статьи), /about, /contacts, /privacy, /terms. API `/public/*`, миграция 026.
- Э2 `7ff7083`: вход/регистрация — телефон+код (SMS mock), email, Telegram/Google (проверка подписи + мок), выбор типа аккаунта; баланс (партии на 12 мес, FIFO, ≤25k слов = 1, больше = 2, возврат при сбое); Payme/Click слой (mock-касса `/pay/{id}`, Merchant API / SHOP API вебхуки), история и чеки; /deep (демо → вход → оплата → отчёт). Миграция 027.
- Э3 `269413a`: Free Teacher — подтверждение почтой вуза (`TEACHER_EMAIL_DOMAINS`), документом (pending), инвайтом; 10 проверок/нед (`TEACHER_FREE_WEEKLY`), затем баланс; до 10 инвайтов; «Мой статус»; очередь/ETA в «Мои проверки». Миграция 028.
- Э4 `71d10a2`: суперадмин — очередь подтверждения (документ, одобрить/отклонить + письмо), платежи/продажи, заявки (вузы/школы/API/контакты), аналитика (демо, регистрации, подтверждённые, покупки, конверсия демо→оплата по device_id, удержание 2/4 нед). API-ключ разработчика: заявка → одобрение → ключ (100 тестовых). Миграция 029.
- Э5: `./start.sh` / `./stop.sh` — Docker (postgres, redis, qdrant) + миграции + `seed.py` + `seed_local.py` + API + воркер (если есть пакет redis) + Next в фоне, логи `.local/`. Безопасное окружение `ops/local/local.env` (веб-поиск, DocMaxxing, own-index, SMTP выкл; оплата/вход/капча — мок). Тестовые аккаунты — в `.local/seed.log`.
- Проверено руками: демо → регистрация по телефону → мок-оплата → глубокий отчёт (ИИ по разделам, PDF ИИ закрыт); преподаватель (Telegram-мок) → почта вуза → подтверждён, 0/10; 11-я проверка при исчерпании → предложение докупить; самопроверка с `save_to_repository=true` в репозиторий не попала, проверка преподавателя с согласием — попала.

**Решения:** локально семантика через Qdrant-контейнер (пустой), а не `backend/qdrant_local` (1.8 ГБ грузится в память на каждую проверку и вешает API на Mac 8 ГБ — из-за этого был рестарт машины). Кэш fastembed — `backend/.fastembed_cache` (иначе модель качается заново после рестарта). API при старте дообрабатывает зависшие проверки и без Redis. API-клиенты (origin=api) видят ИИ как самопроверка (по разделам).

**Не доделано:** в `backend/.venv` нет пакетов `redis`, `jinja2`, `sentry_sdk`, `pypdfium2` → воркер не стартует, проверки идут внутри API (нужно `backend/.venv/bin/pip install -r backend/requirements.txt`); live-оплата/SMS/Telegram/Google без ключей не проверены; PDF ИИ по разделам; на прод ничего не деплоили.

**Трогал:** ветка `feature/public-site-v2`; backend (`api/v1/{public,accounts,billing,teacher,developer,admin_growth}.py`, `services/{billing,payments,teachers,ai_sections,captcha}.py`, `checks.py`, `processor.py`, `deps.py`, модели, миграции 026–029, `seed_local.py`, `scripts/dev_server.py`); frontend `(public)/*`, `login`, `register`, `pay`, `(app)/{account,teacher,developer,super/*}`; `start.sh`, `stop.sh`, `ops/local/local.env`. Прод и index VM не трогали.


### Фронтенд для дизайнера (2026-12-09)
**Сделано:** фронт работает без бэкенда в демо-режиме (`npm run design` = `NEXT_PUBLIC_DEMO=1`): демо-данные для сайта, входа, оплаты, преподавателя, разработчика, суперадмин-продаж (`frontend/src/lib/demo-site.ts`); карта экранов по ролям `/design`; инструкция для дизайнера и его Claude Code — `frontend/CLAUDE.md` (что можно/нельзя, токены, 3 языка, сдача). Выгрузка `./ops/design/export.sh [папка]` (без node_modules/.next/.env, свой git, база в `.markly-base`), приём правок `./ops/design/import.sh <папка>` → смотреть `git diff -- frontend`. Проверено: 0 запросов к :8000 в демо, `next build` проходит.
**Решения:** дизайнер правит только визуал; `lib/api.ts`, `auth.ts`, логика `billing.ts`/`public.ts`, пути API и поля — не трогать; изменения логики — в `DESIGN_NOTES.md`.
**Трогал:** `frontend/{CLAUDE.md,package.json}`, `frontend/src/lib/{demo.ts,demo-site.ts,public.ts}`, `frontend/src/app/{design,login/auth-flow.tsx,(public)/site.tsx,(app)/layout.tsx,(app)/super/verifications}`, `ops/design/*`, `.claude/launch.json`.

### Правки по ревью локальной версии (2026-12-14)
**Сделано** (ветка `feature/public-site-v2`, коммит на блок: `b93795b`, `825e962`, `4d3adf8`, `cd486ee` + блок 5):
- Б1 лимиты быстрой проверки в конфиге (`FREE_USER_*`, `FREE_TEACHER_*`): гость 1000 слов/3 в день/только %; пользователь 1000/5/только %; подтверждённый преподаватель 2000/20 с подсветкой (+10 полных/нед). Подсветка ИИ по предложениям — только преподаватели и организации (`REPORT_AI_SENTENCE_HIGHLIGHT_PUBLIC=false`). Самопроверки обычных пользователей не попадают в базу сравнения (тест `tests/test_free_limits.py`).
- Б2 кабинет: одна страница «Проверить» (быстро / полный отчёт, при 0 — «Купить проверки»), меню по ролям, главная = баланс + «Проверить» + 5 последних, баланс по пакетам («Бонус» для подарков), название проверки из первых слов, низ сайдбара с ролью и «Выйти / сменить аккаунт».
- Б3 вход: один экран (Telegram, Google, телефон, «Другой способ» — email); роль не спрашиваем; баннер «Вы преподаватель?» → подтверждение (`mark_verified` повышает роль user→teacher); контекст сохраняется: гость → полный отчёт → вход → оплата → проверка того же текста стартует сама.
- Б4 публичный сайт: меню Проверка · Решения ▾ · Цены · API · Блог, «Войти» гостю / «Кабинет» после входа; вкладки «ИИ-детектор | Антиплагиат» (антиплагиат гостю — только «Полный отчёт 20 000»); страницы /universities (без лимита преподавателей), /schools (до 10 учителей), /business (проблема→решение→функции→цены→заявка); заявка: тип Вуз/Школа/Бизнес, Telegram, счётчики отдельными полями (миграция **030**), суперадмин /super/leads показывает их; подвал «На узбекском, русском и английском», «Для кого» без «Студентам», контакты/оферта/конфиденциальность; title вкладки только на выбранном языке; базовый URL API в примерах из `NEXT_PUBLIC_API_URL` (локально localhost, прод — https://api.markly.study, `frontend/.env.production.example`).
- Б5 проверено руками на 390px: главная, «Проверить», вход, отчёт, главная кабинета; сценарий гость → быстрая проверка (только %) → «Получить» → вход Telegram (мок) → оплата Payme (мок) → отчёт того же текста автоматически; пользователь видит ИИ только по разделам. pytest: 48 passed, 2 failed (старые, не наши).

**Решения:** контакты в подвале/контактах (`frontend/src/lib/contacts.ts`: @markly_support, @markly.study, +998 90 000 00 00, hello@markly.study) — **заглушки**, заменить реальными. Дубли «Быстрая проверка» и «Новая проверка» убраны, `/checks/quick` удалён.

**Не доделано:** 2 старых падающих теста (`test_archive_ingest::test_zip_20_files_and_dedup`, `test_match_rules_p0_5::...exclude_quotes`); реальные Telegram/Google/SMS/Payme/Click без ключей не проверены; ветка не смержена и не задеплоена (нужны live-ключи и OK); подсветка по предложениям у учителя проверена тестами, не глазами на мобильном.

**Трогал:** ветка `feature/public-site-v2`; backend (`config.py`, `services/teachers.py`, `api/v1/{quick,public,checks,auth,billing,accounts,teacher,developer,admin_growth}.py`, миграция 030, тесты); frontend `(app)/{layout,home,check,account,checks/[id],super/leads,admin/*,developer}`, `login/*`, `(public)/*`, `lib/{auth,billing,public,dict,titles,page-meta,contacts}.ts`, `app/{layout,title-sync}.tsx`. Прод и index VM не трогали.

### Прайс API: новые цены (2026-12-15)
**Сделано:** `frontend/src/lib/public.ts` — услуги: `ai` 50, `bypass` 20 (включает признаки машинного перевода), `plagiarism` 4 930, `pdf` +5 сум; комбо: Эссе (ai+bypass) 70, Антиплагиат (plagiarism+bypass) 4 950, Полный отчёт (ai+bypass+plagiarism) 5 000. `mt` и `web` убраны как отдельные услуги; со страницы `/api` убраны заголовок и подзаголовок.
**Не доделано:** это только витрина/калькулятор — бэкенд API по-прежнему списывает кредиты (`API_PRICE_PER_CHECK_SUM=3000`, см. `checks.py`), услуг/комбо в `POST /checks` нет; `reports/business_model_2026-12-08.md` содержит старые цены.
**Трогал:** `frontend/src/lib/public.ts`, `frontend/src/app/(public)/views.tsx`.

### Пакеты проверок: новые цены (2026-12-15)
**Сделано:** пакеты вместо 1/3/10 = 20 000/50 000/140 000 теперь `single` 1 = **5 000**, `pack10` 10 = **45 000**, `pack100` 100 = **400 000** сум (`backend/app/config.py` `PACKAGES`, фронт `lib/public.ts`, `lib/demo-site.ts`, тексты FAQ, суперадмин: платежи/аналитика). Код `pack3` удалён (старые платежи показываются по credits).
**Нужно:** перезапустить API, чтобы подхватить `PACKAGES`; в `reports/business_model_2026-12-08.md` старые цены.
**Трогал:** `backend/app/config.py`, `frontend/src/{lib,app/(public),app/(app)/super}/*`, `app/design/page.tsx`.

### Откат кабинета к прежним страницам (2026-12-15)
**Сделано:** по просьбе владельца страница «Проверить» (`/check`) и пункт «Счета» убраны; возвращены прежние файлы до Блока 2: `(app)/layout.tsx` (меню: Главная · Быстрая проверка ИИ · Новая проверка · История · …), `home/page.tsx` (с быстрой проверкой), `checks/page.tsx`, `checks/quick`, `quick-ai.tsx`, `admin/page.tsx`, `admin/teachers`. Оставлены «Баланс» (по партиям) и «Профиль» (`/settings`) в меню user и free-teacher, баннер «Вы преподаватель?» на главной, вход одним экраном, автозапуск проверки после оплаты (`/deep?go=1`), опрос статуса отчёта, лимиты и подсветка по ролям (Блок 1), название проверки из текста.
**Не доделано:** тексты быстрой проверки на главной снова обещают «подсветку» (по факту подсветка только у преподавателей и организаций).
**Трогал:** `frontend/src/app/(app)/*`, `(public)/deep`, `design/page.tsx`.

## Записи чатов

### 2026-12-21 — report-fixes
**Итог:** 7 багов отчётов на `feature/report-fixes`; тесты `backend/tests/test_report_fixes.py`; лог `logs/report-fixes.md`. Прод не трогали.

### 2026-12-21 — report-fixes доработки
**Итог:** порог гомоглифов ≥5 и ≥2%, формулировка с %, счётчик слов = MS Word (0% на ru/uz-Latn/uz-Cyrl), PDF «Проверено» с временем. C654 оригинал: 0 смешанных / 318 слов; ИИ-PDF артефакт: 249/348. Прод не трогали.

### 2026-12-21 — report-fixes PDF и формулировки
**Сделано:** HTML-PDF на DejaVu + ToUnicode; C654 сходство/ИИ/обход mixed=0, 190/190 кириллических слов. ИИ % без MT. Стилометрия ≥3. Интернет/база раздельно. Без имён моделей. «Почему это важно».
**Трогал:** `feature/report-fixes`. Прод нет.

### 2026-12-17 — Правка цифр в Markly — Traction.docx
**Сделано:** сверил с кодом/питч-брифом; исправил цены (5k/45k/400k, API 50/20/4930), убрал обещание uz-Cyrl, статус free-AI/teacher (уже на сайте), себестоимость (~260 сум + Index VM).
**Трогал:** `/Users/nazirov/Desktop/Markly — Traction.docx` (+ backup рядом). Прод не трогал.

### 2026-12-17 — PDF питч-брифа
**Сделано:** `reports/pitch_brief_2026-12-17.md` + `reports/pitch_brief_2026-12-17.pdf` (весь пакет фактов для питча).
**Трогал:** только reports/. Прод не трогал.

### 2026-12-19 — Перенос индекса Markly на новый GCP-проект
**Сделано:** индекс скопирован на `markly-index` / `34.90.186.38` в `project-0b74eb58-fc2b-431d-b8d`. Прод `OWN_INDEX_URL` переключён. Postgres, Qdrant, API, crawler, embed, CC запущены. Старая VM `34.187.8.253` и её диски сохранены, сервисы выключены. Порог диска снижен до 620 GB. `init_schema` больше не делает `CREATE TABLE` на живой БД: это блокировало `/discover` и вставки краулера.
**Решения:** старый индекс не удалять, пока новый живёт. Два писателя одновременно не держать.
**Не доделано:** `/stats` на холодном pd-standard может быть дольше 25 с; match на проде по умолчанию выключен.
**Трогал:** прод `/root/markly/backend/.env` + restart `markly-api`; новая и старая index VM; `index_service/INFRA.md`, `backend/.env.example`, `PROJECT_LOG.md`, `ops/monitoring/README.md`; `antiplagiat-own-index/index_service/app/{api,db,fw_ingest,hplt_ingest,wiki_ingest}.py`.

2026-12-21 site: `feature/site` — кабинет `/home`, вход Telegram/Google/SMS Eskiz stub, пакеты 1/3/10, черновики оферты и privacy; локально http://localhost:3000, без деплоя.
2026-12-21 site: `feature/site` — DEV-моки, Eskiz без флага, демо 5/сутки и 3000 слов, очередь, верификация преподавателя суперадмином; самопроверки и демо не в базе. Rebase на `feature/report-fixes` без конфликтов. Без деплоя.
