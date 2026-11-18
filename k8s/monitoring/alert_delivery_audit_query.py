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

REMOTE_PROGRAM = (
    "import os\nimport sys\ntry:\n    from map.postgres.postgres_runtime import postgr"
    "es_settings_from_environment, open_postgres_connection\nexcept ModuleNotFoundErro"
    'r as error:\n    if error.name not in {"map.postgres", "map.postgres.postgres_run'
    'time"}:\n        raise\n    from map.postgres_runtime import postgres_settings_fr'
    "om_environment, open_postgres_connection\n\nprefix, since, limit, sql = sys.argv["
    "1:]\nif os.environ.get('PGSSLMODE') != 'verify-full' or not os.environ.get('PGSSL"
    "ROOTCERT'):\n    raise RuntimeError('The audit query requires verified TLS and a "
    "CA path.')\nsettings = postgres_settings_from_environment(prefix, os.environ)\nco"
    "nnection = open_postgres_connection(\n    settings, application_name='ihv-audit-h"
    "istory-query', connect_timeout=5,\n    statement_timeout_ms=20000, lock_timeout_m"
    "s=5000,\n)\ntry:\n    connection.set_session(readonly=True)\n    with connection,"
    " connection.cursor() as cursor:\n        if prefix == 'SENSOR_INGESTION_POSTGRES'"
    ":\n            cursor.execute('SHOW is_superuser')\n            if cursor.fetchon"
    "e()[0] != 'off':\n                raise RuntimeError('The archive query requires "
    "an application role.')\n        cursor.execute(sql, {'audit_since': since, 'audit"
    "_limit': int(limit)})\n        rows = [row[0] for row in cursor.fetchall()]\n    "
    "for row in rows:\n        print(row)\nfinally:\n    connection.close()\n"
)


def query_audit(
    source: str,
    *,
    namespace: str,
    since: str,
    limit: int,
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> str:
    """Return complete JSON Lines from one bounded audit-history query.

    Args:
        source: Current archive or retained Map history.
        namespace: Namespace containing the selected resource.
        since: PostgreSQL timestamp lower bound, passed as a bound parameter.
        limit: Maximum row count from one through 1000.
        run: Captured command runner used at the kubectl transport seam.

    Returns:
        Newest-first JSON Lines, unchanged from the PostgreSQL result.

    Raises:
        ValueError: If the source, limit, or returned rows are invalid.
        subprocess.SubprocessError: If the bounded command fails or exceeds its deadline.
    """

    if not 1 <= limit <= 1000:
        raise ValueError("--limit must be an integer from 1 through 1000")
    if source not in SOURCES:
        raise ValueError("Unknown audit query source.")
    resource, prefix = SOURCES[source]
    command = [
        "kubectl",
        "-n",
        namespace,
        "exec",
        "-i",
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
    completed = run(
        command, input=REMOTE_PROGRAM, text=True, capture_output=True, check=True, timeout=35
    )
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if len(lines) > limit or any(not isinstance(json.loads(line), dict) for line in lines):
        raise ValueError("The audit query returned invalid JSON Lines.")
    return completed.stdout


def main(argv: list[str] | None = None, *, environ: Mapping[str, str] | None = None) -> int:
    """Run the operator CLI with environment defaults and explicit current sources."""

    values = os.environ if environ is None else environ
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        choices=list(SOURCES),
        default="archive",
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
