#!/bin/bash
# Starts the demo on this Mac: ./start.sh, then open http://127.0.0.1:8000. Ctrl+C stops it.
set -euo pipefail
cd "$(dirname "$0")"

[ -x .tools/postgres/bin/postgres ] && [ -d frontend/node_modules ] || ./setup.sh
./database.sh start
trap './database.sh stop' EXIT                # the database stops together with the demo
.venv/bin/python -m backend.load_runs         # saved runs -> PostgreSQL
(cd frontend && PATH="$PWD/../.tools/node/bin:$PATH" npm run build --silent)
echo "Open http://127.0.0.1:8000"
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
