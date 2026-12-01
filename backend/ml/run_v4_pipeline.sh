#!/usr/bin/env bash
# Ждёт окончания всех wash_ai.py → data/v4 → DistilBERT → ONNX
set -euo pipefail
cd "$(dirname "$0")"
PY="${PWD}/.venv/bin/python"
export TOKENIZERS_PARALLELISM=false
export PYTORCH_ENABLE_MPS_FALLBACK=1

echo "=== wait all wash_ai.py ==="
while pgrep -f 'wash_ai.py' >/dev/null 2>&1; do
  n=$(find data/ai_v2 -path '*/wash-*/*.txt' 2>/dev/null | wc -l | tr -d ' ')
  echo "$(date +%H:%M:%S) wash still running; washed_txt=$n"
  sleep 45
done
n=$(find data/ai_v2 -path '*/wash-*/*.txt' 2>/dev/null | wc -l | tr -d ' ')
echo "wash done; washed_txt=$n"
if [[ "$n" -lt 200 ]]; then
  echo "WARNING: мало washed ($n) — всё равно собираем датасет"
fi

echo "=== make_dataset_v3 → data/v4 ==="
"$PY" -u make_dataset_v3.py --human data/human --ai data/ai_v2 --out data/v4 --per-lang 5000

echo "=== train DistilBERT MPS → runs/ai-v4-wash ==="
"$PY" -u train.py \
  --data data/v4 \
  --model distilbert-base-multilingual-cased \
  --epochs 3 \
  --batch 8 \
  --max-len 128 \
  --out runs/ai-v4-wash

echo "=== export ONNX → ../app/ml_model ==="
"$PY" -u export_onnx.py --model runs/ai-v4-wash --out ../app/ml_model

echo "=== DONE v4 $(date) ==="
ls -la ../app/ml_model/model.onnx runs/ai-v4-wash/calibration.json
cat runs/ai-v4-wash/calibration.json
