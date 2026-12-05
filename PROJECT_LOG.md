# Markly — журнал проекта

Читать в начале каждого чата. В конце задачи дописать 2–3 строки (дата · что сделано · где живёт).

---

## Где что работает

| Среда | Хост | Роль |
|---|---|---|
| **Прод** | `root@76.13.248.62` → `/root/markly` | API / worker / web / qdrant (systemd). Деплой только `ops/deploy.sh` с `main` после явного OK. |
| **Index VM** | `markly@34.187.8.253` (`~/.ssh/markly_gcp`) | Own-index: Postgres + Qdrant + crawl/FW/wiki/CC. API TLS `:8443` (`/health`, `/match`, `/discover`). Код на VM + ветка `feature/own-index`. |
| **Mac** | `/Users/nazirov/Desktop/antiplagiat` | Dev: `main`. Worktree own-index: `/Users/nazirov/Desktop/antiplagiat-own-index`. |

SSH на прод ≤ 1/мин. Serper-ключи в чат не писать. Локальный пустой `index_service/` на main не трогать как дерево кода.

---

## Git (сверка 2026-12-05)

| Ветка / worktree | SHA | vs `main` |
|---|---|---|
| `main` / origin | `0c96345` | tip |
| **Прод** `.deployed_commit` | `0c96345` | **= main** |
| `fix/web-search-v2` | `eefe18d` | полностью влита в main (ancestor) |
| `feature/own-index` @ `antiplagiat-own-index` | `179a271` | ~16 коммитов только там (crawler, FW/CC/wiki, embed, alerts); main ушёл дальше по web/deploy (~16 коммитов) |

**ИИ-детектор:** body-only / parallel AI∥search / v6 int8 на проде — **уже в main и на проде**. Не в main: локальный uncommitted diff `backend/app/services/ai_model.py` (ONNX batch/threads + config).

---

## Решения

- Веб-поиск: дефолт `serper` + fallback Brave; режим `both` есть в коде. Кредиты — `scripts/check_search_credits.py` (Telegram/`ALERT_EMAIL` пока не заведены → алерты в лог).
- Own-index: прод шлёт только URL на `/discover` (`OWN_INDEX_*`). Match по тексту работы — отдельно, через hashes/embeddings.
- Деплой индекса и UI `/super/index` — только после OK пользователя.

---

## В работе

- Ветка `feature/super-index-stats` (`23b0b21`): прокси `GET /api/v1/admin/own-index/stats` + `/super/index`. На `feature/own-index` добавлен `GET /stats` (ещё не на VM). **Деплой Markly + index — только после OK.**
- После пополнения Serper/Brave — no-fn eval 40 работ.
- Очередь embed на index VM простаивает (`markly-embed` inactive, backlog ~88k).

---

## Снимок данных (2026-12-05, read-only)

| | Метрика | Значение |
|---|---|---|
| Прод | Users / orgs / checks / corpus | 5 / 2 / 94 / 13 192 |
| Прод | БД / диск `/` / `/root/markly` | 1110 MB / 39G из 96G (40%) / 3.3G |
| Index | Страницы по `source` | FW uzn_Latn ~112k · crawl ~89k · wiki:uz ~72k · CC ~6k · **всего ~278k** |
| Index | Векторы Qdrant `page_chunks` | ~645k points (embedded pages ~188k, backlog ~88k) |
| Index | Очередь crawl | ~1.83M URL (daryo/uza/kun…) |
| Index | Диск | 26G / 232G (~11%); stop-порог 180G |
| Index | Прогноз | FW `uzn_Latn` ~11 док/с, затем `uzn_Cyrl`; wiki uz почти у конца дампа; CC остановлен; crawl огромен; embed не крутится |
| Mac | Обучение | `backend/ml` ~19G (runs 17G + data 0.5G) + чекпоинты `ml_model*` ~3.2G ≈ **~22G** |
| Mac | Копии | Второй полной копии нет (worktree own-index: ml ~220K; бэкапа на внешний диск не найдено) |

---

## Записи чатов

### Сверка проекта (2026-12-05)

**Сделано**
- Сверка git: прод = `0c96345` = origin/main; `fix/web-search-v2` влита; `feature/own-index` расходится с main.
- Снимок данных prod / index VM / Mac (read-only SSH).
- Созданы `PROJECT_LOG.md`, `.cursor/rules/project-log.mdc`, ссылка в README → на `main`.
- Ветка `feature/super-index-stats`: `/super/index` + прокси `GET /api/v1/admin/own-index/stats`.
- В `feature/own-index`: `GET /stats` на index API (`36fa181`).

**Решения**
- Серверы не менять в этой задаче; деплой UI индекса и `/stats` — только после OK.
- ИИ-детектор из чатов уже на проде; вне main только локальный uncommitted `ai_model.py`.

**Не доделано**
- Деплой `/stats` на index VM и Markly `/super/index`.
- Push `main` (локально ahead of origin).
- Embed на index VM всё ещё inactive; Serper/Brave eval после пополнения.

**Трогал**
- Файлы: `PROJECT_LOG.md`, `.cursor/rules/project-log.mdc`, `README.md`; ветка Markly — `own_index.py`, `admin.py`, `frontend/.../super/index/page.tsx`, nav в `layout.tsx`; own-index — `index_service/app/api.py`.
- Ветки: `main`, `feature/super-index-stats`, `feature/own-index` (worktree).
- Серверы: только read-only SSH (прод + index); код/сервисы на VM не менял.
