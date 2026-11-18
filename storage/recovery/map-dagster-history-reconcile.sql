-- Restore terminal Dagster history from a verified source bundle.
-- The caller supplies one temporary map_recovery_bundle(payload jsonb) row.
-- Source identifiers remain in the bundle. Destination sequences assign new IDs.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '120s';

DO $$
DECLARE
  bundle jsonb;
BEGIN
  SELECT payload INTO STRICT bundle FROM pg_temp.map_recovery_bundle;
  IF NOT pg_try_advisory_xact_lock(hashtextextended('ihv-map-dagster-history', 0)) THEN
    RAISE EXCEPTION 'Another history repair is active.';
  END IF;
  IF pg_is_in_recovery()
     OR current_database() IS DISTINCT FROM bundle #>> '{target,database}'
     OR (pg_control_system()).system_identifier IS DISTINCT FROM (bundle #>> '{target,system}')::bigint
     OR (pg_control_checkpoint()).timeline_id IS DISTINCT FROM (bundle #>> '{target,timeline}')::integer
     OR bundle #>> '{source,system}' IS DISTINCT FROM bundle #>> '{target,system}'
     OR bundle #>> '{source,recovery}' IS DISTINCT FROM 'true' THEN
    RAISE EXCEPTION 'The recovery bundle does not match the writer.';
  END IF;
  IF EXISTS (SELECT 1 FROM unnest(ARRAY['runs','run_tags','event_logs','asset_event_tags','asset_keys','job_ticks','snapshots']) AS keys(key) WHERE jsonb_typeof(bundle->key) IS DISTINCT FROM 'array') THEN
    RAISE EXCEPTION 'The bundle is missing a history table.';
  END IF;
END $$;

CREATE TEMP TABLE recovery_runs ON COMMIT DROP AS
SELECT r.* FROM pg_temp.map_recovery_bundle b,
LATERAL jsonb_populate_recordset(NULL::public.runs, b.payload->'runs') r;
CREATE TEMP TABLE recovery_tags ON COMMIT DROP AS
SELECT r.* FROM pg_temp.map_recovery_bundle b,
LATERAL jsonb_populate_recordset(NULL::public.run_tags, b.payload->'run_tags') r;
CREATE TEMP TABLE recovery_events ON COMMIT DROP AS
SELECT r.* FROM pg_temp.map_recovery_bundle b,
LATERAL jsonb_populate_recordset(NULL::public.event_logs, b.payload->'event_logs') r;
CREATE TEMP TABLE recovery_event_tags ON COMMIT DROP AS
SELECT r.* FROM pg_temp.map_recovery_bundle b,
LATERAL jsonb_populate_recordset(NULL::public.asset_event_tags, b.payload->'asset_event_tags') r;
CREATE TEMP TABLE recovery_assets ON COMMIT DROP AS
SELECT r.* FROM pg_temp.map_recovery_bundle b,
LATERAL jsonb_populate_recordset(NULL::public.asset_keys, b.payload->'asset_keys') r;
CREATE TEMP TABLE recovery_ticks ON COMMIT DROP AS
SELECT r.* FROM pg_temp.map_recovery_bundle b,
LATERAL jsonb_populate_recordset(NULL::public.job_ticks, b.payload->'job_ticks') r;
CREATE TEMP TABLE recovery_snapshots ON COMMIT DROP AS
SELECT r.* FROM pg_temp.map_recovery_bundle b,
LATERAL jsonb_populate_recordset(NULL::public.snapshots, b.payload->'snapshots') r;
CREATE TEMP TABLE recovery_event_map (
  old_id bigint PRIMARY KEY,
  new_id bigint NOT NULL,
  was_inserted boolean NOT NULL
) ON COMMIT DROP;
CREATE TEMP TABLE recovery_occurrences (
  digest bytea PRIMARY KEY,
  content jsonb NOT NULL,
  seen integer NOT NULL
) ON COMMIT DROP;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM recovery_runs WHERE status IS NULL OR status NOT IN ('SUCCESS', 'FAILURE', 'CANCELED')) THEN
    RAISE EXCEPTION 'The bundle contains a nonterminal run.';
  END IF;
  IF EXISTS (SELECT run_id FROM recovery_runs GROUP BY run_id HAVING count(*) <> 1)
     OR EXISTS (SELECT id FROM recovery_events GROUP BY id HAVING count(*) <> 1)
     OR EXISTS (SELECT run_id, key FROM recovery_tags GROUP BY run_id, key HAVING count(*) <> 1)
     OR EXISTS (SELECT job_origin_id, selector_id, timestamp FROM recovery_ticks
                GROUP BY job_origin_id, selector_id, timestamp HAVING count(*) <> 1) THEN
    RAISE EXCEPTION 'The bundle contains duplicate identities.';
  END IF;
  IF EXISTS (SELECT 1 FROM recovery_ticks WHERE status IS NULL OR status NOT IN ('SUCCESS', 'FAILURE', 'SKIPPED')) THEN
    RAISE EXCEPTION 'The bundle contains a nonterminal schedule tick.';
  END IF;
  IF EXISTS (SELECT 1 FROM recovery_events WHERE dagster_event_type LIKE 'ASSET_CHECK%') THEN
    RAISE EXCEPTION 'Asset-check history needs a separate recovery plan.';
  END IF;
  IF EXISTS (
    SELECT 1 FROM recovery_snapshots s JOIN public.snapshots d USING (snapshot_id)
    WHERE s.snapshot_body IS DISTINCT FROM d.snapshot_body
       OR s.snapshot_type IS DISTINCT FROM d.snapshot_type
  ) THEN
    RAISE EXCEPTION 'An immutable snapshot has conflicting content.';
  END IF;
END $$;

INSERT INTO public.snapshots(snapshot_id, snapshot_body, snapshot_type)
SELECT snapshot_id, snapshot_body, snapshot_type FROM recovery_snapshots
ON CONFLICT (snapshot_id) DO NOTHING;

CREATE TEMP TABLE recovery_added_runs ON COMMIT DROP AS
WITH inserted AS (INSERT INTO public.runs(
  run_id, snapshot_id, pipeline_name, mode, status, run_body, partition,
  partition_set, create_timestamp, update_timestamp, start_time, end_time
)
SELECT run_id, snapshot_id, pipeline_name, mode, status, run_body, partition,
       partition_set, create_timestamp, update_timestamp, start_time, end_time
FROM recovery_runs
ON CONFLICT (run_id) DO NOTHING RETURNING run_id) SELECT run_id FROM inserted;

INSERT INTO public.run_tags(run_id, key, value)
SELECT s.run_id, s.key, s.value FROM recovery_tags s
JOIN recovery_added_runs a ON a.run_id=s.run_id
WHERE NOT EXISTS (SELECT 1 FROM public.run_tags d WHERE d.run_id=s.run_id AND d.key=s.key);

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM recovery_events e
    WHERE NOT EXISTS (SELECT 1 FROM public.runs r WHERE r.run_id=e.run_id)
  ) OR EXISTS (
    SELECT 1 FROM recovery_runs r WHERE r.snapshot_id IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM public.snapshots s WHERE s.snapshot_id=r.snapshot_id)
  ) THEN
    RAISE EXCEPTION 'A history dependency is missing.';
  END IF;
END $$;

-- Hash destination candidates once. Keep deduplication off the large live table.
CREATE TEMP TABLE recovery_destination_events ON COMMIT DROP AS
WITH candidates AS MATERIALIZED (
  SELECT e.id, (to_jsonb(e)-'id') || jsonb_build_object('event',e.event::jsonb) AS content
  FROM (SELECT DISTINCT run_id FROM recovery_events) r
  CROSS JOIN LATERAL (
    SELECT e.* FROM public.event_logs e WHERE e.run_id=r.run_id OFFSET 0
  ) e
)
SELECT id,sha256(convert_to(content::text,'UTF8')) AS digest,content FROM candidates;
CREATE UNIQUE INDEX recovery_destination_id ON recovery_destination_events(id);
CREATE INDEX recovery_destination_digest ON recovery_destination_events(digest,id);
ANALYZE recovery_destination_events;

CREATE OR REPLACE FUNCTION pg_temp.remap_recovery_pointers(value jsonb)
RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE
  result jsonb;
  entry record;
  replacement bigint;
BEGIN
  IF jsonb_typeof(value)='object' THEN
    result := '{}'::jsonb;
    FOR entry IN SELECT key, val FROM jsonb_each(value) AS t(key,val) LOOP
      IF starts_with(entry.key,'dagster/input_event_pointer/')
         AND entry.val #>> '{}' <> 'NULL' THEN
        SELECT new_id INTO STRICT replacement FROM pg_temp.recovery_event_map
        WHERE old_id=(entry.val #>> '{}')::bigint;
        result := result || jsonb_build_object(entry.key, replacement::text);
      ELSE
        result := result || jsonb_build_object(entry.key, pg_temp.remap_recovery_pointers(entry.val));
      END IF;
    END LOOP;
    RETURN result;
  ELSIF jsonb_typeof(value)='array' THEN
    result := '[]'::jsonb;
    FOR entry IN SELECT val FROM jsonb_array_elements(value) AS t(val) LOOP
      result := result || jsonb_build_array(pg_temp.remap_recovery_pointers(entry.val));
    END LOOP;
    RETURN result;
  END IF;
  RETURN value;
END $$;

DO $$
DECLARE
  source_event public.event_logs%ROWTYPE;
  rewritten jsonb;
  identity jsonb;
  identity_hash bytea;
  occurrence integer;
  destination_id bigint;
  inserted_event boolean;
BEGIN
  FOR source_event IN SELECT * FROM recovery_events ORDER BY id LOOP
    rewritten := source_event.event::jsonb;
    IF position('dagster/input_event_pointer/' IN source_event.event)>0 THEN
      rewritten := pg_temp.remap_recovery_pointers(rewritten);
    END IF;
    identity := (to_jsonb(source_event)-'id') || jsonb_build_object('event',rewritten);
    identity_hash := sha256(convert_to(identity::text,'UTF8'));
    INSERT INTO recovery_occurrences(digest,content,seen) VALUES (identity_hash,identity,1)
    ON CONFLICT(digest) DO UPDATE SET seen=recovery_occurrences.seen+1
    WHERE recovery_occurrences.content=EXCLUDED.content
    RETURNING seen INTO occurrence;
    IF occurrence IS NULL THEN
      RAISE EXCEPTION 'Event identity hashing found conflicting content.';
    END IF;
    SELECT e.id INTO destination_id FROM recovery_destination_events e
    WHERE e.digest=identity_hash AND e.content=identity
    ORDER BY e.id OFFSET (occurrence-1) LIMIT 1;
    inserted_event := destination_id IS NULL;
    IF inserted_event THEN
      INSERT INTO public.event_logs(run_id,event,dagster_event_type,timestamp,step_key,asset_key,partition)
      VALUES (source_event.run_id,rewritten::text,source_event.dagster_event_type,
              source_event.timestamp,source_event.step_key,source_event.asset_key,source_event.partition)
      RETURNING id INTO destination_id;
      INSERT INTO recovery_destination_events VALUES (destination_id,identity_hash,identity);
    END IF;
    INSERT INTO recovery_event_map VALUES (source_event.id,destination_id,inserted_event);
  END LOOP;
END $$;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM (SELECT DISTINCT run_id FROM recovery_events) r
    CROSS JOIN LATERAL (
      SELECT e.* FROM public.event_logs e WHERE e.run_id=r.run_id OFFSET 0
    ) e
    LEFT JOIN recovery_destination_events d ON d.id=e.id
    WHERE d.content IS DISTINCT FROM
          ((to_jsonb(e)-'id') || jsonb_build_object('event',e.event::jsonb))
  ) OR EXISTS (
    SELECT 1 FROM recovery_destination_events d
    LEFT JOIN public.event_logs e ON e.id=d.id WHERE e.id IS NULL
  ) THEN
    RAISE EXCEPTION 'Live events changed during history repair.';
  END IF;
  IF EXISTS (
    SELECT 1 FROM recovery_event_tags s LEFT JOIN recovery_event_map m ON m.old_id=s.event_id
    WHERE m.new_id IS NULL
  ) THEN
    RAISE EXCEPTION 'An asset event tag has no event mapping.';
  END IF;
  IF EXISTS (SELECT 1 FROM recovery_event_tags s WHERE starts_with(s.key,'dagster/input_event_pointer/') AND (s.value IS NULL OR (s.value<>'NULL' AND NOT EXISTS (SELECT 1 FROM recovery_event_map m WHERE m.old_id=s.value::bigint)))) THEN
    RAISE EXCEPTION 'An asset tag has no pointer mapping.';
  END IF;
END $$;

INSERT INTO public.asset_event_tags(event_id,asset_key,key,value,event_timestamp)
SELECT m.new_id,s.asset_key,s.key,
       CASE WHEN starts_with(s.key,'dagster/input_event_pointer/') AND s.value<>'NULL'
            THEN (SELECT new_id::text FROM recovery_event_map WHERE old_id=s.value::bigint)
            ELSE s.value END,
       s.event_timestamp
FROM recovery_event_tags s JOIN recovery_event_map m ON m.old_id=s.event_id
WHERE m.was_inserted AND NOT EXISTS (
  SELECT 1 FROM public.asset_event_tags d WHERE d.event_id=m.new_id AND d.key=s.key
);

DO $$
DECLARE
  source_asset public.asset_keys%ROWTYPE;
  materialization jsonb;
  mapped_id bigint;
BEGIN
  FOR source_asset IN SELECT * FROM recovery_assets LOOP
    IF source_asset.last_materialization IS NOT NULL THEN
      materialization := source_asset.last_materialization::jsonb;
      SELECT new_id INTO STRICT mapped_id FROM recovery_event_map
      WHERE old_id=(materialization->>'storage_id')::bigint;
      IF position('dagster/input_event_pointer/' IN materialization::text)>0 THEN
        materialization := pg_temp.remap_recovery_pointers(materialization);
      END IF;
      materialization := jsonb_set(materialization,'{storage_id}',to_jsonb(mapped_id));
    ELSE
      materialization := NULL;
    END IF;
    UPDATE public.asset_keys d SET
      last_materialization=CASE
        WHEN (materialization #>> '{event_log_entry,timestamp}')::double precision
             > COALESCE((d.last_materialization::jsonb #>> '{event_log_entry,timestamp}')::double precision,'-Infinity')
         AND (materialization #>> '{event_log_entry,timestamp}')::double precision
             > COALESCE(EXTRACT(EPOCH FROM d.wipe_timestamp)::double precision,'-Infinity'::double precision)
        THEN materialization::text ELSE d.last_materialization END,
      last_run_id=CASE WHEN source_asset.last_materialization_timestamp IS NOT NULL
                        AND (d.wipe_timestamp IS NULL
                             OR source_asset.last_materialization_timestamp>d.wipe_timestamp)
                        AND (source_asset.last_materialization_timestamp>d.last_materialization_timestamp
                             OR d.last_materialization_timestamp IS NULL)
                       THEN source_asset.last_run_id ELSE d.last_run_id END,
      last_materialization_timestamp=CASE
        WHEN d.wipe_timestamp IS NULL
          OR source_asset.last_materialization_timestamp>d.wipe_timestamp
        THEN GREATEST(d.last_materialization_timestamp,source_asset.last_materialization_timestamp)
        ELSE d.last_materialization_timestamp END,
      cached_status_data=NULL
    WHERE d.asset_key=source_asset.asset_key;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'A historical asset is missing from the writer.';
    END IF;
  END LOOP;
END $$;

INSERT INTO public.job_ticks(job_origin_id,selector_id,status,type,timestamp,tick_body,create_timestamp,update_timestamp)
SELECT s.job_origin_id,s.selector_id,s.status,s.type,s.timestamp,s.tick_body,s.create_timestamp,s.update_timestamp
FROM recovery_ticks s
WHERE NOT EXISTS (
  SELECT 1 FROM public.job_ticks d WHERE d.job_origin_id=s.job_origin_id
  AND d.selector_id IS NOT DISTINCT FROM s.selector_id AND d.timestamp=s.timestamp
);

SELECT 'MAP_RECOVERY_MAP ' || jsonb_build_object(
  'events',(SELECT jsonb_agg(to_jsonb(m) ORDER BY old_id) FROM recovery_event_map m),
  'added_runs',(SELECT COALESCE(jsonb_agg(run_id),'[]'::jsonb) FROM recovery_added_runs)
)::text AS durable_readback_mapping;

SELECT jsonb_build_object(
  'source_runs',(SELECT count(*) FROM recovery_runs),
  'mapped_events',(SELECT count(*) FROM recovery_event_map),
  'all_source_runs_present',NOT EXISTS (
    SELECT 1 FROM recovery_runs s WHERE NOT EXISTS (SELECT 1 FROM public.runs d WHERE d.run_id=s.run_id)
  )
);
COMMIT;
