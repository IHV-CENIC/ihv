-- PostgreSQL 15 has no per-membership inherit_option or set_option columns.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '10s';
SELECT set_config('ihv.expected_system_identifier', :'expected_system_identifier', true);
DO $bootstrap$
DECLARE
    role_record record;
    ownership_note constant text := 'IHV CVAT CNPG metrics role v1';
BEGIN
    IF pg_is_in_recovery() OR
       (SELECT system_identifier::text FROM pg_control_system()) <>
       current_setting('ihv.expected_system_identifier') THEN
        RAISE EXCEPTION 'Source database identity or writer state does not match';
    END IF;
    PERFORM pg_advisory_xact_lock(734198265);
    SELECT * INTO role_record FROM pg_authid WHERE rolname = 'cnpg_metrics_exporter';
    IF FOUND THEN
        IF shobj_description(role_record.oid, 'pg_authid') IS DISTINCT FROM ownership_note
           OR NOT role_record.rolcanlogin OR NOT role_record.rolinherit
           OR role_record.rolpassword IS NOT NULL OR role_record.rolsuper
           OR role_record.rolreplication OR role_record.rolcreatedb
           OR role_record.rolcreaterole OR role_record.rolbypassrls
           OR role_record.rolconnlimit <> -1 OR role_record.rolvaliduntil IS NOT NULL
           OR EXISTS (SELECT 1 FROM pg_db_role_setting WHERE setrole = role_record.oid)
           OR (SELECT count(*) FROM pg_auth_members
               WHERE member = role_record.oid AND roleid = 'pg_monitor'::regrole
                 AND NOT admin_option) <> 1
           OR (SELECT count(*) FROM pg_auth_members
               WHERE member = role_record.oid OR roleid = role_record.oid) <> 1 THEN
            RAISE EXCEPTION 'Existing metrics role does not match the owned role contract';
        END IF;
    ELSE
        CREATE ROLE cnpg_metrics_exporter LOGIN INHERIT NOSUPERUSER NOCREATEDB
            NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD NULL;
        GRANT pg_monitor TO cnpg_metrics_exporter;
        COMMENT ON ROLE cnpg_metrics_exporter IS 'IHV CVAT CNPG metrics role v1';
    END IF;
END
$bootstrap$;
COMMIT;
