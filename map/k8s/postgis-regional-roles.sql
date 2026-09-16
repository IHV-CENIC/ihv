\set ON_ERROR_STOP on
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '10s';
SELECT set_config('ihv.expected_system_identifier', :'expected_system_identifier', true);
DO $bootstrap$
DECLARE
    role_name text;
    role_record record;
    ownership_note constant text := 'IHV Map regional replication bootstrap v1';
BEGIN
    IF pg_is_in_recovery() OR
       (SELECT system_identifier::text FROM pg_control_system()) <>
       current_setting('ihv.expected_system_identifier') THEN
        RAISE EXCEPTION 'Source database identity or writer state does not match';
    END IF;
    PERFORM pg_advisory_xact_lock(734198265);
    FOREACH role_name IN ARRAY ARRAY['postgres', 'streaming_replica'] LOOP
        SELECT * INTO role_record FROM pg_authid WHERE rolname = role_name;
        IF FOUND THEN
            IF shobj_description(role_record.oid, 'pg_authid') IS DISTINCT FROM ownership_note
               OR NOT role_record.rolcanlogin
               OR role_record.rolpassword IS NOT NULL
               OR role_record.rolsuper IS DISTINCT FROM (role_name = 'postgres')
               OR role_record.rolreplication IS DISTINCT FROM (role_name = 'streaming_replica')
               OR role_record.rolcreatedb OR role_record.rolcreaterole
               OR role_record.rolbypassrls
               OR role_record.rolconnlimit <> -1
               OR role_record.rolvaliduntil IS NOT NULL
               OR EXISTS (SELECT 1 FROM pg_db_role_setting WHERE setrole = role_record.oid)
               OR EXISTS (SELECT 1 FROM pg_auth_members
                          WHERE member = role_record.oid OR roleid = role_record.oid) THEN
                RAISE EXCEPTION 'Existing role % does not match the owned role contract', role_name;
            END IF;
        ELSE
            EXECUTE format(
                'CREATE ROLE %I LOGIN %s %s NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD NULL',
                role_name,
                CASE WHEN role_name = 'postgres' THEN 'SUPERUSER' ELSE 'NOSUPERUSER' END,
                CASE WHEN role_name = 'streaming_replica' THEN 'REPLICATION' ELSE 'NOREPLICATION' END
            );
            EXECUTE format('COMMENT ON ROLE %I IS %L', role_name, ownership_note);
        END IF;
    END LOOP;
END
$bootstrap$;
COMMIT;
