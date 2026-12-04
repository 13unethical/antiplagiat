#!/usr/bin/env bash
# Проверка markly.study и docmaxxing.com раз в минуту → Telegram при падении/восстановлении.
#
# Установка (на любой Linux с curl, не на прод Markly без спроса):
#   1. Положите токен бота в файл (права 600), chat_id — второй файл или env.
#   2. crontab -e →  * * * * * /path/to/uptime_telegram.sh
#
# Нужные файлы рядом со скриптом или через env:
#   TELEGRAM_BOT_TOKEN_FILE  (по умолчанию ./secrets/telegram_bot_token)
#   TELEGRAM_CHAT_ID_FILE    (по умолчанию ./secrets/telegram_chat_id)
#   STATE_DIR                (по умолчанию /var/tmp/markly_uptime)

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
TOKEN_FILE="${TELEGRAM_BOT_TOKEN_FILE:-$ROOT/secrets/telegram_bot_token}"
CHAT_FILE="${TELEGRAM_CHAT_ID_FILE:-$ROOT/secrets/telegram_chat_id}"
STATE_DIR="${STATE_DIR:-/var/tmp/markly_uptime}"
TIMEOUT="${HTTP_TIMEOUT:-15}"

URLS=(
  "https://markly.study"
  "https://docmaxxing.com"
)

mkdir -p "$STATE_DIR"

if [[ ! -f "$TOKEN_FILE" || ! -f "$CHAT_FILE" ]]; then
  echo "Missing token/chat files: $TOKEN_FILE / $CHAT_FILE" >&2
  exit 1
fi
TOKEN="$(tr -d '[:space:]' < "$TOKEN_FILE")"
CHAT_ID="$(tr -d '[:space:]' < "$CHAT_FILE")"

tg() {
  local text="$1"
  curl -fsS -X POST "https://api.telegram.org/bot${TOKEN}/sendMessage" \
    --data-urlencode "chat_id=${CHAT_ID}" \
    --data-urlencode "text=${text}" \
    --data-urlencode "disable_web_page_preview=true" >/dev/null || true
}

check_one() {
  local url="$1"
  local key
  key="$(echo "$url" | sed 's/[^a-zA-Z0-9]//_/g')"
  local state_file="$STATE_DIR/$key"
  local prev="unknown"
  [[ -f "$state_file" ]] && prev="$(cat "$state_file")"

  local code
  code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time "$TIMEOUT" -L "$url" || echo "000")"
  local now="down"
  # 2xx/3xx = up
  if [[ "$code" =~ ^[23][0-9][0-9]$ ]]; then
    now="up"
  fi
  echo "$now" > "$state_file"

  if [[ "$prev" != "$now" ]]; then
    if [[ "$now" == "down" ]]; then
      tg "DOWN $url (HTTP $code) $(date -u +%Y-%m-%dT%H:%MZ)"
    elif [[ "$prev" != "unknown" ]]; then
      tg "UP $url (HTTP $code) $(date -u +%Y-%m-%dT%H:%MZ)"
    fi
  fi
  echo "$(date -u +%H:%M:%SZ) $url -> $code ($now, was $prev)"
}

for u in "${URLS[@]}"; do
  check_one "$u"
done
