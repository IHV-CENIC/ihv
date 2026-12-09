"""Capture a stable CVAT database, backend tree, and exact cloud recovery versions."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tarfile
import tempfile
from typing import Any

import boto3
from botocore.config import Config
import psycopg2
from psycopg2 import sql

from storage.recovery import cvat_backend_backup as backend
from storage.recovery import cvat_backend_publication as publication
from storage.recovery import cvat_cloud_copy as cloud
from common.protocols.redis_protocol import redis_scalar_command


MAX_DATABASE_BYTES = 128 * 1024 * 1024
_QUOTED = re.compile(r'"[^"]*"')
_ADDRESS = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
SOURCE_SYSTEM_ID = "7695472543473676305"
QUEUE_NAMES = (
    "import",
    "export",
    "annotation",
    "webhooks",
    "notifications",
    "quality_reports",
    "cleaning",
    "chunks",
    "consensus",
)


def require_idle() -> None:
    """Reject queued, started, scheduled, or deferred work in every deployed CVAT queue."""
    with socket.create_connection(("cvat-redis-master", 6379), timeout=5) as connection:
        connection.settimeout(5)
        with connection.makefile("rwb") as stream:
            redis_scalar_command(stream, "AUTH", os.environ["CVAT_REDIS_INMEM_PASSWORD"])
            registered = redis_scalar_command(stream, "SCARD", "rq:queues")
            if not isinstance(registered, int) or not 0 <= registered <= len(QUEUE_NAMES):
                raise ValueError("Unexpected CVAT queue registry")
            known = 0
            for name in QUEUE_NAMES:
                member = redis_scalar_command(
                    stream, "SISMEMBER", "rq:queues", "rq:queue:" + name
                )
                if member not in (0, 1):
                    raise ValueError("Unexpected CVAT queue membership")
                known += int(member)
                for operation, prefix in [
                    ("LLEN", "rq:queue:"),
                    ("ZCARD", "rq:wip:"),
                    ("ZCARD", "rq:scheduled:"),
                    ("ZCARD", "rq:deferred:"),
                ]:
                    if redis_scalar_command(stream, operation, prefix + name) != 0:
                        raise ValueError("CVAT recovery requires idle queues")
            if known != registered:
                raise ValueError("Unexpected CVAT queue name")


def _encoded(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def database_state(cursor: Any) -> dict[str, Any]:
    """Hash all user tables and their MVCC identities, schema, roles, and sequences."""
    cursor.execute(
        "select table_schema,table_name from information_schema.tables "
        "where table_type='BASE TABLE' and table_schema not in "
        "('pg_catalog','information_schema') order by table_schema,table_name"
    )
    tables = cursor.fetchall()
    if not 1 <= len(tables) <= 250:
        raise ValueError("CVAT table inventory exceeds its limit")
    records = []
    total = 0
    for schema, table in tables:
        cursor.execute(
            sql.SQL(
                "select row_to_json(t)::text,t.xmin::text,t.ctid::text from {}.{} t "
                'order by row_to_json(t)::text collate "C"'
            ).format(sql.Identifier(schema), sql.Identifier(table))
        )
        logical, stability = hashlib.sha256(), hashlib.sha256()
        count = 0
        for row, xmin, ctid in cursor:
            data = row.encode()
            total += len(data)
            if total > MAX_DATABASE_BYTES:
                raise ValueError("CVAT database fingerprint exceeds its byte limit")
            logical.update(data + b"\n")
            stability.update(_encoded([row, xmin, ctid]) + b"\n")
            count += 1
        records.append(
            {
                "schema": schema,
                "table": table,
                "rows": count,
                "sha256": logical.hexdigest(),
                "stabilitySha256": stability.hexdigest(),
            }
        )
    # Hash definitions, privileges, and roles without exporting their raw values.
    cursor.execute(
        "select kind,value from ("
        "select 'class' kind,row_to_json(t)::text value from pg_class t "
        "where relnamespace='public'::regnamespace union all "
        "select 'attribute',row_to_json(t)::text from pg_attribute t "
        "where attrelid in (select oid from pg_class "
        "where relnamespace='public'::regnamespace) union all "
        "select 'constraint',row_to_json(t)::text from pg_constraint t "
        "where connamespace='public'::regnamespace union all "
        "select 'index',row_to_json(t)::text from pg_index t where indrelid in "
        "(select oid from pg_class where relnamespace='public'::regnamespace) union all "
        "select 'default',row_to_json(t)::text from pg_attrdef t where adrelid in "
        "(select oid from pg_class where relnamespace='public'::regnamespace) union all "
        "select 'trigger',row_to_json(t)::text from pg_trigger t where tgrelid in "
        "(select oid from pg_class where relnamespace='public'::regnamespace) union all "
        "select 'function',row_to_json(t)::text from pg_proc t "
        "where pronamespace='public'::regnamespace union all "
        "select 'type',row_to_json(t)::text from pg_type t "
        "where typnamespace='public'::regnamespace union all "
        "select 'enum',row_to_json(t)::text from pg_enum t where enumtypid in "
        "(select oid from pg_type where typnamespace='public'::regnamespace) union all "
        "select 'namespace',row_to_json(t)::text from pg_namespace t where nspname='public' "
        "union all select 'database',row_to_json(t)::text from pg_database t "
        "where datname=current_database() union all "
        "select 'extension',row_to_json(t)::text from pg_extension t union all "
        "select 'role',row_to_json(t)::text from pg_authid t union all "
        "select 'membership',row_to_json(t)::text from pg_auth_members t) c "
        'order by kind,value collate "C"'
    )
    catalog = hashlib.sha256()
    for row in cursor:
        catalog.update(_encoded(row) + b"\n")
    schema_hash = catalog.hexdigest()
    cursor.execute("select count(*) from pg_largeobject_metadata")
    if cursor.fetchone()[0]:
        raise ValueError("Unsupported CVAT large objects")
    cursor.execute(
        "select n.nspname,c.relname from pg_class c "
        "join pg_namespace n on n.oid=c.relnamespace "
        "where c.relkind='S' and n.nspname='public' order by c.relname"
    )
    sequences = []
    for schema, name in cursor.fetchall():
        cursor.execute(
            sql.SQL("select last_value,is_called from {}.{}").format(
                sql.Identifier(schema), sql.Identifier(name)
            )
        )
        sequences.append([schema, name, *cursor.fetchone()])
    return {"tables": records, "schemaSha256": schema_hash, "sequences": sequences}


def cloud_keys(cursor: Any) -> list[str]:
    """Resolve every current task image and manifest without exporting cloud credentials."""
    cursor.execute(
        "select d.id,d.storage,d.storage_method,c.id,c.provider_type,c.resource,"
        "c.specific_attributes from engine_data d join engine_task t on t.data_id=d.id "
        "left join engine_cloudstorage c on c.id=d.cloud_storage_id order by d.id"
    )
    cloud_data, cloud_storages = [], []
    for (
        data_id,
        storage,
        method,
        storage_id,
        provider,
        resource,
        attributes,
    ) in cursor.fetchall():
        if storage == "local":
            continue
        if (
            storage != "cloud_storage"
            or method != "cache"
            or provider != "AWS_S3_BUCKET"
            or resource != cloud.BUCKET
            or attributes != "endpoint_url=http://rook-ceph-rgw-nautiluss3.rook&prefix=_cvat"
        ):
            raise ValueError("Unsupported CVAT cloud dependency")
        cloud_data.append(data_id)
        cloud_storages.append(storage_id)
    if not cloud_data:
        raise ValueError("CVAT capture has no cloud dependencies")
    cursor.execute(
        "select d.id,d.size,count(i.id) from engine_data d left join engine_image i "
        "on i.data_id=d.id where d.id=any(%s) group by d.id,d.size",
        (cloud_data,),
    )
    if any(size != count for _, size, count in cursor.fetchall()):
        raise ValueError("Unsupported non-image CVAT cloud task")
    cursor.execute(
        "select distinct path from engine_image where data_id=any(%s) order by path",
        (cloud_data,),
    )
    keys = [row[0] for row in cursor.fetchall()]
    cursor.execute(
        "select distinct filename from engine_manifest "
        "where cloud_storage_id=any(%s) order by filename",
        (cloud_storages,),
    )
    keys = sorted(set(keys) | {row[0] for row in cursor.fetchall()})
    if not 1 <= len(keys) <= 10_000 or any(
        not key.startswith("_cvat/") or any(p in {"", ".", ".."} for p in key.split("/"))
        for key in keys
    ):
        raise ValueError("Invalid CVAT cloud paths")
    return keys


def pin_versions(client: Any, keys: list[str]) -> list[dict[str, Any]]:
    """Check the total transfer budget, then hash exact versions with four readers."""

    def pin(key: str) -> tuple[str, str, int]:
        head = client.head_object(Bucket=cloud.BUCKET, Key=key)
        version, size = head.get("VersionId"), head["ContentLength"]
        if not isinstance(version, str) or version in {"", "null"}:
            raise ValueError("CVAT source object is unversioned")
        if not 0 < size <= cloud.MAX_OBJECT_BYTES:
            raise ValueError("CVAT source object exceeds its byte limit")
        return key, version, size

    def read(pinned: tuple[str, str, int]) -> dict[str, Any]:
        key, version, size = pinned
        response = client.get_object(Bucket=cloud.BUCKET, Key=key, VersionId=version)
        checksum, count = hashlib.sha256(), 0
        with closing(response["Body"]) as body:
            if response.get("VersionId") != version:
                raise ValueError("CVAT source read returned another version")
            for chunk in iter(lambda: body.read(1024 * 1024), b""):
                count += len(chunk)
                if count > size:
                    raise ValueError("CVAT source read exceeds its byte count")
                checksum.update(chunk)
        if count != size:
            raise ValueError("CVAT source read is incomplete")
        return {
            "key": key,
            "versionId": version,
            "bytes": size,
            "sha256": checksum.hexdigest(),
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        pinned = list(pool.map(pin, keys))
        if sum(size for _, _, size in pinned) > cloud.MAX_TOTAL_BYTES:
            raise ValueError("CVAT cloud dependencies exceed their byte limit")
        rows = list(pool.map(read, pinned))
    cloud.validate_inventory(rows)
    return rows


def backend_state(source: Path) -> list[Any]:
    """Add inode and change time to full file hashes to reject write-and-revert changes."""
    rows = backend.inventory(source)
    return [
        [row, (source / row["path"]).stat().st_ino, (source / row["path"]).stat().st_ctime_ns]
        for row in rows
    ]


def _snapshot(connection: Any) -> tuple[dict[str, Any], list[str], str]:
    connection.set_session(isolation_level="REPEATABLE READ", readonly=True)
    with connection.cursor() as cursor:
        cursor.execute("set local idle_in_transaction_session_timeout='240s'")
        cursor.execute("select system_identifier::text from pg_control_system()")
        if cursor.fetchone()[0] != SOURCE_SYSTEM_ID:
            raise ValueError("Unexpected CVAT database identity")
        cursor.execute("select pg_is_in_recovery(),current_database()")
        if cursor.fetchone() != (False, "cvat"):
            raise ValueError("Expected the CVAT database writer")
        state, keys = database_state(cursor), cloud_keys(cursor)
        cursor.execute("select pg_export_snapshot()")
        snapshot = cursor.fetchone()[0]
    return state, keys, snapshot


def capture(source: Path, client: Any, destination: Path) -> dict[str, Any]:
    """Capture one unchanged source interval; publish nothing when any input changes."""
    destination.mkdir(mode=0o700)
    started = datetime.now(UTC).isoformat()
    require_idle()
    connection_started = datetime.now(UTC).isoformat()
    try:
        connection = psycopg2.connect(connect_timeout=5)
    except psycopg2.Error as error:
        state = error.pgcode
        category = {
            "08": "connection",
            "28": "authentication",
            "53": "resource",
            "57": "operator_intervention",
        }.get(state[:2] if state else "", "connection_unclassified")
        print(
            json.dumps(
                {
                    "event": "database_connection_failed",
                    "category": category,
                    "sqlstate": state,
                    "node": os.environ.get("POD_NODE_NAME"),
                    "startedAt": connection_started,
                    "finishedAt": datetime.now(UTC).isoformat(),
                },
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        raise
    with closing(connection):
        before, keys, _ = _snapshot(connection)
        connection.rollback()
        versions = pin_versions(client, keys)
        require_idle()
        files = backend_state(source)
        current, current_keys, snapshot = _snapshot(connection)
        if current != before or current_keys != keys:
            raise ValueError("CVAT database changed before the capture")
        backend.capture(source, destination / "backend.tar.gz")
        for command, name in [
            (["pg_dump", "--format=custom", "--snapshot=" + snapshot], "database.dump"),
            (["pg_dumpall", "--roles-only"], "roles.sql"),
        ]:
            with (destination / name).open("xb") as output:
                subprocess.run(
                    command, stdout=output, stderr=subprocess.PIPE, timeout=120, check=True
                )
            if not 0 < (destination / name).stat().st_size <= MAX_DATABASE_BYTES:
                raise ValueError("CVAT database export exceeds its byte limit")
        connection.rollback()
        after, after_keys, _ = _snapshot(connection)
        connection.rollback()
        if before != after or keys != after_keys or files != backend_state(source):
            raise ValueError("CVAT source changed during the capture")
        require_idle()
        for row in versions:
            head = client.head_object(Bucket=cloud.BUCKET, Key=row["key"])
            if (
                head.get("VersionId") != row["versionId"]
                or head["ContentLength"] != row["bytes"]
            ):
                raise ValueError("CVAT cloud version changed during the capture")
    for name, value in [("cloud-inventory.json", versions), ("database-state.json", before)]:
        (destination / name).write_bytes(_encoded(value))
    return {
        "schema": 1,
        "startedAt": started,
        "capturedAt": datetime.now(UTC).isoformat(),
        "sourceSystemIdentifier": SOURCE_SYSTEM_ID,
        "sourceUnchanged": True,
        "tables": len(before["tables"]),
        "backendFiles": sum(row[0]["kind"] == "file" for row in files),
        "cloudInventorySha256": hashlib.sha256(_encoded(versions)).hexdigest(),
        "cloudObjects": len(versions),
        "cloudBytes": sum(r["bytes"] for r in versions),
        "applicationRestoreQualified": False,
    }


def _stage(name: str) -> None:
    """Log a stage before it starts, so the last line of a failed run locates the fault."""
    started = datetime.now(UTC).isoformat()
    record = {"event": "stage", "stage": name, "startedAt": started}
    print(json.dumps(record, sort_keys=True), file=sys.stderr, flush=True)


def _stderr_tail(stderr: bytes | str | None) -> list[str]:
    """Return the last three stderr lines with quoted names and IPv4 addresses masked."""
    text = stderr.decode("utf-8", "replace") if isinstance(stderr, bytes) else stderr or ""
    lines = [line.strip() for line in text.splitlines() if line.strip()][-3:]
    return [_ADDRESS.sub("<address>", _QUOTED.sub('"<name>"', line))[:240] for line in lines]


def failure_record(error: Exception) -> dict[str, Any]:
    """Keep the safe cause of a failed run and the text of this module's own checks.

    A failed export keeps its command name, exit code, and masked stderr tail. The masks
    remove hosts, snapshot names, and addresses, as the connection failure record does.
    """
    details = cloud.safe_error_details(error)
    if isinstance(error, ValueError):
        details["error"] = str(error)
    if isinstance(error, subprocess.CalledProcessError | subprocess.TimeoutExpired):
        details["command"] = Path(str(error.cmd[0])).name
        details["stderr"] = _stderr_tail(error.stderr)
    if isinstance(error, subprocess.CalledProcessError):
        details["exitCode"] = error.returncode
    return details


def run(source: Path, west: Any, east: Any, directory: Path) -> dict[str, Any]:
    """Publish a verified East cloud copy and its encrypted matching recovery bundle."""
    captured = directory / "capture"
    _stage("capture")
    receipt = capture(source, west, captured)
    rows = json.loads((captured / "cloud-inventory.json").read_text())
    _stage("copy")
    copied = cloud.copy_inventory(west, east, rows, "east")
    (captured / "cloud-receipt.json").write_bytes(_encoded(copied))
    members = {
        p.name: {"bytes": p.stat().st_size, "sha256": backend.digest(p)}
        for p in sorted(captured.iterdir())
    }
    (captured / "manifest.json").write_bytes(_encoded({**receipt, "members": members}))
    _stage("publish")
    archive = directory / "recovery.tar.gz"
    with tarfile.open(archive, "x:gz") as bundle:
        for path in sorted(captured.iterdir()):
            bundle.add(path, arcname=path.name, recursive=False)
    ciphertext = directory / "recovery.tar.gz.age"
    publication.encrypt(archive, Path("/backup-recipient/recipient.txt"), ciphertext)
    return cloud.publish_bundle(east, ciphertext, receipt, copied)


def main() -> None:
    """Use existing credentials, verified TLS, and private plaintext scratch."""
    if (
        os.environ.get("PGHOST") != "cvat-postgresql.ihv-cenic.svc"
        or os.environ.get("PGDATABASE") != "cvat"
        or os.environ.get("PGUSER") != "postgres"
        or os.environ.get("PGSSLMODE") != "verify-full"
    ):
        raise ValueError("Expected the existing CVAT database and verified TLS")
    os.umask(0o077)
    config = Config(
        connect_timeout=5,
        read_timeout=30,
        retries={"max_attempts": 2},
        s3={"addressing_style": "path"},
        max_pool_connections=8,
    )
    with (
        tempfile.TemporaryDirectory() as directory,
        closing(
            boto3.client("s3", endpoint_url="https://s3-west.nrp-nautilus.io", config=config)
        ) as west,
        closing(
            boto3.client("s3", endpoint_url="https://s3-east.nrp-nautilus.io", config=config)
        ) as east,
    ):
        print(json.dumps(run(Path("/source"), west, east, Path(directory)), sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        raise SystemExit(json.dumps(failure_record(error))) from None
