# Markly — журнал проекта

**Обязательно:** любой новый чат сначала читает этот файл целиком; в конце задачи дописывает секцию в «Записи чатов». Правило: `.cursor/rules/project-log.mdc`.

ТЗ: `SPEC.md` · статус этапов: `PROJECT_STATUS.md` · деплой прода: `ops/deploy.sh` с `main` после OK.

---

## 1. Текущее состояние (2026-12-05 вечер)

| Что | Статус |
|---|---|
| Прод | **`7a28d1a`** (= origin/main): backend `ops/deploy.sh` + frontend build; `/super/index` + прокси stats |
| Index VM | `GET /stats` выкатан; `markly-embed` **active**, `Restart=always` + email watchdog |
| Веб-поиск | Serper primary + Brave fallback |
| ИИ | v6 int8 на проде; ускорение ONNX в ветке `feature/ai-onnx-batch` (**не деплоить** без OK) |
| Бэкап обучения | Скрипты в `ops/backup/`; Mac → B2 ещё не гоняли |

**Цифры index (после деплоя stats):** ~318k страниц · Qdrant ~694k · embed active · FW/wiki ещё крутятся.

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
| Index | `markly@34.187.8.253` (`~/.ssh/markly_gcp`) |
| Mac | `~/Desktop/antiplagiat` · worktree `antiplagiat-own-index` |

| Ветка | SHA | Заметка |
|---|---|---|
| `main` / прод | `7a28d1a` | журнал + `/super/index` |
| `feature/own-index` | `57f3472` | index_service + `/stats` + embed watchdog |
| `feature/ai-onnx-batch` | `9876667` | ONNX threads + batch API; дефолт `AI_BATCH_SIZE=1` |
| `feature/super-index-stats` | merged | влита в main |

---

## 4. Открытые задачи

### P0
1. ~~Деплой `/stats` + `/super/index`~~ ✅
2. ~~Embed watchdog / Restart=always~~ ✅ (ложная тревога: юнит `markly-embed`, не `markly-embedder`)
3. **Бэкап Mac → B2** — пользователь по шагам ниже
4. **Алерты кредитов** Serper/Brave — `TELEGRAM_*` / `ALERT_EMAIL` на проде

### P1
5. **OK на деплой `feature/ai-onnx-batch`?** (паритет при batch=1; на Mac threads не ускоряют vs ORT default)
6. No-fn eval web 40 работ после пополнения кредитов
7. Рост индекса (FW `uzn_Cyrl`, crawl 1.8M, CC)

### P2–P3
8. S3/MinIO, Nginx+TLS, rate limit, Tesseract uz
9. UI: rotate key, dispute, side-by-side, PDF highlight
10. Тесты, Sentry/Prometheus

---

## 5. Решения

- Деплой прода только `ops/deploy.sh` (+ отдельный frontend rsync/build пока не в скрипте).
- Own-index: только URL на `/discover`.
- Диск index: стоп >180 GB.
- Int8 ONNX: `AI_BATCH_SIZE>1` меняет логиты — для паритета держать `1`.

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

### Сверка проекта (2026-12-05)
Сверка git/цифр; заведён журнал; ветки stats без деплоя.

### Журнал как единый документ (2026-12-05)
Переписан `PROJECT_LOG.md`; усилен cursor-rule.

### Деплой stats + embed + AI branch + B2 (2026-12-05)

**Сделано**
- Push `main`; index `GET /stats`; merge/deploy `7a28d1a` + frontend `/super/index` (API stats OK: pages/qdrant/embed).
- Embed: был **active** (ошибка имени юнита); `Restart=always` + `markly-embed-watch.timer` + OnFailure email.
- `feature/ai-onnx-batch` `9876667`: паритет batch=1 vs old (0 diff, 0 threshold disagree на 200); на Mac ORT default быстрее forced threads=2.
- В main добавлен `ops/backup/` (+ модели в mac-скрипт).

**Не доделано:** деплой AI-ветки; пользовательский прогон B2; web eval; кредитные алерты.

**Трогал:** прод (deploy + fe build); index VM (api.py, systemd embed/watch); git main / own-index / ai-onnx-batch; `PROJECT_LOG`, `ops/backup/*`.
