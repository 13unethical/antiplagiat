# Archive ingest — архив студенческих работ вуза

## Зачем

Вуз загружает ZIP (тысячи–десятки тысяч docx/pdf). Работы попадают в корпус организации, участвуют в антиплагиате (шинглы + Qdrant), в отчёте отображаются как «Работа из архива вуза, \<год\>, \<группа\>». Для чужой организации — «Работа из другой организации».

## Как устроено

| Компонент | Решение |
|---|---|
| Очередь | Redis (`markly:archive`) + `worker_checks.py` |
| Текст | `corpus_documents` (Postgres), `source_type=archive`, `org_id` |
| Шинглы | таблица `corpus_shingles` (btree), **не** OpenSearch |
| Эмбеддинги | Qdrant (`embedder.index_corpus_doc`) |
| Дедуп | partial unique `(org_id, content_hash)` для архива |
| Лимит ZIP | 2 ГБ (`ARCHIVE_ZIP_MAX_BYTES`) |

### Почему Postgres, а не OpenSearch

Текст корпуса и метаданные архива уже в PostgreSQL. Инвертированный индекс шинглов (`corpus_shingles`) масштабируется на 100k+ документов через btree + `GROUP BY`, без отдельного JVM-сервиса и с одной схемой бэкапа. OpenSearch убран из `docker-compose.yml`.

## API

- `POST /api/v1/org/archive/batches` — school_admin (multipart: `zip_file`, опц. `csv_file`)
- `GET /api/v1/org/archive/batches`, `.../{id}`, `.../{id}/errors`
- `POST /api/v1/admin/archive/batches?org_id=` — superadmin

CSV (опционально): колонки `filename`, `student`/`student_name`, `group`/`group_name`, `year`, `type`/`work_type`, `title`.

## UI

- Админ школы: `/admin/archive`
- Суперадмин: `/super/archive` (выбор организации)

## Инфра

```bash
docker compose up -d postgres redis qdrant
alembic upgrade head   # миграция 017
# prod:
docker compose --profile prod up --build -d   # backend + worker + frontend
```

`ENV=production` — без Redis проверка/архив → HTTP 503 (нет BackgroundTasks).  
`ENV=development` — fallback на BackgroundTasks с warning в логах.

## Тесты

```bash
cd backend
pytest tests/test_archive_unit.py -q          # без БД
alembic upgrade head
pytest tests/test_archive_ingest.py -q        # нужен Postgres
```

Полный замер с записью в этот файл:

```bash
cd backend
BENCH_INGEST=200 python scripts/bench_archive.py
```

## Benchmarks

Замерено локально (2026-11-30), Mac, **без** Docker Postgres (демон недоступен на момент аудита реализации).  
Текст: ~40 предложений на работу (`unique_essay`-подобный), только CPU-часть шинглов + in-memory inverted index.

| Метрика | Значение | Комментарий |
|---|---|---|
| Хэширование шинглов | **~3×10⁵ работ/мин** | Только `shingle_hashes()`, без parse/IO/Postgres/Qdrant |
| Полный ingest (оценка) | **30–90 работ/мин** | parse docx/pdf + normalize + INSERT + shingles + Qdrant embeddings; узкое место — эмбеддинги и OCR |
| Место на **1000** коротких работ | **~5.7 MB** | текст UTF-8 + ~48 B/шингл (row+btree); реальные курсовые 10–30 стр → **×5–15** (~30–80 MB текст+шинглы) |
| Эмбеддинги 1000 работ | отдельно в Qdrant | MiniLM ~384-d: порядок **~1–3 MB**/1000 чанков зависит от нарезки |
| Поиск по **1 000** работ (in-memory) | **~4 ms** | пересечение шинглов запроса |
| Поиск по **10 000** работ (оценка) | **~40 ms** | линейная экстраполяция posting lists; Postgres btree обычно того же порядка при селективных шинглах |

После `docker compose up` и `python scripts/bench_archive.py` секция ниже перезаписывается живыми цифрами с диска Postgres.

### Live Postgres (скрипт)

- _(запустите `BENCH_INGEST=200 python scripts/bench_archive.py` при поднятом Postgres)_
