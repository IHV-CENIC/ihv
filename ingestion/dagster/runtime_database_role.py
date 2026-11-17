"""Initialize a password-backed Dagster role without server administrator privileges.

This operator-only initializer runs inside Kubernetes. It preserves an existing runtime
password and transfers only Dagster storage and map catalog objects to the runtime role.
Authentication tables and field-capture records are outside its grants.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import sys
from typing import Any

from kubernetes import client, config
import psycopg2
from psycopg2 import sql


ROLE = "ihv_dagster_runtime"
SECRET = "map-dagster-runtime-credentials"
# Existing Dagster tables can need additive migrations. Keep their ownership separate from
# extension, authentication, and field-capture objects in the shared application database.
DAGSTER_TABLES = frozenset(
    """
alembic_version asset_check_executions asset_daemon_asset_evaluations asset_event_tags
asset_keys bulk_actions concurrency_limits concurrency_slots daemon_heartbeats
dynamic_partitions
event_logs instance_info instigators job_ticks jobs kvs pending_steps run_tags runs
secondary_indexes snapshots
""".split()
)


MEDIA_QUEUE_ACCESS_SQL = """
DO $guard$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ihv_media_queue_aggregate') THEN
        CREATE ROLE ihv_media_queue_aggregate NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
            NOREPLICATION NOBYPASSRLS NOINHERIT;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ihv_media_queue_aggregate'
               AND (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole
                    OR rolreplication OR rolbypassrls))
       OR EXISTS (SELECT 1 FROM pg_auth_members
                  WHERE member = 'ihv_media_queue_aggregate'::regrole)
       OR pg_has_role('ihv_dagster_runtime', 'ihv_media_queue_aggregate', 'MEMBER') THEN
        RAISE EXCEPTION 'The queue aggregate owner has unsafe privileges';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'ihv_runtime_api'
               AND nspowner <> 'ihv_media_queue_aggregate'::regrole)
       OR EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                  WHERE n.nspname = 'ihv_runtime_api' AND p.proname = 'media_queue_counts'
                    AND p.proowner <> 'ihv_media_queue_aggregate'::regrole) THEN
        RAISE EXCEPTION 'The queue aggregate schema or function has a different owner';
    END IF;
END;
$guard$;
CREATE SCHEMA IF NOT EXISTS ihv_runtime_api AUTHORIZATION ihv_media_queue_aggregate;
REVOKE ALL ON SCHEMA ihv_runtime_api FROM PUBLIC, ihv_dagster_runtime;
GRANT USAGE ON SCHEMA gis TO ihv_media_queue_aggregate;
GRANT SELECT (media_id, status) ON gis.field_capture_media_jobs TO ihv_media_queue_aggregate;
GRANT SELECT (media_id, media_kind) ON gis.field_capture_media TO ihv_media_queue_aggregate;
CREATE OR REPLACE FUNCTION ihv_runtime_api.media_queue_counts()
RETURNS TABLE(worker_jobs bigint, stt_jobs bigint)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $counts$
    SELECT COUNT(*) FILTER (WHERE job.status IN ('queued', 'running')),
           COUNT(*) FILTER (WHERE job.status IN ('queued', 'running')
                             AND media.media_kind IN ('audio', 'video'))
    FROM gis.field_capture_media_jobs AS job
    JOIN gis.field_capture_media AS media ON media.media_id = job.media_id
$counts$;
ALTER FUNCTION ihv_runtime_api.media_queue_counts() OWNER TO ihv_media_queue_aggregate;
REVOKE ALL ON FUNCTION ihv_runtime_api.media_queue_counts() FROM PUBLIC;
GRANT USAGE ON SCHEMA ihv_runtime_api TO ihv_dagster_runtime;
GRANT EXECUTE ON FUNCTION ihv_runtime_api.media_queue_counts() TO ihv_dagster_runtime;
"""


def configure_media_queue_access(connection: Any) -> None:
    """Expose two pending-work counts without access to private backing rows.

    Args:
        connection: Operator transaction that can create the separate aggregate owner.

    Raises:
        psycopg2.Error: The installer owns a different schema or has an unsafe role.
    """
    with connection.cursor() as cursor:
        cursor.execute(MEDIA_QUEUE_ACCESS_SQL)


def runtime_secret_data(existing: dict[str, str], database: str) -> dict[str, str]:
    """Preserve complete runtime credentials or fill missing fields with safe defaults.

    Args:
        existing: Base64 Secret data from the existing operator-owned target.
        database: Database used by the configured application.

    Returns:
        Complete base64 data for the dedicated runtime identity.

    Raises:
        ValueError: Existing identity or database fields belong to another target.
    """
    data = dict(existing)
    for key, expected in {"POSTGRES_USER": ROLE, "POSTGRES_DB": database}.items():
        if key in data and base64.b64decode(data[key]).decode() != expected:
            raise ValueError("Existing runtime Secret identity does not match.")
        data[key] = base64.b64encode(expected.encode()).decode()
    if not data.get("POSTGRES_PASSWORD"):
        data["POSTGRES_PASSWORD"] = base64.b64encode(
            secrets.token_urlsafe(48).encode()
        ).decode()
    return data


def configure_role(connection: Any, password: str) -> int:
    """Grant runtime database work while excluding cluster and account administration.

    Args:
        connection: Administrator connection to the existing application database.
        password: Runtime password already retained in the scoped Kubernetes Secret.

    Returns:
        Number of existing application tables assigned to the runtime role.
    """
    role = sql.Identifier(ROLE)
    with connection.cursor() as cursor:
        cursor.execute("select 1 from pg_roles where rolname=%s", (ROLE,))
        if cursor.fetchone() is None:
            cursor.execute(sql.SQL("CREATE ROLE {} LOGIN").format(role))
        cursor.execute(
            "select parent.rolname from pg_auth_members m "
            "join pg_roles child on child.oid=m.member "
            "join pg_roles parent on parent.oid=m.roleid where child.rolname=%s",
            (ROLE,),
        )
        if any(name != "pgstac_ingest" for (name,) in cursor.fetchall()):
            raise ValueError("Runtime role has unexpected inherited privileges.")
        cursor.execute(
            sql.SQL(
                "ALTER ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                "NOREPLICATION NOBYPASSRLS PASSWORD {}"
            ).format(role, sql.Literal(password))
        )
        cursor.execute("select current_database()")
        database = cursor.fetchone()[0]
        cursor.execute(
            sql.SQL("GRANT CONNECT, CREATE, TEMPORARY ON DATABASE {} TO {}").format(
                sql.Identifier(database), role
            )
        )
        cursor.execute(sql.SQL("GRANT USAGE, CREATE ON SCHEMA public, gis TO {}").format(role))
        cursor.execute(sql.SQL("GRANT pgstac_ingest TO {}").format(role))
        cursor.execute(
            "select schemaname,tablename from pg_tables where schemaname in ('public','gis')"
        )
        tables = [
            (schema, name)
            for schema, name in cursor.fetchall()
            if (schema == "public" and name in DAGSTER_TABLES)
            or (schema == "gis" and name.startswith("map_catalog_"))
        ]
        for schema, name in tables:
            cursor.execute(
                sql.SQL("ALTER TABLE {}.{} OWNER TO {}").format(
                    sql.Identifier(schema), sql.Identifier(name), role
                )
            )
        cursor.execute(sql.SQL("GRANT USAGE ON SCHEMA chirpstack TO {}").format(role))
        cursor.execute(
            sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA chirpstack TO {}").format(role)
        )
        cursor.execute("select 1 from pg_roles where rolname='ihv_map_readonly'")
        if cursor.fetchone():
            cursor.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA gis "
                    "GRANT SELECT ON TABLES TO ihv_map_readonly"
                ).format(role)
            )
    configure_media_queue_access(connection)
    return len(tables)


def main() -> int:
    """Reconcile the named Secret and database role through the authorized operator Job."""
    config.load_incluster_config()
    api = client.CoreV1Api()
    namespace = os.environ["POD_NAMESPACE"]
    current = api.read_namespaced_secret(SECRET, namespace)
    metadata = current.metadata
    if metadata is None or not metadata.resource_version:
        raise ValueError("Runtime Secret metadata is incomplete.")
    existing = {
        key: value.decode("ascii") if isinstance(value, bytes) else value
        for key, value in (current.data or {}).items()
    }
    data = runtime_secret_data(existing, os.environ["POSTGRES_DB"])
    if data != existing:
        api.patch_namespaced_secret(
            SECRET,
            namespace,
            {"metadata": {"resourceVersion": metadata.resource_version}, "data": data},
        )
    password = base64.b64decode(data["POSTGRES_PASSWORD"]).decode()
    connection = psycopg2.connect(
        host=os.environ["POSTGRES_HOST"],
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        sslmode=os.environ.get("PGSSLMODE", "require"),
        connect_timeout=10,
    )
    try:
        with connection:
            count = configure_role(connection, password)
    finally:
        connection.close()
    print(
        json.dumps(
            {
                "role": ROLE,
                "runtime_secret": SECRET,
                "owned_application_tables": count,
                "superuser": False,
            }
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        # Database errors can contain rendered SQL. Never print a password-bearing statement.
        print(f"Dagster role initialization failed: {type(exc).__name__}", file=sys.stderr)
        raise SystemExit(1) from None
