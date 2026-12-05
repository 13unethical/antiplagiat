#!/usr/bin/env bash
# ============================================================
# Выгрузка обучающих данных Markly с Mac в тот же зашифрованный
# restic-репозиторий (Backblaze B2), что и бэкапы сервера.
#
# Копирует (~22 ГБ типично):
#   backend/ml/data, backend/ml/runs, backend/app/ml_model*
# Первый запуск уезжает долго (часы). Прервалось — запусти ещё раз.
#
# Подготовка (один раз) — см. PROJECT_LOG § бэкап Mac / B2:
#   1) brew install restic
#   2) ~/.config/markly/backup.env (chmod 600) из ops/backup/backup.env.example
#
# Запуск:  bash ops/backup/mac-backup-training.sh
# Проверка: restic snapshots --tag mac-training
# ============================================================
set -euo pipefail

ENV_FILE="${HOME}/.config/markly/backup.env"
if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a
fi

for var in RESTIC_REPOSITORY RESTIC_PASSWORD AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY; do
  if [[ -z "${!var:-}" || "${!var}" == *CHANGE_ME* ]]; then
    echo "Не заполнена переменная $var. Заполни $ENV_FILE (см. шапку этого скрипта)." >&2
    exit 2
  fi
done
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-west-004}"

REPO_ROOT="${MARKLY_REPO:-$HOME/Desktop/antiplagiat}"
DATA_DIR="${REPO_ROOT}/backend/ml/data"
RUNS_DIR="${REPO_ROOT}/backend/ml/runs"
APP_DIR="${REPO_ROOT}/backend/app"

for d in "$DATA_DIR" "$RUNS_DIR" "$APP_DIR"; do
  [[ -d "$d" ]] || { echo "Нет папки $d" >&2; exit 2; }
done

shopt -s nullglob
MODEL_DIRS=("$APP_DIR"/ml_model "$APP_DIR"/ml_model_*)
shopt -u nullglob

echo "Репозиторий: $REPO_ROOT"
du -sh "$DATA_DIR" "$RUNS_DIR" "${MODEL_DIRS[@]}" 2>/dev/null || true

# --host фиксируем, чтобы все копии с этого Mac группировались вместе
restic backup \
  --tag mac-training \
  --host markly-mac \
  --exclude '**/__pycache__' \
  "$DATA_DIR" "$RUNS_DIR" "${MODEL_DIRS[@]}"

echo
echo "Готово. Что лежит в хранилище по этой метке:"
restic snapshots --tag mac-training
echo
echo "Подсказка: старые промежуточные чекпоинты можно потом подчистить:"
echo "  restic forget --tag mac-training --keep-last 3 --prune"
