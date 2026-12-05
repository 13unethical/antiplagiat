#!/usr/bin/env bash
# Еженедельная ПРОВЕРКА восстановления: берёт последнюю копию Postgres из restic,
# поднимает её в отдельную тестовую базу markly_restore_test, сверяет список таблиц
# и число записей с эталоном, записанным в момент бэкапа. Тестовая база удаляется.
# Боевую базу НЕ трогает. При любой ошибке — уведомление в Telegram.
# Расписание: systemd timer markly-restore-check.timer, понедельник 04:30 Asia/Tashkent.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
. "${SCRIPT_DIR}/markly-backup-common.sh"

TEST_DB="markly_restore_test"
NOTIFIED=0

notify_fail() {
  NOTIFIED=1
  notify_telegram "❌ Markly: проверка восстановления ПРОВАЛЕНА ($(hostname)). $1 Журнал: journalctl -u markly-restore-check -n 100"
}

cleanup() {
  runuser -u postgres -- psql -qAtc "DROP DATABASE IF EXISTS ${TEST_DB}" >/dev/null 2>&1 || true
  [[ -n "${TMP_DIR:-}" ]] && rm -rf "$TMP_DIR"
}
trap 'rc=$?; cleanup; if [[ $rc -ne 0 && $NOTIFIED -eq 0 ]]; then notify_fail "Скрипт упал с кодом $rc."; fi; exit $rc' EXIT

require_backup_env

TMP_DIR="$(mktemp -d /var/tmp/markly-restore-check.XXXXXX)"

log "Скачиваю последнюю копию Postgres из хранилища…"
restic restore latest --tag postgres --target "$TMP_DIR"

DUMP_FILE="$(find "$TMP_DIR" -name 'markly-postgres.dump' | head -1)"
COUNTS_FILE="$(find "$TMP_DIR" -name 'expected_counts.json' | head -1)"
[[ -n "$DUMP_FILE" && -n "$COUNTS_FILE" ]] \
  || { notify_fail "В последней копии нет дампа или эталона счётчиков."; exit 1; }
log "Дамп: $DUMP_FILE"

log "Создаю тестовую базу ${TEST_DB}…"
runuser -u postgres -- psql -qAtc "DROP DATABASE IF EXISTS ${TEST_DB}" >/dev/null
runuser -u postgres -- psql -qAtc "CREATE DATABASE ${TEST_DB} OWNER markly" >/dev/null

TEST_URL="$(db_url_for_db "$TEST_DB")"
log "Восстанавливаю дамп в тестовую базу…"
if ! pg_restore --no-owner --no-privileges --dbname="$TEST_URL" "$DUMP_FILE" > "${TMP_DIR}/pg_restore.log" 2>&1; then
  # pg_restore возвращает !=0 и на некритичных предупреждениях — решает сверка ниже,
  # но если не поднялась даже схема, сверка это поймает. Показываем хвост лога:
  tail -20 "${TMP_DIR}/pg_restore.log" || true
fi

log "Сверяю таблицы и число записей с эталоном…"
ACTUAL_JSON="$(psql "$TEST_URL" -Atc "$(counts_sql)")"

DIFFS="$(python3 - "$COUNTS_FILE" "$ACTUAL_JSON" <<'PY'
import json, sys
expected = json.load(open(sys.argv[1]))
actual = json.loads(sys.argv[2])
diffs = []
for key, exp in expected.items():
    act = actual.get(key)
    if act is None:
        diffs.append(f"{key}: нет в восстановленной базе (эталон {exp})")
    elif int(act) != int(exp):
        diffs.append(f"{key}: эталон {exp}, восстановлено {act}")
for key in actual:
    if key not in expected:
        diffs.append(f"{key}: лишняя таблица/счётчик {actual[key]}")
print("\n".join(diffs))
PY
)"

if [[ -n "$DIFFS" ]]; then
  log "НЕСОВПАДЕНИЯ:"
  log "$DIFFS"
  notify_fail "Число записей/таблиц не совпало с эталоном: ${DIFFS}"
  exit 1
fi

log "OK: все таблицы на месте, число записей совпало с эталоном бэкапа."
log "Удаляю тестовую базу…"
cleanup
trap - EXIT
