#!/bin/zsh
# Start the radar locally: API on :8000 and web panel on :3000.
# Stop both with Ctrl+C. Usage: scripts/run_radar.sh
set -euo pipefail

ROOT="${0:A:h:h}"
cd "$ROOT"

source .venv/bin/activate
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null || true' EXIT INT TERM

cd web
if [[ ! -d node_modules ]]; then npm install; fi
npm run build
echo "Radar en http://localhost:3000"
npm run start -- --port 3000
