#!/usr/bin/env bash
# Смоук Markly API для партнёра researcher.uz (bundle=essay + full).
# Требует: curl, python3 (JSON).
#
#   export MARKLY_API_KEY='mk_test_…'
#   export MARKLY_API_BASE='https://api.markly.study'   # optional
#   export MARKLY_WEBHOOK_URL='https://…'               # optional
#   ./scripts/smoke_researcher_uz_api.sh

set -euo pipefail

BASE="${MARKLY_API_BASE:-https://api.markly.study}"
KEY="${MARKLY_API_KEY:-}"
WEBHOOK="${MARKLY_WEBHOOK_URL:-}"
POLL_MAX="${MARKLY_POLL_MAX:-60}"
POLL_SLEEP="${MARKLY_POLL_SLEEP:-5}"

if [[ -z "$KEY" ]]; then
  echo "ERROR: set MARKLY_API_KEY" >&2
  exit 1
fi

SAMPLE='Markly smoke test for researcher.uz partner integration.
This paragraph is long enough to pass the fifty character minimum for text_content.
We check AI detection and optional plagiarism services via the public API.'

create_check() {
  local bundle="$1"
  local args=(
    -sS -X POST "${BASE}/api/v1/checks"
    -H "X-API-Key: ${KEY}"
    -F "text_content=${SAMPLE}"
    -F "work_title=researcher.uz smoke ${bundle}"
    -F "bundle=${bundle}"
    -F "language=auto"
  )
  if [[ -n "$WEBHOOK" ]]; then
    args+=(-F "webhook_url=${WEBHOOK}")
  fi
  curl "${args[@]}"
}

poll_check() {
  local id="$1"
  local i status
  for ((i = 1; i <= POLL_MAX; i++)); do
    status=$(curl -sS "${BASE}/api/v1/checks/${id}" -H "X-API-Key: ${KEY}" \
      | python3 -c "import sys,json; print(json.load(sys.stdin).get('status',''))")
    echo "  poll ${i}/${POLL_MAX}: status=${status}"
    if [[ "$status" == "done" || "$status" == "failed" ]]; then
      curl -sS "${BASE}/api/v1/checks/${id}" -H "X-API-Key: ${KEY}" \
        | python3 -c "
import sys, json
d = json.load(sys.stdin)
print('  result:', {
  'status': d.get('status'),
  'ai_percent': d.get('ai_percent'),
  'similarity_percent': d.get('similarity_percent'),
  'language': d.get('language'),
  'word_count': d.get('word_count'),
  'error_message': d.get('error_message'),
})
"
      return 0
    fi
    sleep "$POLL_SLEEP"
  done
  echo "  WARN: timeout waiting for ${id}" >&2
  return 1
}

echo "BASE=${BASE}"
echo "webhook=${WEBHOOK:-<none>}"
echo

ok=0
for bundle in essay full; do
  echo "=== create bundle=${bundle} ==="
  resp=$(create_check "$bundle")
  echo "$resp" | python3 -m json.tool 2>/dev/null || echo "$resp"
  id=$(echo "$resp" | python3 -c "import sys,json; print(json.load(sys.stdin).get('id',''))" 2>/dev/null || true)
  if [[ -z "$id" ]]; then
    echo "FAIL: no check id for ${bundle}" >&2
    ok=1
    continue
  fi
  echo "check_id=${id}"
  if ! poll_check "$id"; then
    ok=1
  fi
  echo
done

if [[ $ok -eq 0 ]]; then
  echo "SMOKE OK"
else
  echo "SMOKE FINISHED WITH ERRORS" >&2
  exit 1
fi
