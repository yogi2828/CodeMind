#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ ! -f "$ROOT_DIR/.env" ]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
  echo "Created .env from .env.example"
fi

cd "$ROOT_DIR/apps/api"
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
  .venv/bin/pip install -e ".[dev]"
fi

.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000 &
API_PID=$!

cd "$ROOT_DIR/apps/web"
if [ ! -d "node_modules" ]; then
  npm ci
fi
npm run dev &
WEB_PID=$!

trap "kill $API_PID $WEB_PID 2>/dev/null || true" EXIT
wait
