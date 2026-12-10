SELECT
    t.pickup_day,
    t.pickup_zone_id,
    t.passenger_count,
    t.trip_distance,
    t.amount_cents,
    t.amount_cents::numeric / 100 AS revenue,
    t.vendor_id,
    t.pickup_at,
    t.dropoff_at,
    coalesce(z.borough, 'Unknown') AS borough,
    coalesce(z.zone, 'Unknown') AS zone
FROM team27.team27_taxi t
LEFT JOIN public.taxi_zones z ON t.pickup_zone_id = z.location_id
