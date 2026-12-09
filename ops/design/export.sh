#!/bin/bash
# Выгрузить фронтенд в отдельную папку для дизайнера (без бэкенда, секретов и сборок).
# Usage: ./ops/design/export.sh [папка]   (по умолчанию ~/Desktop/markly-design)
set -e
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DEST="${1:-$HOME/Desktop/markly-design}"
if [ -e "$DEST" ] && [ -n "$(ls -A "$DEST" 2>/dev/null)" ]; then
  echo "Папка $DEST не пустая — укажите другую или удалите её."
  exit 1
fi
mkdir -p "$DEST"
rsync -a \
  --exclude node_modules --exclude .next --exclude '.env*' --exclude .vercel \
  --exclude tsconfig.tsbuildinfo --exclude Dockerfile --exclude vercel.json \
  "$ROOT/frontend/" "$DEST/"
cat > "$DEST/.gitignore" <<'GI'
node_modules/
.next/
.env*
tsconfig.tsbuildinfo
.DS_Store
GI
SRC_SHA=$(git -C "$ROOT" rev-parse --short HEAD)
echo "$SRC_SHA" > "$DEST/.markly-base"
cd "$DEST"
git init -q
git add -A
git commit -q -m "Markly frontend for design (base $SRC_SHA)"
echo "Готово: $DEST  (база $SRC_SHA)"
echo "Дизайнеру: cd $DEST && npm install && npm run design → http://localhost:3000/design"
