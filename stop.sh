#!/bin/bash
# ./stop.sh       — остановить локальный запуск (API, воркер, фронтенд, Docker-инфраструктура)
# ./stop.sh prod  — остановить production stack
ROOT="$(cd "$(dirname "$0")" && pwd)"
DOCKER="docker compose -f $ROOT/docker-compose.yml"
RUN="$ROOT/.local"

if [ "$1" = "prod" ]; then
  echo "Останавливаю production stack..."
  $DOCKER --profile prod down
  echo "Готово"
  exit 0
fi

echo "=== Остановка локального запуска ==="
for name in web worker api; do
  if [ -f "$RUN/$name.pid" ]; then
    pid=$(cat "$RUN/$name.pid")
    pkill -P "$pid" 2>/dev/null || true
    kill "$pid" 2>/dev/null && echo "  $name остановлен" || echo "  $name уже остановлен"
    rm -f "$RUN/$name.pid"
  fi
done
pkill -f "scripts/dev_server.py" 2>/dev/null || true
lsof -ti:3000 | xargs kill 2>/dev/null || true

$DOCKER stop postgres redis qdrant >/dev/null 2>&1 && echo "  postgres, redis, qdrant остановлены"
echo "Всё остановлено."
