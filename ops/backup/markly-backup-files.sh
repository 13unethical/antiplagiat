#!/usr/bin/env bash
# Ежедневный инкрементный бэкап файлов: uploads (внутри неё же лежит web_cache),
# и папка модели ИИ-детектора целиком (model.onnx, calibration.json, токенизатор).
# restic сам шифрует и отправляет только изменившиеся кусочки — повторно 521 МБ не уезжает.
# Расписание: systemd timer markly-backup-files.timer, 03:30 Asia/Tashkent.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
. "${SCRIPT_DIR}/markly-backup-common.sh"

trap 'rc=$?; if [[ $rc -ne 0 ]]; then notify_telegram "❌ Markly backup: файлы/модель НЕ скопированы ($(hostname), код $rc). Журнал: journalctl -u markly-backup-files -n 100"; fi; exit $rc' EXIT

require_backup_env

UPLOADS_DIR="${BACKEND_DIR}/uploads"
MODEL_DIR="${BACKEND_DIR}/app/ml_model"

for d in "$UPLOADS_DIR" "$MODEL_DIR"; do
  [[ -d "$d" ]] || { log "ОШИБКА: нет папки $d"; exit 2; }
done
[[ -f "${MODEL_DIR}/model.onnx" && -f "${MODEL_DIR}/calibration.json" ]] \
  || { log "ОШИБКА: в ${MODEL_DIR} нет model.onnx/calibration.json"; exit 2; }

log "Копирую инкрементно: ${UPLOADS_DIR} + ${MODEL_DIR}…"
restic backup --tag files --tag daily "$UPLOADS_DIR" "$MODEL_DIR"

log "Чищу старые копии: оставляю 14 дневных + 8 недельных…"
restic forget --tag files --keep-daily 14 --keep-weekly 8 --prune

log "ГОТОВО. Последние копии файлов:"
restic snapshots --tag files --latest 3
