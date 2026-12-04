# Web search v2 → Serper primary, go-live 2026-12-04

Ветка `fix/web-search-v2` смержена в `main` (fast-forward). `index_service/` не трогали.

## 1. Длинные работы (v2+Serper, локально, только веб-слой)

После ускорения пересказа (капы + обрезка страниц):

| Работа | Слов | Время | RSS peak | Serper q | Стоимость |
|---|---:|---:|---:|---:|---:|
| 99EE (ВКР) | 20 523 | **51–135 с** | ~110–150 МБ | 0–20 | ≤ $0.02 |
| bench + сноски | 19 000 | **54–87 с** | ~140 МБ | 1–16 | ≤ $0.02 |
| bench без сносок | 19 000 | **92 с** (было 475 с) | ~120 МБ | 1–10 | ≤ $0.01 |

Все **< 6 мин**. Память веб-слоя скромная; полный воркер с AI по-прежнему ~1.3–1.6 ГБ.

## 2. Прод включён

- Бэкап: `/root/markly/backend/.env.bak-20261204-151518`
- `WEB_SEARCH_V2_ENABLED=true`
- `WEB_SEARCH_V2_ENGINE=serper`
- Fallback: Brave при ошибке **или пустой выдаче** Serper
- Миграция `025` (`serper_queries` в `check_costs`)
- Frontend `/super/costs` пересобран: Serper и Brave отдельно

## 3. Смок на проде

Скрипт запущен (99EE + work_00 + work_01). В момент завершения отчёта **SSH к VPS снова таймаутит** (как ночью) — итоговую таблицу смока нужно дочитать с сервера:

```bash
ssh root@76.13.248.62 'cat /tmp/smoke_v2_serper_result.json; tail -40 /tmp/smoke_v2_serper.log'
```

## 4. Расходы

- Колонка `check_costs.serper_queries`
- API `/api/v1/admin/costs` отдаёт `serper_queries` + `prices.serper_query_usd` ($0.001)
- UI «Расходы»: блок Serper / Brave раздельно

## Решение

**Serper основной, Brave запасной, v2 включён на проде.** Откат: `WEB_SEARCH_V2_ENABLED=false` в `.env` + `systemctl restart markly-worker markly-api`.
