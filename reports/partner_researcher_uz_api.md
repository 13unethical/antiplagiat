# Researcher.uz ↔ Markly API — integration brief

**Дата:** 2026-12-17 (обновлено: бесплатный партнёрский ключ)  
**Модель:** Markly выдаёт API-ключ → researcher.uz сами встраивают проверку на своей странице (кнопка по желанию автора/редактора). Ключ только на их сервере, не в браузере.  
**Оплата:** для researcher.uz **все проверки бесплатны** (`free_checks_left = -1`, billing `api_partner_free`). Баланс в сумах не нужен.  
**Базовый URL:** `https://api.markly.study`  
**Сайт:** `https://markly.study`

Работы с `origin=api` **не** попадают в базу сравнения Markly.

---

## 1. Как выдаём ключ (Markly)

Self-serve для партнёра после того, как мы один раз настроили аккаунт:

1. Аккаунт developer на markly.study (email от researcher.uz) + при необходимости ИНН в заявке.
2. Они выпускают ключ в кабинете **или** мы создаём ключ и передаём один раз по защищённому каналу.
3. Суперадмин включает безлимит:

```http
POST /api/v1/admin/developers/{user_id}/api-partner-free
Authorization: Bearer <superadmin>
Content-Type: application/json

{ "free_checks_left": -1, "note": "researcher.uz partner" }
```

Ответ: `unlimited_free: true`. После этого `essay` / `full` / любые `services` **не списывают** деньги.

| # | Шаг | Кто | Статус |
|---|---|---|---|
| 1 | Email / аккаунт developer | researcher.uz или Markly | ⏳ |
| 2 | Выпуск ключа `mk_test_…` | Markly передаёт **или** они в кабинете | ⏳ |
| 3 | `api-partner-free` → `-1` | Markly суперадмин | ⏳ |
| 4 | Они читают этот brief и пишут интеграцию | researcher.uz | ⏳ |
| 5 | Смоук `scripts/smoke_researcher_uz_api.sh` | оба | ⏳ |

Снять безлимит: тот же endpoint с `"free_checks_left": 0` (дальше только платный баланс).

---

## 2. Auth

```http
X-API-Key: mk_test_<секрет>
```

JWT не нужен.

---

## 3. Создать проверку

`POST /api/v1/checks` — `multipart/form-data`.

| Поле | Обязательно | Описание |
|---|---|---|
| `file` | один из двух | `.docx` / `.pdf` / `.txt`, ≤ 50 MB |
| `text_content` | один из двух | ≥ 50 и ≤ 500 000 символов |
| `bundle` | да* | `essay` \| `antiplagiat` \| `full` |
| `services` | да* | `ai`, `bypass`, `plagiarism`, `pdf` |
| `webhook_url` | рекомендуется | HTTPS на бэкенд researcher.uz |
| `work_title` | нет | название рукописи |
| `language` | нет | `auto` \| `ru` \| `uz` \| `en` |

\* Нужен `bundle` и/или `services`.

### Справочник цен (для обычных API-клиентов; у researcher.uz = 0)

| Код | Цена, сум | Лимит слов |
|---|---:|---|
| `ai` | 50 | 5 000 |
| `bypass` | 20 | 5 000 |
| `plagiarism` | 4 930 | 25 000 |
| `pdf` | +5 | — |

| Bundle | Состав | Обычно |
|---|---|---:|
| `essay` | ai + bypass | 70 |
| `antiplagiat` | plagiarism + bypass | 4 950 |
| `full` | ai + bypass + plagiarism | 5 000 |

**UI журнала:** по умолчанию `bundle=essay`; «глубокая» → `bundle=full`. На партнёрском ключе оба бесплатны; PDF тоже без отдельной услуги.

### Пример

```bash
curl -sS -X POST "https://api.markly.study/api/v1/checks" \
  -H "X-API-Key: $MARKLY_API_KEY" \
  -F "text_content=$(cat manuscript.txt)" \
  -F "work_title=Sample article" \
  -F "bundle=essay" \
  -F "webhook_url=https://staging.researcher.uz/hooks/markly" \
  -F "language=auto"
```

Файл:

```bash
curl -sS -X POST "https://api.markly.study/api/v1/checks" \
  -H "X-API-Key: $MARKLY_API_KEY" \
  -F "file=@manuscript.docx" \
  -F "work_title=Sample article" \
  -F "bundle=full" \
  -F "webhook_url=https://staging.researcher.uz/hooks/markly"
```

### Ответ `201`

```json
{ "id": "uuid", "status": "processing", "filename": "…" }
```

Сохранить `id` у рукописи.

---

## 4. Webhook

`POST` на `webhook_url` при `done` / `failed`:

```http
Content-Type: application/json
X-Antiplagiat-Event: check.completed
```

```json
{
  "id": "uuid",
  "status": "done",
  "work_title": "…",
  "similarity_percent": 12.5,
  "similarity_sources_count": 3,
  "ai_percent": 41.0,
  "mt_flag": false,
  "word_count": 3200,
  "language": "uz-Latn",
  "error_message": null,
  "completed_at": "2026-12-17T12:00:00+00:00"
}
```

До 3 ретраев. Ответ партнёра — `2xx`. HMAC для developer-ключа обычно нет — HTTPS + сверка `id`.

---

## 5. Poll

```bash
curl -sS "https://api.markly.study/api/v1/checks/$CHECK_ID" \
  -H "X-API-Key: $MARKLY_API_KEY"
```

Публичная верификация: `https://markly.study/verify/{check_id}`

---

## 6. Ошибки

| HTTP | detail | Смысл |
|---|---|---|
| 401 | Invalid API key | неверный ключ |
| 402 | `insufficient_balance:…` | у **платных** клиентов; при безлимите не бывает |
| 413 | `too_many_words:n:limit` | лимит слов |
| 422 | `services_required` / `unknown_bundle:…` | параметры |
| 503 | Queue unavailable | ретрай |

---

## 7. Языки

| Язык | Статус |
|---|---|
| uz-Latn | да |
| ru | да |
| en | отдельный детектор |
| **uz-Cyrl** | **не обещаем** |

---

## 8. Смоук

```bash
export MARKLY_API_KEY='mk_test_…'
export MARKLY_API_BASE='https://api.markly.study'
export MARKLY_WEBHOOK_URL='https://staging…/hooks/markly'  # опционально
./scripts/smoke_researcher_uz_api.sh
```

Прогоняет `essay` и `full`.

---

## 9. Что делает researcher.uz сами

1. Кнопка «Проверить» на странице рукописи (не обязательна для публикации).
2. Сервер: multipart → Markly, хранение `check_id`.
3. Приём webhook → статус у заявки.
4. UI: % ИИ, % совпадений; опционально ссылка `/verify/{id}`.

Markly код у них не меняет — только ключ + этот brief.

---

## 10. Вне этапа

- Импорт статей researcher.uz в корпус Markly.
- iframe кабинета Markly / white-label.
