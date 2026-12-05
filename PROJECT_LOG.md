# Markly — журнал проекта

**Обязательно:** любой новый чат сначала читает этот файл целиком; в конце задачи дописывает секцию в «Записи чатов» (что сделано / решения / не доделано / что трогал). Правило Cursor: `.cursor/rules/project-log.mdc`.

Подробное ТЗ: `SPEC.md`. Статус разработки по этапам: `PROJECT_STATUS.md`. Деплой прода: только `ops/deploy.sh` с `main` после явного OK.

---

## 1. Текущее состояние (на 2026-12-05)

| Что | Статус |
|---|---|
| Продукт | B2B SaaS антиплагиат + ИИ-детектор (uz/ru), веб-кабинет + API |
| Прод | Живой на Hostinger; коммит **`0c96345`** (= `origin/main`) |
| Локальный `main` | Ahead of origin на 2 коммита (`PROJECT_LOG` + rule) — **не запушен** |
| Веб-поиск | Serper primary + fallback Brave; режим `both` в коде |
| ИИ-детектор | v6 XLM-R int8 на проде; AI∥search, body-only — задеплоены |
| Own-index | Краул/FW/wiki на GCP VM; прод шлёт URL на `/discover` |
| Админка индекса | Код готов в ветках, **на прод/VM не выкатан** |

**Снимок данных (read-only):**

| Среда | Ключевые цифры |
|---|---|
| Прод | 5 users · 2 orgs · 94 checks · corpus 13 192 · БД 1110 MB · диск 39/96G |
| Index VM | ~278k страниц (FW~112k · crawl~89k · wiki~72k · CC~6k) · Qdrant ~645k · очередь crawl ~1.83M · диск 26/232G · **embed inactive**, backlog ~88k |
| Mac | Обучение ~22G (`ml` 19G + модели 3.2G); второй полной копии нет |

---

## 2. Архитектура

```
Учитель / API
    │
    ▼
Markly prod (FastAPI + worker + Next.js + Postgres + Redis + Qdrant)
    │  проверка: parse → flagged → normalize → plagiarism (шинглы/семантика)
    │            → web (Serper/Brave) ∥ AI ONNX → отчёт
    │
    ├── OWN_INDEX_URL → Index VM :8443  POST /discover  (только URL)
    │                              POST /match     (hashes + embeddings)
    │                              GET  /stats     (код есть, на VM ещё нет)
    │
    └── Brave / Serper (живой веб)
```

| Слой | Стек |
|---|---|
| Backend | FastAPI, SQLAlchemy async, Alembic, JWT |
| Frontend | Next.js 14 App Router, TypeScript, Tailwind |
| Поиск точный | Postgres shingles (и own-index shingles) |
| Поиск семантический | Qdrant + embeddings (прод + index VM) |
| Веб | Serper / Brave + trafilatura |
| ИИ | ONNX XLM-R int8 (`AI_MODEL_DIR`) |
| Own-index | отдельный сервис: crawl, FineWeb, wiki, CC, MiniLM→Qdrant |

**Роли:** `superadmin` → `/api/v1/admin/*` · `school_admin` → `/api/v1/org/*` · `teacher` → checks.

**Жёсткие правила**
- SSH на прод ≤ 1/мин; Serper-ключи в чат не писать.
- Локальный пустой `index_service/` на `main` не править как дерево кода — код индекса в worktree `feature/own-index` и на VM.
- Прод и index VM не менять без OK пользователя.

---

## 3. Серверы и git

| Среда | Доступ | Путь / сервисы |
|---|---|---|
| **Прод** | `root@76.13.248.62` | `/root/markly` · systemd: `markly-api`, `markly-worker`, `markly-web`, `markly-qdrant` |
| **Index VM** | `markly@34.187.8.253` (`~/.ssh/markly_gcp`) | `/home/markly/index_service` · API `:8443` · Postgres + Qdrant · systemd crawl/fw/wiki/cc/embed |
| **Mac** | локально | `/Users/nazirov/Desktop/antiplagiat` · worktree: `.../antiplagiat-own-index` |

| Ветка | SHA (локально) | Назначение |
|---|---|---|
| `origin/main` / **прод** | `0c96345` | Боевой код |
| `main` (local) | `b3edf1d`+ | Журнал; ahead of origin |
| `fix/web-search-v2` | `eefe18d` | Влита в main |
| `feature/own-index` | `36fa181` | Весь index_service + `GET /stats` |
| `feature/super-index-stats` | `23b0b21` | `/super/index` + прокси stats |

**Вне main (локальный WIP):** uncommitted `backend/app/services/ai_model.py` (ONNX batch/threads) и прочий dirty working tree — не считать задеплоенным.

---

## 4. Открытые задачи (по приоритету)

### P0 — блокеры / прод-операции
1. **Деплой админки индекса** (после OK): index VM ← `GET /stats`; затем merge/deploy Markly `feature/super-index-stats`.
2. **Embed на index VM**: `markly-embed` inactive, backlog ~88k — решить, включать ли.
3. **Алерты кредитов**: задать `TELEGRAM_*` или `ALERT_EMAIL` (сейчас только лог).

### P1 — качество поиска / модели
4. После пополнения Serper/Brave — **no-fn eval** web_benchmark 40 работ (`serper` / `brave` / `both`).
5. Довести / закоммитить локальные ускорения AI ONNX (`ai_model.py`), если нужны на проде.
6. Наполнение корпуса / рост own-index (FW `uzn_Cyrl`, crawl queue 1.8M, CC).

### P2 — продуктовый долг (из SPEC / статусов)
7. Фоновая очередь уже есть на проде (worker); дожать S3/MinIO, Nginx+TLS, rate limit, Tesseract uz.
8. UI: rotate API-key, dispute, side-by-side сравнение, PDF с подсветкой.
9. Тесты (auth/checks), Sentry/Prometheus, настоящий LID языка.

### P3 — гигиена git
10. Push локального `main` (журнал) на origin — по желанию.
11. Не смешивать огромный uncommitted WIP с релизными ветками.

---

## 5. Принятые решения (актуальные)

- Деплой прода **только** `ops/deploy.sh` с `main` после OK.
- Веб: дефолт **serper** + fallback Brave; `both` опционально.
- Own-index: на `/discover` уходят **только URL**, не текст работы; match — hashes/embeddings.
- Диск index VM: стоп ingest/crawl при **>180 GB**.
- UI `/super/index` и `/stats` на VM — **не деплоить без OK**.

---

## 6. Записи чатов

### Сверка проекта (2026-12-05)

**Сделано:** сверка git/прод/index/Mac (read-only); заведён журнал + cursor-rule; ветки `feature/super-index-stats` и `/stats` в own-index.  
**Решения:** серверы не менять; деплой UI индекса ждать OK; ИИ на проде актуален.  
**Не доделано:** деплой stats/UI; push main; embed inactive; web eval.  
**Трогал:** `PROJECT_LOG.md`, `.cursor/rules/`, `README.md`, `own_index.py`, `admin.py`, `super/index/*`, `layout.tsx`, `index_service/app/api.py`; ветки main / super-index-stats / own-index; серверы только SSH read-only.

### Журнал как единый документ (2026-12-05)

**Сделано:** переписан `PROJECT_LOG.md` (состояние · архитектура · серверы · задачи по приоритету); усилено правило `.cursor/rules/project-log.mdc`.  
**Трогал:** только эти два файла (+ коммит на `main`).
