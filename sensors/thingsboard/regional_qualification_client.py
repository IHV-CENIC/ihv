"""Run fixed SQL checks inside an isolated, hostname-verified PostgreSQL fixture.

Only the four timestamped fixture endpoints can be reached. Requests arrive on
standard input. Output contains no passwords, connection strings, or exception text.
"""

from __future__ import annotations

from hashlib import sha256
import json
import os
import re
import sys
import time
from typing import Any, Mapping

import psycopg2

_PREFIX = re.compile(r"ihv-pg-qual-[0-9]{8}t[0-9]{6}z\Z")
_ROLES = {"west", "east", "pacific", "east-reseed"}
_LSN = re.compile(r"[0-9A-F]{1,8}/[0-9A-F]{1,8}\Z")
_ACTIONS = {"initialize", "write", "status", "switch", "checkpoint", "wait", "wal-files"}


def connection_options(prefix: str, role: str, password: str) -> dict[str, Any]:
    """Return fixed fixture-only TLS options or reject the requested endpoint."""
    if not _PREFIX.fullmatch(prefix) or role not in _ROLES:
        raise ValueError("The target is not a declared fixture endpoint.")
    return {
        "host": f"{prefix}-{role}-rw.nrp-thingsboard.svc",
        "dbname": "thingsboard",
        "user": "thingsboard",
        "password": password,
        "connect_timeout": 5,
        "sslmode": "verify-full",
        "sslrootcert": f"/ca/{role}/ca.crt",
        "application_name": "ihv-isolated-qualification",
        "options": "-c statement_timeout=5s -c lock_timeout=5s",
    }


def validate_request(request: Mapping[str, Any]) -> None:
    """Reject arbitrary SQL, unsupported actions, unbounded rows, and invalid positions."""
    action = request.get("action")
    if action not in _ACTIONS or request.get("role") not in _ROLES:
        raise ValueError("The fixture request is not supported.")
    if set(request) - {"action", "role", "id", "target"}:
        raise ValueError("The fixture request contains unsupported fields.")
    if action == "write" and (
        type(request.get("id")) is not int or not 1 <= request["id"] <= 1000
    ):
        raise ValueError("Use a fixture row ID from one through one thousand.")
    if action == "wait" and not _LSN.fullmatch(str(request.get("target", ""))):
        raise ValueError("The fixture replay position is invalid.")


def _rows(cursor: Any) -> dict[str, Any]:
    cursor.execute("SELECT id, payload FROM qualification_records ORDER BY id")
    rows = cursor.fetchall()
    return {
        "ids": [row[0] for row in rows],
        "count": len(rows),
        "sha256": sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest(),
    }


def execute(connection: Any, request: Mapping[str, Any]) -> dict[str, Any]:
    """Run one bounded operation with fresh role and server identity checks."""
    validate_request(request)
    action = request["action"]
    started = time.monotonic()
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_is_in_recovery(), ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()"
        )
        recovery, ssl = cursor.fetchone()
        if not ssl or not connection.info.ssl_in_use:
            raise ValueError("The fixture connection does not use TLS.")
        if action in {"initialize", "write", "switch", "checkpoint"} and recovery:
            raise ValueError("The fixture is read-only.")
        if action == "initialize":
            cursor.execute(
                "CREATE TABLE qualification_records "
                "(id integer PRIMARY KEY, payload text NOT NULL)"
            )
        elif action == "write":
            row_id = request["id"]
            cursor.execute(
                "INSERT INTO qualification_records VALUES (%s, %s)",
                (row_id, f"isolated-fixture-record-{row_id}"),
            )
        elif action == "switch":
            cursor.execute(
                "SELECT pg_logical_emit_message(false, 'ihv-fixture', 'bounded-switch')"
            )
            cursor.execute(
                "SELECT pg_walfile_name(pg_current_wal_lsn()), pg_switch_wal()::text"
            )
            segment, target = cursor.fetchone()
            return {
                "segment": segment,
                "target": target,
                "elapsed": time.monotonic() - started,
            }
        elif action == "checkpoint":
            cursor.execute("CHECKPOINT")
        elif action == "wait":
            if not recovery:
                raise ValueError("The fixture replay target must be a replica.")
            while True:
                cursor.execute(
                    "SELECT pg_last_wal_replay_lsn()::text, "
                    "pg_last_wal_replay_lsn() >= %s::pg_lsn",
                    (request["target"],),
                )
                position, caught_up = cursor.fetchone()
                elapsed = time.monotonic() - started
                if caught_up:
                    return {"position": position, "elapsed": elapsed, "caughtUp": True}
                if elapsed >= 60:
                    return {"position": position, "elapsed": elapsed, "caughtUp": False}
                time.sleep(0.25)
        elif action == "wal-files":
            cursor.execute("SELECT name FROM pg_ls_waldir() ORDER BY name")
            return {"files": [row[0] for row in cursor.fetchall()]}
        cursor.execute("SELECT system_identifier::text FROM pg_control_system()")
        system_id = cursor.fetchone()[0]
        cursor.execute("SHOW data_checksums")
        checksums = cursor.fetchone()[0]
        cursor.execute("SHOW transaction_read_only")
        read_only = cursor.fetchone()[0]
        cursor.execute("SELECT status FROM pg_stat_wal_receiver")
        receiver = cursor.fetchone()
        cursor.execute(
            "SELECT CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn() "
            "ELSE pg_current_wal_flush_lsn() END::text"
        )
        position = cursor.fetchone()[0]
        return {
            "recovery": recovery,
            "readOnly": read_only,
            "sslInUse": True,
            "sslmode": "verify-full",
            "systemId": system_id,
            "checksums": checksums,
            "receiver": receiver[0] if receiver else None,
            "position": position,
            "records": _rows(cursor),
            "elapsed": time.monotonic() - started,
        }


def main() -> None:
    """Read one fixture request and print a redacted result with a failing exit status."""
    try:
        request = json.loads(sys.stdin.read(4097))
        if not isinstance(request, dict):
            raise ValueError("The fixture request must be an object.")
        validate_request(request)
        options = connection_options(
            os.environ["QUALIFICATION_PREFIX"], request["role"], os.environ["PGPASSWORD"]
        )
        connection = psycopg2.connect(**options)
        try:
            connection.autocommit = True
            result = execute(connection, request)
        finally:
            connection.close()
        print(json.dumps({"ok": True, **result}))
    except psycopg2.Error as exc:
        print(json.dumps({"ok": False, "error": "database", "sqlstate": exc.pgcode}))
        sys.exit(1)
    except (ValueError, KeyError, TypeError):
        print(json.dumps({"ok": False, "error": "request"}))
        sys.exit(1)


if __name__ == "__main__":
    main()
