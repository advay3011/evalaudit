#!/bin/bash
# Starts or stops the demo's own PostgreSQL. It only listens to this Mac: ./database.sh start | stop
set -euo pipefail
cd "$(dirname "$0")"
BIN="$PWD/.tools/postgres/bin"
DATA="$PWD/.data/postgres"
PORT=5433

case "${1:-}" in
  start)
    # The database has no password. That is only fine because it is on this Mac and holds test data
    [ -d "$DATA" ] || "$BIN/initdb" -D "$DATA" -U evalaudit --auth=trust --encoding=UTF8 --locale=C >/dev/null
    "$BIN/pg_ctl" -D "$DATA" status >/dev/null ||
      "$BIN/pg_ctl" -D "$DATA" -w -l "$PWD/.data/postgres.log" \
        -o "-p $PORT -c listen_addresses=127.0.0.1 -c unix_socket_directories=''" start >/dev/null
    "$BIN/psql" -h 127.0.0.1 -p $PORT -U evalaudit -d postgres -tAc \
      "SELECT 1 FROM pg_database WHERE datname = 'evalaudit'" | grep -q 1 ||
      "$BIN/createdb" -h 127.0.0.1 -p $PORT -U evalaudit evalaudit
    ;;
  stop) "$BIN/pg_ctl" -D "$DATA" -w stop >/dev/null ;;
  *) echo "Use: ./database.sh start | stop"; exit 1 ;;
esac
