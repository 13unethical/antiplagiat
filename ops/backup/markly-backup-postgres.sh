#!/usr/bin/env bash
# Ежедневный бэкап Postgres: pg_dump -> зашифрованный restic-репозиторий (Backblaze B2).
# Хранение: 14 дневных + 8 недельных копий (restic forget --keep-daily 14 --keep-weekly 8).
# Расписание: systemd timer markly-backup-postgres.timer, 03:00 Asia/Tashkent.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# На сервере common-файл лежит рядом (/usr/local/sbin), в репозитории — тоже рядом
# shellcheck disable=SC1091
. "${SCRIPT_DIR}/markly-backup-common.sh"

FAILED=0
trap 'rc=$?; if [[ $rc -ne 0 ]]; then notify_telegram "❌ Markly backup: Postgres НЕ скопирован ($(hostname), код $rc). Журнал: journalctl -u markly-backup-postgres -n 100"; fi; exit $rc' EXIT

require_backup_env
mkdir -p "$STAGING_DIR"

DB="$(db_url)"
[[ -n "$DB" ]] || { log "ОШИБКА: не нашёл DATABASE_URL"; exit 2; }

DUMP_FILE="${STAGING_DIR}/markly-postgres.dump"
COUNTS_FILE="${STAGING_DIR}/expected_counts.json"

log "Считаю записи в таблицах (эталон для проверки восстановления)…"
psql "$DB" -Atc "$(counts_sql)" > "${COUNTS_FILE}.tmp"
python3 -m json.tool "${COUNTS_FILE}.tmp" > "$COUNTS_FILE"
rm -f "${COUNTS_FILE}.tmp"

log "Снимаю дамп базы…"
pg_dump --format=custom --no-owner --no-privileges "$DB" > "${DUMP_FILE}.tmp"
mv "${DUMP_FILE}.tmp" "$DUMP_FILE"
ls -lh "$DUMP_FILE" "$COUNTS_FILE"

log "Отправляю в зашифрованное хранилище (restic)…"
restic backup --tag postgres --tag daily "$DUMP_FILE" "$COUNTS_FILE"

log "Чищу старые копии: оставляю 14 дневных + 8 недельных…"
restic forget --tag postgres --keep-daily 14 --keep-weekly 8 --prune

log "ГОТОВО. Последние копии Postgres:"
restic snapshots --tag postgres --latest 3
