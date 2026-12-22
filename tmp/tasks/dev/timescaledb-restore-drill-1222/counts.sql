-- Row counts for the TimescaleDB restore drill. Run with psql -v cutoff='<timestamptz>'.
-- bridge_points takes inserts only (ON CONFLICT DO NOTHING), so a live count under the
-- restored count for the same window means lost rows. A live count over it means rows that
-- arrived after the replay end, for example a bridge repair of an older hour.
\pset format unaligned
\pset fieldsep '|'
SELECT 'device_telemetry' AS t, count(*), min(time), max(time) FROM telemetry.device_telemetry;
SELECT 'bridge_points' AS t, organization, bucket,
       CASE WHEN time >= :'cutoff'::timestamptz - interval '2 days' AND time < :'cutoff'::timestamptz
            THEN date_trunc('hour', time) END AS hour,
       count(*) FILTER (WHERE time < :'cutoff'::timestamptz) AS before_cutoff,
       count(*) AS all_rows,
       max(time) AS newest
FROM telemetry.bridge_points
GROUP BY 2, 3, 4
ORDER BY 2, 3, 4 NULLS FIRST;
SELECT 'bridge_targets' AS t, organization, bucket, watermark FROM telemetry.bridge_targets ORDER BY 2, 3;
SELECT 'bridge_state' AS t, bucket, direction, watermark FROM telemetry.bridge_state ORDER BY 2;
SELECT 'bridge_repairs' AS t, count(*), max(last_attempt) FROM telemetry.bridge_repairs;
SELECT 'bridge_target_repairs' AS t, count(*) FROM telemetry.bridge_target_repairs;
