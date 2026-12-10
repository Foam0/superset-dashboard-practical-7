#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
python3 scripts/install_runtime.py
bash scripts/check_data.sh
bash scripts/start_instance.sh
bash scripts/create_dashboard.sh --url http://127.0.0.1:18089 --credentials "$ROOT/.runtime/credentials.json"
export SUPERSET_CONFIG_PATH="$ROOT/superset_config.py" SUPERSET_HOME="$ROOT/.runtime" FLASK_APP=superset
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
"$ROOT/.venv/bin/python" scripts/bootstrap_instance.py --grant-view >"$ROOT/.runtime/grant-view.log" 2>&1
printf '%s\n' 'Дашборд: http://127.0.0.1:18089/superset/dashboard/user27-nyc-taxi/'
