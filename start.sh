#!/bin/bash
# Usage:
#   ./start.sh       — локально: Docker (postgres, redis) + миграции + тестовые данные +
#                      API :8000 + воркер + фронтенд :3000 в фоне. Логи и PID — в .local/
#   ./start.sh prod  — prod mode: full Docker stack
# Остановить: ./stop.sh

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
DOCKER="docker compose -f $ROOT/docker-compose.yml"
RUN="$ROOT/.local"
PY="$ROOT/backend/.venv/bin/python"

if [ "$1" = "prod" ]; then
  echo "=== Production start (full Docker stack) ==="
  $DOCKER --profile prod up --build -d
  echo ""
  echo "  Frontend: http://localhost:3000"
  echo "  API docs: http://localhost:8000/docs"
  echo ""
  echo "Logs: docker compose --profile prod logs -f"
  exit 0
fi

mkdir -p "$RUN"

if [ ! -x "$PY" ]; then
  echo "Нет backend/.venv. Создайте его:"
  echo "  cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
  exit 1
fi
if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "Нет frontend/node_modules. Выполните: cd frontend && npm install"
  exit 1
fi

echo "[1/5] Docker: postgres, redis, qdrant..."
if ! docker info >/dev/null 2>&1; then
  open -a Docker 2>/dev/null || true
  for _ in $(seq 1 60); do docker info >/dev/null 2>&1 && break; sleep 2; done
fi
$DOCKER up -d postgres redis qdrant >/dev/null
for _ in $(seq 1 30); do $DOCKER exec -T postgres pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done

echo "[2/5] Миграции и тестовые данные..."
cd "$ROOT/backend"
set -a; source "$ROOT/ops/local/local.env"; set +a
"$PY" -m alembic upgrade head >"$RUN/migrate.log" 2>&1 || { cat "$RUN/migrate.log"; exit 1; }
"$PY" seed.py >"$RUN/seed.log" 2>&1
"$PY" seed_local.py >>"$RUN/seed.log" 2>&1

start_bg() {  # name, command...
  local name="$1"; shift
  if [ -f "$RUN/$name.pid" ] && kill -0 "$(cat "$RUN/$name.pid")" 2>/dev/null; then
    echo "      $name уже запущен (PID $(cat "$RUN/$name.pid"))"
    return
  fi
  nohup "$@" >"$RUN/$name.log" 2>&1 &
  echo $! >"$RUN/$name.pid"
  echo "      $name: PID $! (лог .local/$name.log)"
}

echo "[3/5] API :8000..."
start_bg api "$PY" -u "$ROOT/backend/scripts/dev_server.py" api

echo "[4/5] Воркер проверок..."
if "$PY" -c "import redis" 2>/dev/null; then
  start_bg worker "$PY" -u "$ROOT/backend/scripts/dev_server.py" worker
else
  echo "      Пакет redis не установлен — проверки идут внутри API (без отдельного воркера)."
  echo "      Чтобы включить воркер: backend/.venv/bin/pip install -r backend/requirements.txt"
fi

echo "[5/5] Фронтенд :3000..."
cd "$ROOT/frontend"
start_bg web npm run dev

printf "      Ждём API"
for _ in $(seq 1 90); do curl -s -m 2 http://127.0.0.1:8000/health >/dev/null && break; printf "."; sleep 2; done
echo ""

echo ""
echo "================================================"
echo "  Сайт:      http://localhost:3000"
echo "  API docs:  http://localhost:8000/docs"
echo "  Аккаунты:  .local/seed.log (пароль Test12345)"
echo "  Стоп:      ./stop.sh"
echo "================================================"
