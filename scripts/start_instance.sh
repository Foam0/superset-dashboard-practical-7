#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
STATE="$ROOT/.runtime"
umask 077
mkdir -p "$STATE"
chmod 700 "$STATE"
export SUPERSET_CONFIG_PATH="$ROOT/superset_config.py" SUPERSET_HOME="$STATE"
export FLASK_APP=superset
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
PYTHON="$ROOT/.venv/bin/python"
[[ -x "$PYTHON" ]] || { echo 'Сначала установите runtime-requirements.txt в .venv' >&2; exit 1; }
exec 9>"$STATE/setup.lock"
flock -n 9 || { echo 'Другой запуск настройки уже выполняется' >&2; exit 1; }
"$PYTHON" "$ROOT/scripts/bootstrap_instance.py" --prepare-only
if [[ ! -f "$STATE/migrated-6.0.0" ]]; then
    "$ROOT/.venv/bin/superset" db upgrade >"$STATE/migration.log" 2>&1
    "$ROOT/.venv/bin/superset" init >"$STATE/init.log" 2>&1
    touch "$STATE/migrated-6.0.0"
fi
"$PYTHON" "$ROOT/scripts/bootstrap_instance.py" >"$STATE/bootstrap.log" 2>&1
if [[ -f "$STATE/gunicorn.pid" ]] && kill -0 "$(cat "$STATE/gunicorn.pid")" 2>/dev/null; then
    echo 'Superset team27 уже работает'
else
    cd "$ROOT"
    nice -n 10 "$ROOT/.venv/bin/gunicorn" --daemon \
        --pid "$STATE/gunicorn.pid" --bind 127.0.0.1:18089 \
        --workers 1 --threads 2 --timeout 120 \
        --access-logfile "$STATE/access.log" --error-logfile "$STATE/error.log" \
        'superset.app:create_app()' 9>&-
fi
for attempt in $(seq 1 60); do
    if curl -fsS --max-time 2 http://127.0.0.1:18089/health >/dev/null 2>&1; then
        echo 'PASS: Superset team27, 127.0.0.1:18089'
        exit 0
    fi
    sleep 1
done
echo 'Superset не запустился; проверьте .runtime/error.log' >&2
exit 1
