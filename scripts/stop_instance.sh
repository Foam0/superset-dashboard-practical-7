#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
PIDFILE="$ROOT/.runtime/gunicorn.pid"
if [[ ! -f "$PIDFILE" ]]; then
    echo 'Superset team27 не запущен'
    exit 0
fi
pid=$(cat "$PIDFILE")
[[ "$pid" =~ ^[0-9]+$ ]]
if kill -0 "$pid" 2>/dev/null; then
    [[ "$(readlink "/proc/$pid/cwd")" == "$ROOT" ]] || { echo 'PID принадлежит другому каталогу; остановка отменена' >&2; exit 1; }
    kill -TERM "$pid"
    for attempt in $(seq 1 30); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 1
    done
fi
echo 'Superset team27 остановлен'
