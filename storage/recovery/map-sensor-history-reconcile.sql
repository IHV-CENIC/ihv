-- Restore verified missing archive rows without changing current sensor records.
-- The caller supplies one temporary map_sensor_recovery_bundle(payload jsonb) row.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '120s';

DO $$
DECLARE
  bundle jsonb;
BEGIN
  SELECT payload INTO STRICT bundle FROM pg_temp.map_sensor_recovery_bundle;
  IF NOT pg_try_advisory_xact_lock(hashtextextended('ihv-map-sensor-history', 0)) THEN
    RAISE EXCEPTION 'Another archive repair is active.';
  END IF;
  IF pg_is_in_recovery()
     OR current_database() IS DISTINCT FROM bundle #>> '{target,database}'
     OR (pg_control_system()).system_identifier IS DISTINCT FROM (bundle #>> '{target,system}')::bigint
     OR (pg_control_checkpoint()).timeline_id IS DISTINCT FROM (bundle #>> '{target,timeline}')::integer
     OR bundle #>> '{source,system}' IS DISTINCT FROM bundle #>> '{target,system}'
     OR bundle #>> '{source,recovery}' IS DISTINCT FROM 'true' THEN
    RAISE EXCEPTION 'The archive bundle does not match the writer.';
  END IF;
  IF jsonb_typeof(bundle->'events') IS DISTINCT FROM 'array'
     OR jsonb_typeof(bundle->'uplinks') IS DISTINCT FROM 'array' THEN
    RAISE EXCEPTION 'The bundle is missing an archive table.';
  END IF;
END $$;

CREATE TEMP TABLE recovery_sensor_events ON COMMIT DROP AS
SELECT r.* FROM pg_temp.map_sensor_recovery_bundle b,
LATERAL jsonb_populate_recordset(NULL::chirpstack.events, b.payload->'events') r;
CREATE TEMP TABLE recovery_sensor_uplinks ON COMMIT DROP AS
SELECT r.* FROM pg_temp.map_sensor_recovery_bundle b,
LATERAL jsonb_populate_recordset(NULL::chirpstack.uplinks, b.payload->'uplinks') r;

DO $$
BEGIN
  IF EXISTS (SELECT event_id FROM recovery_sensor_events GROUP BY event_id HAVING count(*) <> 1)
     OR EXISTS (SELECT deduplication_id FROM recovery_sensor_uplinks
                GROUP BY deduplication_id HAVING count(*) <> 1) THEN
    RAISE EXCEPTION 'The archive bundle contains duplicate identities.';
  END IF;
END $$;

INSERT INTO chirpstack.events SELECT * FROM recovery_sensor_events
ON CONFLICT (event_id) DO NOTHING;
INSERT INTO chirpstack.uplinks SELECT * FROM recovery_sensor_uplinks
ON CONFLICT (deduplication_id) DO NOTHING;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM recovery_sensor_events s JOIN chirpstack.events d USING (event_id)
    WHERE to_jsonb(s) IS DISTINCT FROM to_jsonb(d)
  ) OR EXISTS (
    SELECT 1 FROM recovery_sensor_uplinks s JOIN chirpstack.uplinks d USING (deduplication_id)
    WHERE to_jsonb(s) IS DISTINCT FROM to_jsonb(d)
  ) THEN
    RAISE EXCEPTION 'A retained archive row conflicts with the writer.';
  END IF;
END $$;

SELECT jsonb_build_object(
  'source_events', (SELECT count(*) FROM recovery_sensor_events),
  'source_uplinks', (SELECT count(*) FROM recovery_sensor_uplinks),
  'archive_rows_present', NOT EXISTS (
    SELECT 1 FROM recovery_sensor_events s LEFT JOIN chirpstack.events d USING (event_id)
    WHERE d.event_id IS NULL
  ) AND NOT EXISTS (
    SELECT 1 FROM recovery_sensor_uplinks s LEFT JOIN chirpstack.uplinks d USING (deduplication_id)
    WHERE d.deduplication_id IS NULL
  )
) AS archive_recovery_summary;
COMMIT;
