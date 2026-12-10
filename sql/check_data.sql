\set ON_ERROR_STOP on
\pset pager off
SELECT current_user, current_database();
SELECT count(*) AS trips, sum(amount_cents) AS amount_cents,
       sum(amount_cents)::numeric / 100 AS revenue,
       round(avg(trip_distance),6) AS average_distance,
       count(*) FILTER (WHERE pickup_day < DATE '2024-01-01'
                       OR pickup_day >= DATE '2024-02-01') AS outside_january
FROM team27.team27_taxi;

SELECT gp_segment_id, count(*) AS rows
FROM team27.team27_taxi GROUP BY gp_segment_id ORDER BY gp_segment_id;

SELECT vendor_id, count(*) AS trips, sum(amount_cents)::numeric / 100 AS revenue
FROM team27.team27_taxi GROUP BY vendor_id ORDER BY vendor_id;

SELECT coalesce(z.borough,'Unknown') AS borough, count(*) AS trips,
       sum(t.amount_cents)::numeric / 100 AS revenue
FROM team27.team27_taxi t
LEFT JOIN public.taxi_zones z ON t.pickup_zone_id=z.location_id
GROUP BY coalesce(z.borough,'Unknown') ORDER BY revenue DESC;

SELECT * FROM team27.team27_daily ORDER BY pickup_day;
SELECT pg_total_relation_size('team27.team27_taxi'::regclass) AS taxi_bytes,
       pg_total_relation_size('team27.team27_daily'::regclass) AS daily_bytes;
SELECT count(*) AS unmatched_zones
FROM team27.team27_taxi t
LEFT JOIN public.taxi_zones z ON t.pickup_zone_id=z.location_id
WHERE z.location_id IS NULL;
