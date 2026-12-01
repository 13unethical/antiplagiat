#!/usr/bin/env bash
# Полный цикл: дождаться topup+wash → data/v5 → train → LOGO → honest eval → ONNX
set -euo pipefail
cd "$(dirname "$0")"
PY="${PWD}/.venv/bin/python"
export TOKENIZERS_PARALLELISM=false
export PYTORCH_ENABLE_MPS_FALLBACK=1
LOG=logs/run_v5_full.log
mkdir -p logs

exec > >(tee -a "$LOG") 2>&1

echo "=== START v5 $(date) ==="

echo "=== wait topup_uz_latin.py + wash_ai.py ==="
while pgrep -f 'topup_uz_latin.py|wash_ai.py' >/dev/null 2>&1; do
  uz=$(find "$(dirname "$PWD")/../.." -path '*/human_corpus/uz_latin/*.txt' 2>/dev/null | wc -l | tr -d ' ')
  # local known path
  uz=$(find "$HOME/Desktop/human_corpus/uz_latin" -name '*.txt' 2>/dev/null | wc -l | tr -d ' ')
  wash=$(find data/ai_v2 -path '*/wash-*/*.txt' 2>/dev/null | wc -l | tr -d ' ')
  echo "$(date +%H:%M:%S) waiting… uz_latin=$uz wash=$wash"
  sleep 60
done

uz=$(find "$HOME/Desktop/human_corpus/uz_latin" -name '*.txt' 2>/dev/null | wc -l | tr -d ' ')
wash=$(find data/ai_v2 -path '*/wash-*/*.txt' 2>/dev/null | wc -l | tr -d ' ')
echo "collectors done: uz_latin=$uz wash=$wash"

echo "=== ingest human symlinks ==="
"$PY" -u ingest_human_corpus.py --src "$HOME/Desktop/human_corpus" --out data/human

echo "=== make_dataset_v3 → data/v5 ==="
"$PY" -u make_dataset_v3.py --human data/human --ai data/ai_v2 --out data/v5 --per-lang 5000

echo "=== train DistilBERT → runs/ai-v5 ==="
"$PY" -u train.py \
  --data data/v5 \
  --model distilbert-base-multilingual-cased \
  --epochs 3 \
  --batch 8 \
  --max-len 128 \
  --out runs/ai-v5

echo "=== LOGO: exclude gpt-4o-mini ==="
"$PY" -u make_dataset_v3.py --human data/human --ai data/ai_v2 --out data/v5-lomo-gpt \
  --per-lang 4000 --exclude-generator gpt-4o-mini
"$PY" -u train.py \
  --data data/v5-lomo-gpt \
  --model distilbert-base-multilingual-cased \
  --epochs 2 \
  --batch 8 \
  --max-len 128 \
  --out runs/ai-v5-lomo-gpt
if [[ -f data/v5-lomo-gpt/holdout.jsonl ]]; then
  "$PY" -u eval.py --model runs/ai-v5-lomo-gpt --data data/v5-lomo-gpt/holdout.jsonl \
    | tee logs/lomo_gpt4omini.json || true
fi

echo "=== export ONNX → ../app/ml_model ==="
"$PY" -u export_onnx.py --model runs/ai-v5 --out ../app/ml_model

echo "=== honest protocol eval + calibration ==="
export AI_MODEL_DIR=../app/ml_model
"$PY" -u eval_honest_protocol.py \
  --data-dir data/v5 \
  --wash-dir data/ai_v2 \
  --org-slug v5-holdout \
  --write-calibration \
  || true

echo "=== archive-style eval (fallback = v5 test) ==="
"$PY" -u eval_on_archive.py \
  --fallback-human-jsonl data/v5/test.jsonl \
  --ai-jsonl data/v5/test.jsonl \
  --train-jsonl data/v5/train.jsonl \
  --wash-dir data/ai_v2 \
  --doc-only \
  --org-slug v5-archive-fallback \
  || true

echo "=== DONE v5 $(date) ==="
ls -la ../app/ml_model/model.onnx runs/ai-v5/calibration.json 2>/dev/null || true
