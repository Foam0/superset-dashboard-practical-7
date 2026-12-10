#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
set +u
source /usr/cloudberry-db/cloudberry-env.sh
set -u
export PGHOST=team-05-nn PGUSER=team27 PGDATABASE=idp PGCONNECT_TIMEOUT=15
export PGOPTIONS='-c statement_timeout=300000'
identity=$(psql -XAt -v ON_ERROR_STOP=1 -c 'SELECT current_user,current_database()')
[[ "$identity" == 'team27|idp' ]] || { echo 'Неверный пользователь или база' >&2; exit 1; }
mkdir -p "$ROOT/results"
psql -X -v ON_ERROR_STOP=1 -f "$ROOT/sql/check_data.sql" | tee "$ROOT/results/data-check.log"
python3 - "$ROOT/results/sql-baseline.json" <<'PY'
import csv, io, subprocess, json, sys, hashlib
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

def query(sql):
    result = subprocess.run(['psql', '-Xq', '-v', 'ON_ERROR_STOP=1', '-c',
        f'COPY ({sql}) TO STDOUT WITH (FORMAT CSV, HEADER TRUE)'],
        text=True, capture_output=True, check=True)
    return list(csv.DictReader(io.StringIO(result.stdout)))

row = query('SELECT count(*) AS trips, sum(amount_cents) AS cents, round(avg(trip_distance),6) AS distance FROM team27.team27_taxi')[0]
assert int(row['trips']) == 100000
assert int(row['cents']) == 300438042
assert Decimal(row['distance']) == Decimal('4.204318')
counts = {int(r['gp_segment_id']): int(r['rows']) for r in query('SELECT gp_segment_id, count(*) AS rows FROM team27.team27_taxi GROUP BY gp_segment_id')}
assert set(counts) == {0, 1}
assert sum(counts.values()) == 100000
assert max(counts.values()) / min(counts.values()) <= 2
row = query('SELECT sum(trip_count) AS trips, sum(revenue) AS revenue FROM team27.team27_daily')[0]
assert int(row['trips']) == 100000 and Decimal(row['revenue']) == Decimal('3004380.42')
metrics = 'count(*) AS trips, sum(amount_cents)::numeric/100 AS revenue, round(avg(trip_distance),6) AS average_distance'
source = Path('/srv/gpfdist/taxi_small.csv')
report = {
    'checked_at_utc': datetime.now(timezone.utc).isoformat(),
    'source_bytes': source.stat().st_size,
    'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
    'totals': query(f'SELECT {metrics} FROM team27.team27_taxi')[0],
    'vendors': query(f'SELECT vendor_id, {metrics} FROM team27.team27_taxi GROUP BY vendor_id ORDER BY vendor_id'),
    'boroughs': query("SELECT coalesce(z.borough,'Unknown') AS borough, count(*) AS trips, sum(t.amount_cents)::numeric/100 AS revenue FROM team27.team27_taxi t LEFT JOIN public.taxi_zones z ON t.pickup_zone_id=z.location_id GROUP BY coalesce(z.borough,'Unknown') ORDER BY revenue DESC"),
    'daily': query('SELECT pickup_day, trip_count AS trips, revenue, average_distance FROM team27.team27_daily ORDER BY pickup_day'),
    'distribution': counts,
    'sizes': query("SELECT pg_total_relation_size('team27.team27_taxi'::regclass) AS taxi_bytes, pg_total_relation_size('team27.team27_daily'::regclass) AS daily_bytes")[0],
    'status': 'PASS',
}
Path(sys.argv[1]).write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
print('PASS: данные, витрина и распределение по сегментам')
PY
