"""Export one consistent audit snapshot into a private, verified regional archive."""

from __future__ import annotations

from contextlib import ExitStack, closing
from datetime import UTC, datetime
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
import psycopg2
from psycopg2 import sql

PREFIX = "_backups/ihv_alert_audit/v1/"
PRIVACY_CHECK_ATTEMPTS = 4
# Central answers HTTP 503 Slow Down for short periods under load.
CENTRAL_BUSY_ATTEMPTS = 5
BUCKET = "ihv-cenic"
RECIPIENT_SHA256 = "ec201459cd413cd0498c4405b747a3757d36e06912749680a3a87e8b1a0e1dc6"
ARCHIVE_NAME = re.compile(r"alert-audit-\d{8}T\d{6}Z-[0-9a-f]{8}\.dump\.age\Z")
REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,128}")
LOGGER = logging.getLogger(__name__)


class _CentralSelfRedirect(ClientError):
    """Identify an exact Central delete redirect before SDK retry handlers run."""


def _safe_request_id(value: str) -> str:
    """Keep only bounded request IDs that can appear on one log line."""
    return value if REQUEST_ID.fullmatch(value) else "-"


def _central_response_retry(response, attempts, operation, request_dict, **_kwargs):
    """Repeat Central reads and create-only PUTs after HTTP 503 or a same-target 302."""
    if response is None:
        return None
    url = request_dict["url"]
    target = urlsplit(url)
    if not (
        target.scheme == "https"
        and target.hostname == "s3-central.nrp-nautilus.io"
        and target.port in {None, 443}
        and target.username is None
    ):
        return None
    read = operation.name in {
        "GetBucketVersioning",
        "HeadObject",
        "GetObject",
        "GetObjectAcl",
        "ListObjectVersions",
    } and request_dict["method"] in {"GET", "HEAD"}
    create = (
        operation.name == "PutObject"
        and request_dict["method"] == "PUT"
        and request_dict["headers"].get("If-None-Match") == "*"
    )
    status, headers = response[0].status_code, response[0].headers
    if status == 503 and (read or create):
        LOGGER.warning(
            "Central S3 HTTP 503 operation=%s attempt=%d s3_request_id=%s",
            operation.name,
            attempts,
            _safe_request_id(headers.get("x-amz-request-id", "")),
        )
        # After the last wait, the SDK handler refuses another attempt and returns the error.
        return 2**attempts if attempts < CENTRAL_BUSY_ATTEMPTS else None
    if status != 302:
        return None
    location = headers.get("location")
    same_target = location == url
    location_class = "absent"
    if same_target:
        location_class = "same"
    elif location:
        location_class = "different"
    LOGGER.warning(
        "Central S3 HTTP 302 operation=%s attempt=%d location=%s "
        "s3_request_id=%s proxy_request_id=%s",
        operation.name,
        attempts,
        location_class,
        _safe_request_id(headers.get("x-amz-request-id", "")),
        _safe_request_id(headers.get("x-request-id", "")),
    )
    retry_read = same_target and read
    retry_create = (same_target or not location) and create
    if retry_read or retry_create:
        request_dict.setdefault("context", {}).setdefault("s3_redirect", {})["redirected"] = (
            True
        )
        if attempts >= 3:
            raise ClientError(response[1], operation.name)
        return 0.25 * attempts
    if same_target and operation.name == "DeleteObject" and request_dict["method"] == "DELETE":
        raise _CentralSelfRedirect(response[1], operation.name)
    raise ClientError(response[1], operation.name)


def table_fingerprints(cursor: Any) -> dict[str, Any]:
    """Read table counts and restore queries from the held repeatable-read snapshot."""
    cursor.execute(
        "select table_schema,table_name from information_schema.tables "
        "where table_type='BASE TABLE' and table_schema not in "
        "('pg_catalog','information_schema') order by table_schema,table_name"
    )
    tables = cursor.fetchall()
    if tables != [("chirpstack", "events"), ("chirpstack", "uplinks")]:
        raise ValueError("Unexpected independent audit table inventory")
    records, queries = [], []
    for schema, table in tables:
        query = sql.SQL(
            "select jsonb_build_object('schema',%s,'table',%s,'rows',count(*),"
            "'fingerprint',md5(coalesce(string_agg(row_json,E'\\n' order by "
            "row_json collate \"C\"),''))) from "
            "(select to_jsonb(t)::text as row_json from {}.{} as t) as rows"
        ).format(sql.Identifier(schema), sql.Identifier(table))
        rendered = cursor.mogrify(query, (schema, table)).decode()
        cursor.execute(rendered)
        records.append(cursor.fetchone()[0])
        queries.append(rendered + ";")
    return {"tables": records, "restoreQueries": "\n".join(queries)}


def encrypt_dump(snapshot: str, recipient: Path, destination: Path) -> None:
    """Stream native pg_dump directly into age and reject either process failure."""
    if hashlib.sha256(recipient.read_bytes()).hexdigest() != RECIPIENT_SHA256:
        raise ValueError("Unexpected audit backup recipient")
    processes: list[subprocess.Popen[bytes]] = []
    try:
        with tempfile.TemporaryFile() as errors, destination.open("xb") as output:
            dump = subprocess.Popen(
                [
                    "pg_dump",
                    "--format=custom",
                    "--no-owner",
                    "--no-privileges",
                    "--snapshot=" + snapshot,
                ],
                stdout=subprocess.PIPE,
                stderr=errors,
            )
            processes.append(dump)
            encrypt = subprocess.Popen(
                ["age", "-R", str(recipient)], stdin=dump.stdout, stdout=output, stderr=errors
            )
            processes.append(encrypt)
            if dump.stdout is not None:
                dump.stdout.close()
            statuses = [process.wait(timeout=180) for process in processes]
            errors.seek(0)
            diagnostics = errors.read()
            if any(statuses) or diagnostics:
                detail = diagnostics.decode("utf-8", errors="replace").strip()
                secret_values = sorted(
                    {
                        os.environ[key]
                        for key in (
                            "PGPASSWORD",
                            "AWS_ACCESS_KEY_ID",
                            "AWS_SECRET_ACCESS_KEY",
                            "AWS_SESSION_TOKEN",
                        )
                        if os.environ.get(key)
                    },
                    key=len,
                    reverse=True,
                )
                for value in secret_values:
                    detail = detail.replace(value, "<REDACTED>")
                raise RuntimeError(
                    f"Native export failed (pg_dump={statuses[0]}, age={statuses[1]}): "
                    + (detail[:1024] or "no diagnostics")
                )
        if not 0 < destination.stat().st_size <= 128 * 1024 * 1024:
            raise ValueError("Encrypted audit dump has an invalid size")
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
            process.wait()


def verify_object(
    client: Any, key: str, expected: bytes | Path, *, version: str | None = None
) -> None:
    """Compare a complete remote readback with the intended bytes or encrypted file."""
    digest = hashlib.sha256()
    if isinstance(expected, Path):
        with expected.open("rb") as stream:
            expected_sha = hashlib.file_digest(stream, "sha256").hexdigest()
        expected_size = expected.stat().st_size
    else:
        expected_sha, expected_size = hashlib.sha256(expected).hexdigest(), len(expected)
    arguments = {"Bucket": BUCKET, "Key": key}
    if version is not None:
        arguments["VersionId"] = version
    response = client.get_object(**arguments)
    actual_size = 0
    with closing(response["Body"]) as body:
        if version is not None and response.get("VersionId") != version:
            raise ValueError("Audit readback returned another object version")
        for chunk in iter(lambda: body.read(1024 * 1024), b""):
            actual_size += len(chunk)
            digest.update(chunk)
    if actual_size != expected_size or digest.hexdigest() != expected_sha:
        raise ValueError("Regional backup readback differs from the encrypted source")


def _put_verified_central_object(client: Any, key: str, expected: bytes | Path) -> None:
    """Create a fresh key and verify the exact version after a conditional repeat."""
    with ExitStack() as resources:
        body = (
            resources.enter_context(expected.open("rb"))
            if isinstance(expected, Path)
            else expected
        )
        try:
            result = client.put_object(
                Bucket=BUCKET, Key=key, Body=body, IfNoneMatch="*", ACL="private"
            )
        except ClientError as error:
            if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 412:
                raise
            result = client.head_object(Bucket=BUCKET, Key=key)
    version = result.get("VersionId")
    if not isinstance(version, str) or version in {"", "null"}:
        raise ValueError("Missing Central audit object version")
    verify_object(client, key, expected, version=version)
    acl = client.get_object_acl(Bucket=BUCKET, Key=key, VersionId=version)
    owner, grants = acl.get("Owner", {}).get("ID"), acl.get("Grants", [])
    if (
        not owner
        or not grants
        or any(
            grant["Grantee"].get("Type") != "CanonicalUser"
            or grant["Grantee"].get("ID") != owner
            for grant in grants
        )
    ):
        raise ValueError("Central audit object ACL is not private")


def retention_plan(
    versions: list[dict[str, Any]], current: str, keep: int = 720
) -> list[dict[str, str]]:
    """Retain the current pair and newest complete pairs; spare unknown and orphan keys."""
    if keep < 1 or not ARCHIVE_NAME.fullmatch(current):
        raise ValueError("Invalid audit retention request")
    groups: dict[str, list[dict[str, str]]] = {}
    suffixes: dict[str, set[str]] = {}
    for version in versions:
        key = version["Key"]
        if not key.startswith(PREFIX):
            continue
        name = key.removeprefix(PREFIX)
        base = name.removesuffix(".receipt.json")
        if not ARCHIVE_NAME.fullmatch(base) or not version.get("VersionId"):
            continue
        groups.setdefault(base, []).append({"Key": key, "VersionId": version["VersionId"]})
        if version.get("IsLatest"):
            suffixes.setdefault(base, set()).add(name.removeprefix(base))
    complete = {base for base, suffix in suffixes.items() if suffix == {"", ".receipt.json"}}
    if current not in complete:
        raise ValueError("Current verified audit backup pair is missing")
    retained = {current, *sorted(complete - {current}, reverse=True)[: keep - 1]}
    return [item for base in sorted(complete - retained) for item in groups[base]]


def _delete_retained_version(client: Any, version: dict[str, str]) -> None:
    """Verify exact-version removal before accepting or repeating a Central delete."""
    key, identity = version.get("Key"), version.get("VersionId")
    if (
        set(version) != {"Key", "VersionId"}
        or not isinstance(key, str)
        or not key.startswith(PREFIX)
        or not ARCHIVE_NAME.fullmatch(key.removeprefix(PREFIX).removesuffix(".receipt.json"))
        or not isinstance(identity, str)
        or identity in {"", "null"}
    ):
        raise ValueError("Invalid audit retention version")
    for attempt in range(3):
        redirect = None
        try:
            client.delete_object(Bucket=BUCKET, **version)
        except _CentralSelfRedirect as error:
            redirect = error
        try:
            head = client.head_object(Bucket=BUCKET, **version)
        except ClientError as error:
            if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404 and (
                error.response.get("Error", {}).get("Code")
                in {"404", "NoSuchKey", "NoSuchVersion", "NotFound"}
            ):
                return
            raise
        if head.get("VersionId") != identity:
            raise ValueError("Retention readback returned another version")
        if redirect is None:
            raise ValueError("Retention deletion left the selected version present")
        if attempt == 2:
            raise redirect
        time.sleep(0.25 * (attempt + 1))


def publish(
    client: Any, archive: Path, receipt: dict[str, Any], region: str
) -> dict[str, Any]:
    """Publish and verify private ciphertext before publishing its completion receipt."""
    name = archive.name
    if not ARCHIVE_NAME.fullmatch(name):
        raise ValueError("Invalid audit archive name")
    key = PREFIX + name
    if region == "central":
        _put_verified_central_object(client, key, archive)
    else:
        client.upload_file(str(archive), BUCKET, key, ExtraArgs={"ACL": "private"})
        verify_object(client, key, archive)
    # Publication requires a private prefix, a private ACL, and anonymous rejection.
    import urllib.error
    import urllib.request

    # S3 can answer HTTP 503 Slow Down under load. Retry only that answer, then require 403.
    for attempt in range(PRIVACY_CHECK_ATTEMPTS):
        try:
            with urllib.request.urlopen(
                urllib.request.Request(
                    f"https://s3-{region}.nrp-nautilus.io/{BUCKET}/{key}", method="HEAD"
                ),
                timeout=10,
            ):
                raise ValueError("Encrypted audit archive is anonymously accessible")
        except urllib.error.HTTPError as error:
            try:
                if error.code == 403:
                    break
                if error.code != 503 or attempt == PRIVACY_CHECK_ATTEMPTS - 1:
                    raise ValueError("Audit archive privacy is unverified") from error
            finally:
                error.close()
        time.sleep(2**attempt)
    result = {**receipt, "region": region, "key": key, "remoteVerified": True, "private": True}
    encoded = (json.dumps(result, sort_keys=True) + "\n").encode()
    receipt_key = key + ".receipt.json"
    if region == "central":
        _put_verified_central_object(client, receipt_key, encoded)
    else:
        client.put_object(Bucket=BUCKET, Key=receipt_key, Body=encoded, ACL="private")
        verify_object(client, receipt_key, encoded)
    versions = [
        v
        for page in client.get_paginator("list_object_versions").paginate(
            Bucket=BUCKET, Prefix=PREFIX
        )
        for v in page.get("Versions", [])
    ]
    removals = retention_plan(versions, name)
    for version in removals:
        if region == "central":
            _delete_retained_version(client, version)
        else:
            client.delete_object(Bucket=BUCKET, **version)
    return {**result, "removedObjectVersions": len(removals)}


def main() -> None:
    """Back up one region through the configured application role and verified TLS."""
    region = os.environ["BACKUP_REGION"]
    if region not in {"west", "central", "east"}:
        raise ValueError("Invalid audit backup region")
    if (
        os.environ.get("PGSSLMODE") != "verify-full"
        or os.environ.get("PGDATABASE") != "ihv_alert_audit"
        or os.environ.get("PGUSER") != "ihv_alert_audit"
    ):
        raise ValueError("Expected the independent audit role and verified PostgreSQL TLS")
    if os.environ.get("PGHOST") not in {
        "ihv-alert-audit-postgres-rw.ihv-cenic.svc",
        "ihv-alert-audit-postgres-east-rw.ihv-cenic.svc",
    }:
        raise ValueError("Unexpected audit backup source")
    os.umask(0o077)
    started = datetime.now(UTC).isoformat()
    name = (
        "alert-audit-"
        + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        + "-"
        + uuid4().hex[:8]
        + ".dump.age"
    )
    with tempfile.TemporaryDirectory() as directory:
        archive = Path(directory) / name
        with closing(
            psycopg2.connect(
                connect_timeout=5, options="-c statement_timeout=120000 -c lock_timeout=5000"
            )
        ) as connection:
            connection.set_session(isolation_level="REPEATABLE READ", readonly=True)
            with connection.cursor() as cursor:
                cursor.execute("set local idle_in_transaction_session_timeout='240s'")
                cursor.execute("set local timezone='UTC'")
                cursor.execute(
                    "select pg_is_in_recovery(), rolsuper, ssl from pg_roles "
                    "join pg_stat_ssl on pid=pg_backend_pid() where rolname=current_user"
                )
                if cursor.fetchone() != (False, False, True):
                    raise ValueError(
                        "Expected a non-superuser TLS connection to the audit writer"
                    )
                cursor.execute("select pg_export_snapshot()")
                snapshot_row = cursor.fetchone()
                if snapshot_row is None:
                    raise ValueError("Audit snapshot export returned no identifier")
                snapshot = snapshot_row[0]
                receipt = table_fingerprints(cursor)
                encrypt_dump(snapshot, Path("/backup-recipient/recipient.txt"), archive)
            connection.rollback()
        with archive.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        receipt.update(
            schema=1,
            startedAt=started,
            completedAt=datetime.now(UTC).isoformat(),
            source="ihv-alert-audit-postgres",
            sourceHost=os.environ["PGHOST"],
            snapshot=snapshot,
            bytes=archive.stat().st_size,
            sha256=checksum,
            recipientSha256=RECIPIENT_SHA256,
            restoreVerified=False,
        )
        client = boto3.client(
            "s3",
            endpoint_url=f"https://s3-{region}.nrp-nautilus.io",
            config=Config(connect_timeout=5, read_timeout=30, retries={"max_attempts": 2}),
        )
        if region == "central":
            client.meta.events.register_first(
                "needs-retry.s3",
                _central_response_retry,
                unique_id="alert-audit-central-retry",
            )
        result = publish(client, archive, receipt, region)
        print(
            json.dumps(
                {k: v for k, v in result.items() if k not in {"restoreQueries", "tables"}},
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
