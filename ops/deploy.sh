#!/usr/bin/env bash
# Деплой Markly backend на Hostinger VPS целиком из main.
#
# Использование (с ноутбука, где есть SSH к проду):
#   ./ops/deploy.sh
#   MARKLY_HOST=root@76.13.248.62 ./ops/deploy.sh
#
# Что делает:
#   1) git fetch + checkout main (локально, чистый tree коммита)
#   2) бэкап текущего backend на сервере → backend.prev-<sha>
#   3) rsync всего backend из коммита main (без .venv/.env/uploads/ml_model*)
#   4) pip install -r requirements.txt
#   5) alembic upgrade head
#   6) systemctl restart markly-api markly-worker
#   7) healthcheck: короткая текстовая проверка → status=done
#   8) при провале healthcheck — откат rsync из бэкапа + restart
#   Перед выкладкой: регрессия ИИ на 40 текстах holdout. Деплой стоп,
#   если средний % на ИИ-текстах < 60 или на человеческих > 20.
#   Плюс гейт v7: на научных статьях до 2022-11 ложных ≥50% не больше 2%.
#
# Дальше деплой только через этот скрипт (не отдельными файлами).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${MARKLY_HOST:-root@76.13.248.62}"
REMOTE_DIR="${MARKLY_REMOTE_DIR:-/root/markly}"
REMOTE_BACKEND="$REMOTE_DIR/backend"
BRANCH="${MARKLY_BRANCH:-main}"
HEALTH_TIMEOUT_SEC="${MARKLY_HEALTH_TIMEOUT_SEC:-360}"
SSH_OPTS=( -o BatchMode=yes -o ConnectTimeout=25 )

log() { printf '[%s] %s\n' "$(date -u +%H:%M:%SZ)" "$*"; }
die() { log "ERROR: $*"; exit 1; }

rollback() {
  log "Rolling back to $BACKUP_NAME"
  ssh_r "set -e
cd $REMOTE_DIR
test -d '$BACKUP_NAME' || { echo 'no backup'; exit 1; }
rsync -a --delete \
  --exclude '.venv/' --exclude '.env' --exclude '.env.*' \
  --exclude 'uploads/' --exclude 'app/ml_model*' \
  '$BACKUP_NAME/' backend/
systemctl restart markly-api markly-worker
sleep 3
systemctl is-active markly-api markly-worker
# restore previous commit marker if known
if [ -f '$BACKUP_NAME/.from_commit' ]; then
  cp '$BACKUP_NAME/.from_commit' .deployed_commit
fi
" || true
}


ssh_r() { ssh "${SSH_OPTS[@]}" "$HOST" "$@"; }

cd "$ROOT"

log "Ensure clean deploy from origin/$BRANCH"
git fetch origin "$BRANCH"
TARGET="$(git rev-parse "origin/$BRANCH")"
log "Deploy target: $TARGET ($(git log -1 --oneline "$TARGET"))"

STAGING="$(mktemp -d /tmp/markly-deploy.XXXXXX)"
cleanup() { rm -rf "$STAGING"; }
trap cleanup EXIT

git archive "$TARGET" backend | tar -x -C "$STAGING"
test -d "$STAGING/backend" || die "git archive produced no backend/"

AI_GATE_MODEL="${MARKLY_AI_MODEL_DIR:-$ROOT/backend/app/ml_model_v6_xlmr_int8}"
AI_GATE_PY="$ROOT/backend/.venv/bin/python"
test -x "$AI_GATE_PY" || die "нет $AI_GATE_PY для регрессии ИИ"
test -f "$AI_GATE_MODEL/model.onnx" || die "нет модели для регрессии ИИ: $AI_GATE_MODEL"
test -f "$STAGING/backend/scripts/ai_regression_gate.py" || die "в коммите нет scripts/ai_regression_gate.py"
log "AI regression gate on $TARGET"
if ! (
  cd "$STAGING/backend"
  AI_MODEL_DIR="$AI_GATE_MODEL" "$AI_GATE_PY" scripts/ai_regression_gate.py
); then
  die "deploy blocked: AI holdout gate failed"
fi

SCIENCE_CORPUS="$ROOT/backend/ml/data/v7_collect/science_human.jsonl"
if [ -f "$STAGING/backend/scripts/science_fpr_gate.py" ] && [ -f "$SCIENCE_CORPUS" ]; then
  SCIENCE_N="$(grep -c . "$SCIENCE_CORPUS" || true)"
  if [ "${SCIENCE_N:-0}" -ge 50 ]; then
    log "Science FPR gate on pre-2022-11 articles"
    if ! (
      cd "$STAGING/backend"
      AI_MODEL_DIR="$AI_GATE_MODEL" "$AI_GATE_PY" scripts/science_fpr_gate.py --corpus "$SCIENCE_CORPUS"
    ); then
      die "deploy blocked: science FPR gate failed"
    fi
  else
    log "Science FPR gate skipped: corpus has ${SCIENCE_N:-0} articles, need 50"
  fi
else
  log "Science FPR gate skipped: script or corpus missing"
fi

PREV_SHA="$(ssh_r "cat $REMOTE_DIR/.deployed_commit 2>/dev/null || echo unknown")"
BACKUP_NAME="backend.prev-${PREV_SHA}"
log "Remote previously deployed: $PREV_SHA → backup $BACKUP_NAME"

log "Backup current backend on server"
ssh_r "set -e
cd $REMOTE_DIR
rm -rf '$BACKUP_NAME'
# hardlink-friendly copy of code only (keep .venv/.env/uploads in place)
mkdir -p '$BACKUP_NAME'
rsync -a \
  --exclude '.venv' --exclude '.env' --exclude '.env.*' \
  --exclude 'uploads' --exclude '__pycache__' --exclude '*.pyc' \
  --exclude 'app/ml_model*' --exclude '.pytest_cache' \
  backend/ '$BACKUP_NAME/'
cp -a backend/.env '$BACKUP_NAME/.env.bak' 2>/dev/null || true
echo '$PREV_SHA' > '$BACKUP_NAME/.from_commit'
"

log "Rsync whole backend from $TARGET"
rsync -az --delete \
  --exclude '.venv/' \
  --exclude '.env' \
  --exclude '.env.*' \
  --exclude 'uploads/' \
  --exclude '__pycache__/' \
  --exclude '*.pyc' \
  --exclude 'app/ml_model/' \
  --exclude 'app/ml_model_*/' \
  --exclude 'app/ml_model_*' \
  --exclude '.pytest_cache/' \
  -e "ssh ${SSH_OPTS[*]}" \
  "$STAGING/backend/" "$HOST:$REMOTE_BACKEND/"

log "Record target commit + install + migrate + restart"
if ! ssh_r "set -e
cd $REMOTE_BACKEND
echo '$TARGET' > $REMOTE_DIR/.deployed_commit_prev_attempt
. .venv/bin/activate
pip install -q -r requirements.txt
alembic upgrade head
systemctl restart markly-api markly-worker
sleep 3
systemctl is-active markly-api markly-worker
echo '$TARGET' > $REMOTE_DIR/.deployed_commit
"; then
  rollback
  die "deploy rolled back after install/migrate/restart failure"
fi


log "Pre-health: pause reclaim poison — mark stale processing (>30m) failed temporarily, flush Redis check queue"
ssh_r "set -e
cd $REMOTE_BACKEND
. .venv/bin/activate
python - <<'PY'
import asyncio
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.check import Check
from app.services.check_queue import QUEUE_KEY, _client

async def main():
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(
            select(Check).where(Check.status == 'processing', Check.created_at < cutoff)
        )).scalars().all()
        for c in rows:
            c.status = 'failed'
            c.error_message = (c.error_message or '') + ' | deploy-prehealth: stale processing cleared'
        await db.commit()
        print('cleared_stale', len(rows))
    try:
        n = _client().delete(QUEUE_KEY)
        print('flushed_queue', n)
    except Exception as e:
        print('flush_err', e)

asyncio.run(main())
PY
systemctl restart markly-worker
sleep 4
systemctl is-active markly-worker
"

log "Healthcheck: short text check → done (timeout ${HEALTH_TIMEOUT_SEC}s)"
HEALTH_OUT="$(ssh_r "set -e
cd $REMOTE_BACKEND
. .venv/bin/activate
python - <<'PY'
import asyncio, time, uuid, sys
from pathlib import Path
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.check import Check
from app.models.user import User
from app.services.check_queue import enqueue_check, release_check_lock, try_acquire_check_lock

assert callable(release_check_lock) and callable(try_acquire_check_lock)

async def main():
    text = (
        'Короткий тестовый текст для healthcheck деплоя. '
        'Узбекистан малый бизнес кредит 2024. Повтор предложения для шингла.'
    )
    async with AsyncSessionLocal() as db:
        user = (await db.execute(
            select(User).where(
                User.status == 'active',
                User.org_id.is_not(None),
            ).limit(1)
        )).scalar_one()
        cid = uuid.uuid4()
        up = Path('uploads'); up.mkdir(exist_ok=True)
        fpath = up / f'{cid}.txt'
        fpath.write_text(text, encoding='utf-8')
        db.add(Check(
            id=cid,
            org_id=user.org_id,
            submitted_by=user.id,
            filename='deploy-healthcheck.txt',
            file_path=str(fpath),
            file_size=fpath.stat().st_size,
            status='processing',
            work_title='deploy healthcheck',
            student_name='deploy',
        ))
        await db.commit()
    assert enqueue_check(cid), 'enqueue failed (Redis?)'
    print('HEALTH_ID', cid)
    deadline = time.time() + int('${HEALTH_TIMEOUT_SEC}')
    while time.time() < deadline:
        await asyncio.sleep(3)
        async with AsyncSessionLocal() as db:
            row = (await db.execute(select(Check).where(Check.id == cid))).scalar_one()
            print('STATUS', row.status, (row.error_message or '')[:120])
            if row.status == 'done':
                print('HEALTH_OK')
                return
            if row.status == 'failed':
                print('HEALTH_FAIL', row.error_message)
                sys.exit(2)
    print('HEALTH_TIMEOUT')
    sys.exit(3)

asyncio.run(main())
PY
" )" || {
  echo "$HEALTH_OUT"
  rollback
  die "deploy rolled back after healthcheck failure"
}

echo "$HEALTH_OUT"
echo "$HEALTH_OUT" | grep -q HEALTH_OK || {
  rollback
  die "deploy rolled back: HEALTH_OK missing"
}

# confirm no ImportError shortly after
ssh_r "journalctl -u markly-worker --since '45 sec ago' --no-pager | grep -q ImportError && exit 1 || exit 0" \
  || { rollback; die "ImportError in worker logs after deploy"; }

log "Deploy OK: $TARGET"
echo "$TARGET"
