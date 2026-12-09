#!/bin/bash
# Забрать правки дизайнера обратно во frontend/ (только файлы фронтенда, без node_modules/.next/.env).
# Usage: ./ops/design/import.sh <папка дизайнера>
# После — смотрите git diff и проверяйте с настоящим бэкендом (./start.sh).
set -e
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SRC="${1:?Укажите папку дизайнера}"
[ -f "$SRC/package.json" ] && [ -d "$SRC/src" ] || { echo "$SRC не похожа на папку фронтенда"; exit 1; }
if [ -n "$(git -C "$ROOT" status --porcelain -- frontend/src frontend/public)" ]; then
  echo "Во frontend/ есть незакоммиченные изменения — сначала закоммитьте их."
  exit 1
fi
BASE=$(cat "$SRC/.markly-base" 2>/dev/null || echo "?")
echo "База выгрузки: $BASE, текущий HEAD: $(git -C "$ROOT" rev-parse --short HEAD)"
rsync -a --delete \
  --exclude node_modules --exclude .next --exclude '.env*' --exclude .vercel --exclude .git \
  --exclude tsconfig.tsbuildinfo --exclude .markly-base --exclude .gitignore \
  --exclude Dockerfile --exclude vercel.json \
  "$SRC/" "$ROOT/frontend/"
cd "$ROOT"
git status --short -- frontend
echo ""
echo "Правки дизайнера во frontend/. Проверьте: git diff -- frontend, затем ./start.sh"
