#!/bin/bash
# Starts the demo on this Mac: ./start.sh, then open http://127.0.0.1:8000. Ctrl+C stops it.
set -euo pipefail
cd "$(dirname "$0")"

# Starting twice would stop the database of the demo that is already running
if curl -fs -m 5 http://127.0.0.1:8000/openapi.json 2>/dev/null | grep -q "EvalAudit replay demo"; then
  echo "The demo is already running. Open http://127.0.0.1:8000"
  exit 0
elif lsof -nP -iTCP:8000 -sTCP:LISTEN >/dev/null; then
  echo "Another program is using port 8000. Stop it, then try again."
  exit 1
fi

[ -x .tools/postgres/bin/postgres ] && [ -d frontend/node_modules ] || ./setup.sh
./database.sh start
trap './database.sh stop' EXIT                # the database stops together with the demo
.venv/bin/python -m backend.load_runs         # saved runs -> PostgreSQL
(cd frontend && PATH="$PWD/../.tools/node/bin:$PATH" npm run build --silent)
echo "Open http://127.0.0.1:8000"
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
