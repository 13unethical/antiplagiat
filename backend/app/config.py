from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/antiplagiat"

    @field_validator("DATABASE_URL")
    @classmethod
    def _force_asyncpg(cls, v: str) -> str:
        # Managed Postgres (Render/Railway/Neon) выдаёт postgres:// или postgresql://.
        # Приложение и Alembic работают через asyncpg — приводим схему.
        if v.startswith("postgres://"):
            v = "postgresql+asyncpg://" + v[len("postgres://"):]
        elif v.startswith("postgresql://"):
            v = "postgresql+asyncpg://" + v[len("postgresql://"):]
        return v
    SECRET_KEY: str = "dev-secret-key-CHANGE-IN-PRODUCTION"
    # production | development — в production очередь только через Redis (без BackgroundTasks)
    ENV: str = "development"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    FRONTEND_URL: str = "http://localhost:3000"
    UPLOAD_DIR: str = "./uploads"
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    # Воркеры проверок: процессов (docker scale) × параллельных проверок в процессе.
    # Модели (ONNX ~0.6 ГБ RSS + эмбеддер ~0.3 ГБ RSS) — синглтоны процесса и
    # разделяются потоками внутри него, поэтому параллелизм внутри процесса
    # почти бесплатен по памяти, а каждый новый процесс стоит ещё ~0.9 ГБ.
    # На 8 ГБ: 2 процесса × 2 = 4 слота. На ≥16 ГБ допустимо 3 процесса.
    WORKER_PROCESSES: int = 2
    CHECK_WORKER_CONCURRENCY: int = 2
    WORKER_HEARTBEAT_TTL_SEC: int = 45
    # Оценка ETA в суперадминке, если истории CheckCost ещё нет (сек/проверка)
    QUEUE_ETA_DEFAULT_SEC: float = 45.0
    # Дневной лимит Brave исчерпан → веб-часть в ночную очередь (не молча).
    # Окно в WEB_NIGHT_TZ: после полуночи дневной счётчик (тот же TZ) уже новый.
    WEB_DEFERRED_ENABLED: bool = True
    WEB_NIGHT_TZ: str = "Asia/Tashkent"
    WEB_NIGHT_START_HOUR: int = 1
    WEB_NIGHT_END_HOUR: int = 5
    # Максимальный размер ZIP-архива вуза (байты), по умолчанию 2 ГБ
    ARCHIVE_ZIP_MAX_BYTES: int = 2 * 1024 * 1024 * 1024
    # Qdrant: если QDRANT_URL пуст — используется локальный режим (на диске), без сервера/Docker
    QDRANT_URL: str = ""
    QDRANT_PATH: str = "./qdrant_local"
    # Мультиязычная модель, поддерживаемая fastembed (uz/ru), ~0.22 ГБ:
    EMBED_MODEL: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    # Каталог с обученной ONNX-моделью ИИ-детектора (model.onnx + токенайзер).
    # Пусто -> используется эвристика heuristic-v1.
    AI_MODEL_DIR: str = ""
    # ONNX Runtime под прод (2 ядра): intra-op потоки, inter-op, размер батча предложений
    AI_ONNX_INTRA_THREADS: int = 2
    AI_ONNX_INTER_THREADS: int = 1
    AI_BATCH_SIZE: int = 24

    # DocMaxxing EN DeBERTa (POST {URL}/score). Для language=en.
    DOCMAXXING_AI_ENABLED: bool = True
    # DocMaxxing GCP :8081 — POST /score, GET /healthz (model auto_20261117_*, thr 0.35)
    DOCMAXXING_AI_URL: str = ""
    DOCMAXXING_AI_KEY: str = ""
    # 0 = threshold из ответа сервера (prod 0.35); >0 = зафиксировать свой
    DOCMAXXING_AI_THRESHOLD: float = 0.0

    # Stage 9: Live web search via Brave Search API
    BRAVE_API_KEY: str = ""
    WEB_SEARCH_ENABLED: bool = True
    # Max Brave API calls per check (each call = 1 fragment query)
    WEB_SEARCH_MAX_QUERIES: int = 20
    # Max URLs to fetch and analyse per check
    WEB_SEARCH_MAX_URLS: int = 10
    # Minimum rapidfuzz token_set_ratio score to count as a match (0-100)
    WEB_SEARCH_MATCH_THRESHOLD: int = 70
    # Cache TTL in seconds (default 7 days)
    WEB_SEARCH_CACHE_TTL: int = 60 * 60 * 24 * 7
    # Глобальный QPS к Brave (token bucket в Redis)
    WEB_SEARCH_QPS: float = 2.0
    # Параллельных воркеров Brave/скачивания страниц (в пределах QPS-лимита выше)
    WEB_SEARCH_PARALLEL: int = 4
    # Дневные лимиты запросов Brave
    WEB_SEARCH_DAILY_LIMIT_ORG: int = 500
    WEB_SEARCH_DAILY_LIMIT_PLATFORM: int = 10000
    WEB_SEARCH_MAX_RETRIES: int = 3
    # В корпус из веба — только отпечаток + excerpt (символов)
    WEB_SEARCH_CORPUS_EXCERPT_CHARS: int = 2000
    # Стоимость внешних API (USD). Cache hit = 0.
    BRAVE_QUERY_COST_USD: float = 0.005
    SERPER_QUERY_COST_USD: float = 0.001  # ~5× дешевле Brave
    # Web search v2 (откат — WEB_SEARCH_V2_ENABLED=false):
    # запросы «ключевые слова + числа», Serper основной / Brave запасной,
    # PDF-источники, прямая проверка сносок, слой пересказа.
    WEB_SEARCH_V2_ENABLED: bool = False
    SERPER_API_KEY: str = ""
    # Движок v2: serper | brave | both.
    # both = Serper и Brave параллельно, выдача объединяется (дедуп URL).
    # serper/brave = основной + fallback на второй при ошибке/пустой выдаче.
    WEB_SEARCH_V2_ENGINE: str = "serper"
    # Собственный индекс (VM): POST {urls:[…]} на /discover. Пусто → не слать.
    OWN_INDEX_URL: str = ""
    OWN_INDEX_TOKEN: str = ""
    # Сопоставление работы с own-index /match (шинглы → источники в отчёт).
    # По умолчанию выкл.; URL/TOKEN нужны. Ошибки индекса не валят проверку.
    OWN_INDEX_MATCH_ENABLED: bool = False
    OWN_INDEX_MATCH_TOP_K: int = 15
    OWN_INDEX_MATCH_MIN_HITS: int = 2
    OWN_INDEX_MATCH_MIN_OVERLAP_PCT: float = 0.5
    OWN_INDEX_MATCH_TIMEOUT_SEC: float = 25.0
    # Семантика через Qdrant на index VM (те же embeddings MiniLM dim=384).
    OWN_INDEX_SEMANTIC_ENABLED: bool = False

    # Алерты по кредитам Serper/Brave (Telegram предпочтительнее email)
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    ALERT_EMAIL: str = ""
    # Serper: warn если balance < max(SERPER_CREDITS_WARN, 10% * SERPER_CREDITS_FULL)
    SERPER_CREDITS_FULL: float = 0.0
    SERPER_CREDITS_WARN: float = 50.0
    WEB_SEARCH_V2_MAX_QUERIES: int = 40
    WEB_SEARCH_V2_MAX_URLS: int = 20
    # Порог слоя пересказа (rapidfuzz token_set_ratio 0-100, общие числа/редкие слова)
    WEB_SEARCH_PARAPHRASE_THRESHOLD: int = 72
    DOCMAXXING_WINDOW_COST_USD: float = 0.0

    # Шаблонный канцелярит: короткое совпадение (≤ MAX_WORDS слов), у которого
    # ≥ половины 5-словных шинглов есть в ≥ MIN_DOCS документах корпуса, —
    # общая фраза, не плагиат. 0 = выключено.
    # Калибровка на корпусе ~13k: типичный канцелярит — df 8–15, уникальные
    # цитаты — df 0–3. 20 почти ничего не отсекало.
    BOILERPLATE_MIN_DOCS: int = 10
    BOILERPLATE_MAX_WORDS: int = 30


    # Stage 19: Email (SMTP)
    # Leave SMTP_HOST empty to disable real sending (prints to console instead)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@markly.study"
    # True = STARTTLS on port 587 (most providers); False = plain on port 25
    SMTP_TLS: bool = True

    # LTI 1.3 tool (Canvas / Moodle)
    # Path to RSA private key PEM. Empty → auto-generate ./lti_private.pem on first use.
    LTI_PRIVATE_KEY_PATH: str = "./lti_private.pem"
    # Public base URL of this API (used in JWKS, OIDC redirects, Canvas launch URLs)
    API_PUBLIC_URL: str = "http://localhost:8000"

    # Таймзона организации для PDF/отчётов (UI обычно совпадает с браузером пользователя)
    DEFAULT_ORG_TIMEZONE: str = "Asia/Tashkent"

    # Локальная разработка: код SMS на экране, тестовая касса, мок-капча и мок-вход.
    # На проде false: SMS через Eskiz, кнопка покупки «Оплата скоро», Turnstile.
    DEV: bool = False

    # Публичный сайт: бесплатный демо-детектор ИИ (без входа)
    DEMO_MAX_WORDS: int = 3000
    DEMO_DAILY_LIMIT: int = 5
    # Бесплатная быстрая проверка ИИ — лимиты по ролям (гость = DEMO_*, только общий %)
    # Обычный пользователь: только общий %, без подсветки
    FREE_USER_WORDS: int = 1000
    FREE_USER_PER_DAY: int = 5
    # Подтверждённый преподаватель / организация: с подсветкой (+ 10 полных проверок в неделю отдельно)
    FREE_TEACHER_WORDS: int = 2000
    FREE_TEACHER_PER_DAY: int = 20
    # Сутки демо-лимита считаются в этой таймзоне
    DEMO_TZ: str = "Asia/Tashkent"
    # mock — галочка «Я не робот» (локально); turnstile — Cloudflare Turnstile
    CAPTCHA_PROVIDER: str = "mock"
    TURNSTILE_SITE_KEY: str = ""
    TURNSTILE_SECRET_KEY: str = ""

    # Аккаунты: вход по телефону (SMS-код), Telegram, Google, email
    # true — Telegram/Google/SMS работают как мок (локально, без ключей)
    AUTH_MOCK_PROVIDERS: bool = False
    # Не открывает моки. Тестовый режим только при DEV=true.
    ALLOW_MOCKS: bool = False
    OTP_TTL_SEC: int = 300
    OTP_MAX_ATTEMPTS: int = 5
    # SMS-провайдер: mock | eskiz. Без DEV уходит через Eskiz (ESKIZ_* в .env).
    SMS_PROVIDER: str = "eskiz"
    ESKIZ_EMAIL: str = ""
    ESKIZ_PASSWORD: str = ""
    ESKIZ_TOKEN: str = ""
    ESKIZ_FROM: str = "4546"
    TELEGRAM_LOGIN_BOT_TOKEN: str = ""
    TELEGRAM_LOGIN_BOT_NAME: str = ""
    GOOGLE_CLIENT_ID: str = ""

    # Баланс проверок (самопроверка)
    # Пакеты: code:credits:price_sum через запятую
    PACKAGES: str = "single:1:20000,pack3:3:50000,pack10:10:140000"
    CREDITS_VALID_DAYS: int = 365
    WORDS_PER_CREDIT: int = 25000
    MAX_CREDITS_PER_CHECK: int = 2
    # Отчёт для обычных платных пользователей: ИИ только по разделам, без подсветки предложений
    REPORT_AI_SENTENCE_HIGHLIGHT_PUBLIC: bool = False
    # Доп. очистка PDF (номера страниц / шапка) в тексте для ИИ. По умолчанию выкл. до конца калибровки.
    AI_PDF_STRUCTURE: bool = False

    # Оплата: mock (кнопка «Оплатить» сразу успешна) | live (Payme / Click)
    PAYMENTS_MODE: str = "mock"
    PAYME_MERCHANT_ID: str = ""
    PAYME_SECRET_KEY: str = ""
    PAYME_CHECKOUT_URL: str = "https://checkout.paycom.uz"
    CLICK_SERVICE_ID: str = ""
    CLICK_MERCHANT_ID: str = ""
    CLICK_SECRET_KEY: str = ""
    CLICK_CHECKOUT_URL: str = "https://my.click.uz/services/pay"

    # Free Teacher: бесплатных полных проверок в неделю (неделя с понедельника, DEMO_TZ)
    TEACHER_FREE_WEEKLY: int = 10
    TEACHER_INVITES_LIMIT: int = 10
    # Почта вуза: код подтверждает ящик, статус одобряет суперадмин. Домен совпадает или поддомен.
    TEACHER_EMAIL_DOMAINS: str = (
        "edu.uz,nuu.uz,tdtu.uz,tsue.uz,tsul.uz,tdpu.uz,tuit.uz,uzswlu.uz,samdu.uz,"
        "buxdu.uz,fdu.uz,andmiu.uz,urdu.uz,tma.uz,tdiu.uz,wiut.uz,inha.uz,mdis.uz,ttpu.uz"
    )
    TEACHER_DOC_MAX_MB: int = 10

    # API для разработчиков
    API_TEST_FREE_CHECKS: int = 100

    # Monitoring — пустой DSN → Sentry выключен
    SENTRY_DSN: str = ""
    SENTRY_ENVIRONMENT: str = "production"
    SENTRY_TRACES_SAMPLE_RATE: float = 0.05


settings = Settings()
