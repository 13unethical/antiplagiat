# Serper∥Brave + own-index: результаты п.1–2

Дата: 2026-12-05. **Прод Markly не деплоился.**

---

## 1. Веб-поиск: parallel merge vs fallback

### Код (локально)

- `WEB_SEARCH_V2_ENGINE=serper|brave|both`
- **`both`**: на каждый запрос Serper и Brave **параллельно**, выдача **объединяется с дедупом URL** (Serper первым).
- **`serper` / `brave`**: как раньше — основной + fallback при ошибке/пустой выдаче.
- Учёт: `check_costs.serper_queries` + `brave_queries`, `$` по тарифам; в `/super/costs` теперь и **$ по каждому** движку.

Дефолт в коде остаётся **`serper`** (см. решение ниже).

### Эталон 40 работ, recall **без сносок**

**Свежий прогон невозможен: оба API без баланса.**

| API | Ответ |
|---|---|
| Serper | `400 Not enough credits` |
| Brave | `402 Prepaid credit balance is insufficient` |

#### Что есть из прошлых прогонов

| Источник | no_fn recall | n | комментарий |
|---|---:|---:|---|
| **synth40, только Serper** (сегодняшний eval) | **0.091** (8/88) | 20 | hit: anhor 4/10, sqb 4/10; spot/stat/uza/cbu/cyberleninka/ziyonet = 0 |
| старый bench 12 работ, Serper | 0.111 | 6 | тот же порядок |
| старый bench 12 работ, Brave | **0.111** | 6 | **= Serper** на том наборе |
| **both** | — | — | нет данных (кредиты = 0) |

На старом 12-work наборе Serper и Brave дали **одинаковый** no_fn recall. Доказательства, что merge лучше Serper, нет.

### Решение по правилу «если оба не лучше Serper → оставить Serper + fallback»

**Оставляем `WEB_SEARCH_V2_ENGINE=serper` (fallback на Brave).**  
Режим `both` в коде готов — включить после пополнения Serper/Brave и повторного прогона:

```bash
# 20 работ без сносок × 3 режима
.venv/bin/python ml/eval_web_benchmark_v1.py --mode v2_serper --footnotes without --limit 20 \
  --out ml/data/web_benchmark_v1/eval_v2_serper_nofn20.json
.venv/bin/python ml/eval_web_benchmark_v1.py --mode v2_brave --footnotes without --limit 20 \
  --out ml/data/web_benchmark_v1/eval_v2_brave_nofn20.json
.venv/bin/python ml/eval_web_benchmark_v1.py --mode v2_both --footnotes without --limit 20 \
  --out ml/data/web_benchmark_v1/eval_v2_both_nofn20.json
```

---

## 2. Автопополнение индекса

- Клиент: `app/services/own_index.py` → `POST {OWN_INDEX_URL}/discover` с `{"urls":[…]}`.
- После проверки (`processor.py`): URL из **совпадений** + **сноски/литература** (`extract_reference_urls`). Только URL, без текста.
- Если индекс недоступен / нет токена / ошибка HTTP — **проверка не падает**.
- На index VM эндпоинт уже был: **`POST /discover`** (очередь краула + sitemap для новых доменов).
- Смоук с прода: `accepted:1` на anhor.uz.

При деплое в `backend/.env` на проде добавить (токен с index VM `/etc/markly-index/api_token`, в чат не копировать):

```
OWN_INDEX_URL=https://34.187.8.253:8443
OWN_INDEX_TOKEN=…
```

---

## 3. Деплой

Жду **ок** → `./ops/deploy.sh`  
(+ руками две строки `OWN_INDEX_*` в прод `.env`, если ещё нет).

Пополнить Serper/Brave → добить таблицу no_fn Serper / Brave / both.
