"""Query current or retained notification history through bounded read-only access."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
import json
import os
import re
import subprocess
import sys

AUDIT_SQL = """select jsonb_build_object(
    'deliveryId', payload ->> 'deliveryId',
    'deliveryStatus', payload ->> 'deliveryStatus',
    'smtpAcceptedAt', payload ->> 'smtpAcceptedAt',
    'notificationKind', payload ->> 'notificationKind',
    'namespace', payload ->> 'namespace',
    'resourceType', payload ->> 'resourceType',
    'resourceName', payload ->> 'resourceName',
    'subject', payload ->> 'subject',
    'sender', payload ->> 'sender',
    'recipient', payload ->> 'recipient',
    'observedAt', payload ->> 'observedAt',
    'preparedAt', payload ->> 'preparedAt',
    'recordedAt', received_at,
    'updatedAt', updated_at
)::text
from chirpstack.events
where event_type = 'alert_delivery'
  and received_at >= %(audit_since)s::timestamptz
order by received_at desc
limit %(audit_limit)s;
"""

SOURCES = {
    "archive": ("deployment/ihv-alert-audit", "SENSOR_INGESTION_POSTGRES"),
    "map-history": ("deployment/map-field-capture-api", "FIELD_CAPTURE_POSTGRES"),
}

REMOTE_PROGRAM = """import os
import sys
from map.postgres_runtime import postgres_settings_from_environment, open_postgres_connection

prefix, since, limit, sql = sys.argv[1:]
if os.environ.get('PGSSLMODE') != 'verify-full' or not os.environ.get('PGSSLROOTCERT'):
    raise RuntimeError('The audit query requires verified TLS and a CA path.')
settings = postgres_settings_from_environment(prefix, os.environ)
connection = open_postgres_connection(
    settings, application_name='ihv-audit-history-query', connect_timeout=5,
    statement_timeout_ms=20000, lock_timeout_ms=5000,
)
try:
    connection.set_session(readonly=True)
    with connection, connection.cursor() as cursor:
        if prefix == 'SENSOR_INGESTION_POSTGRES':
            cursor.execute('SHOW is_superuser')
            if cursor.fetchone()[0] != 'off':
                raise RuntimeError('The archive query requires an application role.')
        cursor.execute(sql, {'audit_since': since, 'audit_limit': int(limit)})
        rows = [row[0] for row in cursor.fetchall()]
    for row in rows:
        print(row)
finally:
    connection.close()
"""


def query_audit(
    source: str,
    *,
    namespace: str,
    since: str,
    limit: int,
    legacy_resource: str | None = None,
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> str:
    """Return complete JSON Lines from one bounded audit-history query.

    Args:
        source: Current archive, retained Map history, or explicit legacy psql access.
        namespace: Namespace containing the selected resource.
        since: PostgreSQL timestamp lower bound, passed as a bound parameter.
        limit: Maximum row count from one through 1000.
        legacy_resource: Original database-resource override for legacy psql callers.
        run: Captured command runner used at the kubectl transport seam.

    Returns:
        Newest-first JSON Lines, unchanged from the PostgreSQL result.

    Raises:
        ValueError: If the source, limit, legacy override, or returned rows are invalid.
        subprocess.SubprocessError: If the bounded command fails or exceeds its deadline.
    """

    if not 1 <= limit <= 1000:
        raise ValueError("--limit must be an integer from 1 through 1000")
    command = ["kubectl", "-n", namespace, "exec", "-i"]
    if source == "legacy":
        if not legacy_resource:
            raise ValueError("Legacy queries require IHV_ALERT_AUDIT_POSTGRES_RESOURCE.")
        command += [
            legacy_resource,
            "-c",
            "postgis",
            "--",
            "env",
            "PGCONNECT_TIMEOUT=5",
            "PGOPTIONS=-c default_transaction_read_only=on "
            "-c statement_timeout=20000 -c lock_timeout=5000",
            "psql",
            "--no-psqlrc",
            "--set=ON_ERROR_STOP=1",
            f"--set=audit_since={since}",
            f"--set=audit_limit={limit}",
            "--tuples-only",
            "--no-align",
        ]
        program = AUDIT_SQL.replace("%(audit_since)s", ":'audit_since'").replace(
            "%(audit_limit)s", ":audit_limit"
        )
    else:
        if source not in SOURCES:
            raise ValueError("Unknown audit query source.")
        if legacy_resource:
            raise ValueError("The legacy resource override requires the legacy source.")
        resource, prefix = SOURCES[source]
        command += [
            resource,
            "-c",
            "api",
            "--",
            "python",
            "-",
            prefix,
            since,
            str(limit),
            AUDIT_SQL,
        ]
        program = REMOTE_PROGRAM
    completed = run(
        command, input=program, text=True, capture_output=True, check=True, timeout=35
    )
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if len(lines) > limit or any(not isinstance(json.loads(line), dict) for line in lines):
        raise ValueError("The audit query returned invalid JSON Lines.")
    return completed.stdout


def main(argv: list[str] | None = None, *, environ: Mapping[str, str] | None = None) -> int:
    """Run the operator CLI with compatible environment defaults and explicit sources."""

    values = os.environ if environ is None else environ
    legacy_resource = values.get("IHV_ALERT_AUDIT_POSTGRES_RESOURCE")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        choices=[*SOURCES, "legacy"],
        default="legacy" if legacy_resource else "archive",
    )
    parser.add_argument(
        "--since", default=values.get("IHV_ALERT_AUDIT_SINCE") or "1970-01-01T00:00:00Z"
    )
    parser.add_argument("--limit", default=values.get("IHV_ALERT_AUDIT_LIMIT") or "100")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[1-9][0-9]{0,3}", args.limit) or int(args.limit) > 1000:
        parser.error("--limit must be an integer from 1 through 1000")
    try:
        result = query_audit(
            args.source,
            namespace=values.get("IHV_ALERT_AUDIT_NAMESPACE") or "ihv-cenic",
            since=args.since,
            limit=int(args.limit),
            legacy_resource=legacy_resource,
        )
    except subprocess.CalledProcessError as error:
        print(error.stderr or "The audit query failed.", file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired:
        print("The audit query exceeded its 35-second client limit.", file=sys.stderr)
        return 1
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    sys.stdout.write(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
