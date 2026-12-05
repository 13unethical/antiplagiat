#!/usr/bin/env bash
# Общие функции бэкапов Markly. Секреты лежат НЕ здесь, а в /etc/markly/backup.env
# (права 600, только root). Шаблон: ops/backup/backup.env.example
set -euo pipefail

BACKUP_ENV_FILE="${BACKUP_ENV_FILE:-/etc/markly/backup.env}"
if [[ -f "$BACKUP_ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  . "$BACKUP_ENV_FILE"
  set +a
fi

BACKEND_DIR="${MARKLY_BACKEND_DIR:-/root/markly/backend}"
STAGING_DIR="${MARKLY_BACKUP_STAGING:-/var/lib/markly-backup/staging}"

log() { echo "[$(date '+%F %T %Z')] $*"; }

require_backup_env() {
  local missing=0
  for var in RESTIC_REPOSITORY RESTIC_PASSWORD AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY; do
    if [[ -z "${!var:-}" || "${!var}" == *CHANGE_ME* ]]; then
      log "ОШИБКА: не заполнена переменная $var в $BACKUP_ENV_FILE"
      missing=1
    fi
  done
  [[ "$missing" -eq 0 ]] || exit 2
  export RESTIC_REPOSITORY RESTIC_PASSWORD AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY
  # Backblaze B2 через S3-интерфейс: регион обязателен для restic
  export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-west-004}"
}

notify_telegram() {
  local text="$1"
  if [[ -z "${TELEGRAM_BOT_TOKEN:-}" || -z "${TELEGRAM_CHAT_ID:-}" ]]; then
    log "Telegram не настроен, уведомление только в журнал: $text"
    return 0
  fi
  curl -fsS -m 20 -X POST \
    "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
    -d "chat_id=${TELEGRAM_CHAT_ID}" \
    --data-urlencode "text=$text" >/dev/null \
    || log "Не удалось отправить уведомление в Telegram"
}

# DATABASE_URL из backend/.env -> обычный postgresql:// для psql/pg_dump
db_url() {
  local url="${BACKUP_DATABASE_URL:-}"
  if [[ -z "$url" && -f "$BACKEND_DIR/.env" ]]; then
    url="$(grep -E '^DATABASE_URL=' "$BACKEND_DIR/.env" | head -1 | cut -d= -f2-)"
  fi
  url="${url/postgresql+asyncpg/postgresql}"
  url="${url/postgresql+psycopg/postgresql}"
  url="${url/postgresql+psycopg2/postgresql}"
  printf '%s' "$url"
}

# Тот же URL, но с другим именем базы (для тестовой БД восстановления)
db_url_for_db() {
  python3 - "$1" "$(db_url)" <<'PY'
import sys
from urllib.parse import urlparse, urlunparse
name, url = sys.argv[1], sys.argv[2]
p = urlparse(url)
print(urlunparse(p._replace(path="/" + name)))
PY
}

# Таблицы, число записей в которых сверяем при проверке восстановления
BACKUP_COUNT_TABLES="organizations users invitations groups students checks check_documents check_matches corpus_documents corpus_shingles repository_documents api_keys"

counts_sql() {
  local parts="'__public_tables__', (select count(*) from pg_tables where schemaname='public')"
  local t
  for t in $BACKUP_COUNT_TABLES; do
    parts+=", '$t', (select count(*) from ${t})"
  done
  echo "select json_build_object(${parts})"
}
