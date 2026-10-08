"""Capture, encrypt, and verify bounded CVAT backend file backups."""

from __future__ import annotations

import argparse
from contextlib import closing
from datetime import UTC, datetime
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
from typing import Any
import urllib.error
import urllib.request

BUCKET = "ihv-cenic"
PREFIX = "_backups/cvat_backend/periodic/v1/"
RECIPIENT_SHA256 = "ec201459cd413cd0498c4405b747a3757d36e06912749680a3a87e8b1a0e1dc6"
MAX_SOURCE_BYTES = 256 * 1024 * 1024
MAX_ARCHIVE_BYTES = 260 * 1024 * 1024
MAX_ENTRIES = 10_000
RETAINED_BACKUPS = 30
ARCHIVE_NAME = re.compile(
    r"cvat-backend-\d{8}T\d{6}Z-(?:[0-9a-f]{8}|[0-9a-f]{64})\.tar\.gz\.age\Z"
)
ROOTS = {"data", "keys", "logs", "tmp_storage"}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(source: Path) -> list[dict[str, Any]]:
    """Read all backend entries and reject incomplete, changing, or oversized trees."""
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Backend source must be a directory")
    if any((source / name).is_symlink() or not (source / name).is_dir() for name in ROOTS):
        raise ValueError("Backend source lacks required directories")
    records: list[dict[str, Any]] = []
    total = 0

    def fail(error: OSError) -> None:
        raise error

    for base, directories, files in os.walk(source, followlinks=False, onerror=fail):
        directories.sort()
        files.sort()
        for path in [Path(base), *(Path(base) / name for name in files)]:
            metadata = path.lstat()
            if not (stat.S_ISREG(metadata.st_mode) or stat.S_ISDIR(metadata.st_mode)):
                raise ValueError("Backend contains an unsupported entry")
            if len(records) >= MAX_ENTRIES:
                raise ValueError("Backend exceeds the entry limit")
            row: dict[str, Any] = {
                "path": path.relative_to(source).as_posix(),
                "kind": "dir" if path.is_dir() else "file",
                "uid": metadata.st_uid,
                "gid": metadata.st_gid,
                "mode": stat.S_IMODE(metadata.st_mode),
                "mtime_ns": metadata.st_mtime_ns,
            }
            if row["kind"] == "file":
                total += metadata.st_size
                if total > MAX_SOURCE_BYTES:
                    raise ValueError("Backend exceeds the byte limit")
                row.update(size=metadata.st_size, sha256=digest(path))
                after = path.lstat()
                if (
                    metadata.st_ino,
                    metadata.st_size,
                    metadata.st_mtime_ns,
                    metadata.st_ctime_ns,
                ) != (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                    raise ValueError("Backend changed during inventory")
            records.append(row)
        if any((Path(base) / name).is_symlink() for name in directories):
            raise ValueError("Backend contains a linked directory")
    return sorted(records, key=lambda row: row["path"])


def verify_archive(archive: Path) -> list[dict[str, Any]]:
    """Verify archive paths, metadata, and every file without extracting content."""
    if not 0 < archive.stat().st_size <= MAX_ARCHIVE_BYTES:
        raise ValueError("Backend archive exceeds its size limit")
    with tarfile.open(archive, "r:gz") as bundle:
        members: list[tarfile.TarInfo] = []
        payload_size = 0
        for member in bundle:
            payload_size += member.size
            if member.size < 0 or payload_size > MAX_SOURCE_BYTES + 8 * 1024 * 1024:
                raise ValueError("Backend archive exceeds its payload limit")
            if len(members) >= MAX_ENTRIES + 1:
                raise ValueError("Backend archive exceeds its entry limit")
            members.append(member)
        names = [member.name for member in members]
        if len(set(names)) != len(names) or "inventory.json" not in names:
            raise ValueError("Backend archive has duplicate or missing members")
        manifest_member = bundle.getmember("inventory.json")
        if not manifest_member.isfile() or manifest_member.size > 8 * 1024 * 1024:
            raise ValueError("Backend inventory has an invalid size or type")
        stream = bundle.extractfile(manifest_member)
        if stream is None:
            raise ValueError("Backend inventory is missing")
        with stream:
            rows = json.load(stream)
        if not isinstance(rows, list) or not rows or len(rows) > MAX_ENTRIES:
            raise ValueError("Backend inventory has an invalid shape")
        expected = {"inventory.json"}
        total = 0
        paths: set[str] = set()
        for row in rows:
            relative = row["path"]
            path = Path(relative)
            if (
                not isinstance(relative, str)
                or path.is_absolute()
                or ".." in path.parts
                or path.as_posix() != relative
                or relative in paths
            ):
                raise ValueError("Backend inventory contains an unsafe path")
            paths.add(relative)
            name = "backend" if relative == "." else "backend/" + relative
            expected.add(name)
            member = bundle.getmember(name)
            if row["kind"] not in {"dir", "file"}:
                raise ValueError("Backend inventory contains an invalid type")
            if not (member.isdir() if row["kind"] == "dir" else member.isfile()):
                raise ValueError("Backend archive contains an unsafe type")
            if (member.uid, member.gid, member.mode) != (row["uid"], row["gid"], row["mode"]):
                raise ValueError("Backend archive metadata differs")
            if member.pax_headers.get("IHV.mtime_ns") != str(row["mtime_ns"]):
                raise ValueError("Backend archive timestamp differs")
            if row["kind"] == "file":
                total += member.size
                if member.size != row["size"] or total > MAX_SOURCE_BYTES:
                    raise ValueError("Backend archive file size differs or exceeds its limit")
                content = bundle.extractfile(member)
                if content is None:
                    raise ValueError("Backend archive content is missing")
                with content:
                    checksum = hashlib.sha256()
                    for chunk in iter(lambda: content.read(1024 * 1024), b""):
                        checksum.update(chunk)
                    if checksum.hexdigest() != row["sha256"]:
                        raise ValueError("Backend archive content differs")
        if set(names) != expected or "." not in paths or not ROOTS <= paths:
            raise ValueError("Backend archive inventory is incomplete")
        for row in rows:
            if row["path"] != ".":
                parent = Path(row["path"]).parent.as_posix()
                if not any(item["path"] == parent and item["kind"] == "dir" for item in rows):
                    raise ValueError("Backend archive parent is missing")
        return rows


def capture(source: Path, archive: Path) -> list[dict[str, Any]]:
    """Capture a stable file tree and verify it before encryption or publication."""
    if archive.exists() or archive.is_symlink():
        raise FileExistsError("Backend archive already exists")
    before = inventory(source)
    try:
        with tarfile.open(archive, "x:gz", format=tarfile.PAX_FORMAT) as bundle:
            for row in before:
                name = "backend" if row["path"] == "." else "backend/" + row["path"]
                info = tarfile.TarInfo(name)
                info.uid, info.gid, info.mode = row["uid"], row["gid"], row["mode"]
                info.mtime = row["mtime_ns"] // 1_000_000_000
                info.pax_headers = {"IHV.mtime_ns": str(row["mtime_ns"])}
                if row["kind"] == "dir":
                    info.type = tarfile.DIRTYPE
                    bundle.addfile(info)
                else:
                    info.size = row["size"]
                    with (source / row["path"]).open("rb") as stream:
                        bundle.addfile(info, stream)
            encoded = json.dumps(before, sort_keys=True).encode()
            info = tarfile.TarInfo("inventory.json")
            info.mode, info.size = 0o600, len(encoded)
            bundle.addfile(info, io.BytesIO(encoded))
        if before != inventory(source):
            raise ValueError("Backend changed during capture")
        if verify_archive(archive) != before:
            raise ValueError("Backend archive inventory differs")
        return before
    except BaseException:
        archive.unlink(missing_ok=True)
        raise


def restore(
    archive: Path, destination: Path, *, ownership: bool = False
) -> list[dict[str, Any]]:
    """Restore verified bytes and metadata into a new isolated directory."""
    rows = verify_archive(archive)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Backend restore destination already exists")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
        stage = Path(directory) / "backend"
        stage.mkdir()
        with tarfile.open(archive, "r:gz") as bundle:
            for row in sorted(
                rows, key=lambda item: (len(Path(item["path"]).parts), item["path"])
            ):
                target = stage / row["path"]
                if row["kind"] == "dir":
                    target.mkdir(exist_ok=True)
                else:
                    member = bundle.extractfile("backend/" + row["path"])
                    if member is None:
                        raise ValueError("Backend restore content is missing")
                    with member, target.open("xb") as output:
                        shutil.copyfileobj(member, output)
        for row in sorted(rows, key=lambda item: len(Path(item["path"]).parts), reverse=True):
            target = stage / row["path"]
            if ownership:
                os.chown(target, row["uid"], row["gid"])
            os.chmod(target, row["mode"])
            os.utime(target, ns=(row["mtime_ns"], row["mtime_ns"]))
        actual = inventory(stage)
        if not ownership:
            actual = [
                dict(row, uid=expected["uid"], gid=expected["gid"])
                for row, expected in zip(actual, rows, strict=True)
            ]
        if actual != rows:
            raise ValueError("Restored backend differs from its inventory")
        stage.rename(destination)
    return rows


def encrypt(archive: Path, recipient: Path, destination: Path) -> None:
    """Encrypt with the existing recipient and remove partial output on failure."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Backend ciphertext already exists")
    if hashlib.sha256(recipient.read_bytes()).hexdigest() != RECIPIENT_SHA256:
        raise ValueError("Unexpected backend recovery recipient")
    try:
        result = subprocess.run(
            ["age", "-R", str(recipient), "-o", str(destination), str(archive)],
            capture_output=True,
            timeout=180,
            check=False,
        )
        if (
            result.returncode
            or result.stderr
            or not 0 < destination.stat().st_size <= MAX_ARCHIVE_BYTES
        ):
            raise ValueError("Backend encryption failed")
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def verify_object(client: Any, key: str, version: str, expected: bytes | Path) -> None:
    expected_size = len(expected) if isinstance(expected, bytes) else expected.stat().st_size
    expected_hash = (
        hashlib.sha256(expected).hexdigest()
        if isinstance(expected, bytes)
        else digest(expected)
    )
    checksum, size = hashlib.sha256(), 0
    with closing(client.get_object(Bucket=BUCKET, Key=key, VersionId=version)["Body"]) as body:
        for chunk in iter(lambda: body.read(1024 * 1024), b""):
            size += len(chunk)
            if size > expected_size:
                raise ValueError("Backend regional readback exceeds its size")
            checksum.update(chunk)
    if size != expected_size or checksum.hexdigest() != expected_hash:
        raise ValueError("Backend regional readback differs")


def retention_plan(versions: list[dict[str, Any]], current: str) -> list[dict[str, str]]:
    groups: dict[str, list[dict[str, str]]] = {}
    latest: dict[str, set[str]] = {}
    for version in versions:
        key = version["Key"]
        if not key.startswith(PREFIX) or version.get("VersionId") in {None, "null"}:
            continue
        name = key.removeprefix(PREFIX)
        archive = name.removesuffix(".receipt.json")
        if not ARCHIVE_NAME.fullmatch(archive):
            continue
        groups.setdefault(archive, []).append({"Key": key, "VersionId": version["VersionId"]})
        if version.get("IsLatest"):
            latest.setdefault(archive, set()).add(name.removeprefix(archive))
    complete = {name for name, suffixes in latest.items() if suffixes == {"", ".receipt.json"}}
    if current not in complete:
        raise ValueError("Current verified backend pair is missing")
    keep = {current, *sorted(complete - {current}, reverse=True)[: RETAINED_BACKUPS - 1]}
    return [version for name in sorted(complete - keep) for version in groups[name]]


def publish(
    client: Any, archive: Path, rows: list[dict[str, Any]], region: str
) -> dict[str, Any]:
    """Verify an exact private version before receipt publication and scoped retention."""
    if region not in {"west", "central", "east"} or not ARCHIVE_NAME.fullmatch(archive.name):
        raise ValueError("Invalid backend destination or archive name")
    checksum = digest(archive)
    if archive.name.rsplit("-", 1)[-1].removesuffix(".tar.gz.age") != checksum:
        raise ValueError("Backend ciphertext name must match its complete SHA-256")
    if client.get_bucket_versioning(Bucket=BUCKET).get("Status") != "Enabled":
        raise ValueError("Backend destination versioning is not enabled")
    key = PREFIX + archive.name
    with archive.open("rb") as body:
        stored = client.put_object(
            Bucket=BUCKET, Key=key, Body=body, ACL="private", IfNoneMatch="*"
        )
    version = stored.get("VersionId")
    if not version or version == "null":
        raise ValueError("Backend archive has no version identity")
    verify_object(client, key, version, archive)
    try:
        with urllib.request.urlopen(
            urllib.request.Request(
                f"https://s3-{region}.nrp-nautilus.io/{BUCKET}/{key}", method="HEAD"
            ),
            timeout=10,
        ):
            raise ValueError("Backend archive permits anonymous access")
    except urllib.error.HTTPError as error:
        try:
            if error.code != 403:
                raise ValueError("Backend archive privacy is unverified") from error
        finally:
            error.close()
    receipt = {
        "schema": 1,
        "sourceClaim": "cvat-backend-data-west-v1",
        "region": region,
        "key": key,
        "versionId": version,
        "bytes": archive.stat().st_size,
        "sha256": digest(archive),
        "recipientSha256": RECIPIENT_SHA256,
        "inventorySha256": hashlib.sha256(
            json.dumps(rows, sort_keys=True).encode()
        ).hexdigest(),
        "files": sum(row["kind"] == "file" for row in rows),
        "sourceBytes": sum(row.get("size", 0) for row in rows),
        "completedAt": datetime.now(UTC).isoformat(),
        "applicationRestoreVerified": False,
    }
    encoded = json.dumps(receipt, sort_keys=True).encode()
    result = client.put_object(
        Bucket=BUCKET, Key=key + ".receipt.json", Body=encoded, ACL="private", IfNoneMatch="*"
    )
    receipt_version = result.get("VersionId")
    if not receipt_version or receipt_version == "null":
        raise ValueError("Backend receipt has no version identity")
    verify_object(client, key + ".receipt.json", receipt_version, encoded)
    versions = [
        version
        for page in client.get_paginator("list_object_versions").paginate(
            Bucket=BUCKET, Prefix=PREFIX
        )
        for version in page.get("Versions", [])
    ]
    for item in retention_plan(versions, archive.name):
        client.delete_object(Bucket=BUCKET, **item)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    subparsers.add_parser("backup")
    recovery = subparsers.add_parser("restore")
    recovery.add_argument("archive", type=Path)
    recovery.add_argument("destination", type=Path)
    recovery.add_argument("--ownership", action="store_true")
    arguments = parser.parse_args()
    os.umask(0o077)
    if arguments.action == "restore":
        rows = restore(arguments.archive, arguments.destination, ownership=arguments.ownership)
        print(
            json.dumps(
                {
                    "restoredFiles": sum(row["kind"] == "file" for row in rows),
                    "ownership": arguments.ownership,
                }
            )
        )
        return
    import boto3
    from botocore.config import Config

    region = os.environ["BACKUP_REGION"]
    if region not in {"west", "central", "east"}:
        raise ValueError("Invalid backend backup region")
    client = boto3.client(
        "s3",
        endpoint_url=f"https://s3-{region}.nrp-nautilus.io",
        config=Config(
            connect_timeout=5,
            read_timeout=30,
            retries={"max_attempts": 2},
            s3={"addressing_style": "path"},
        ),
    )
    with tempfile.TemporaryDirectory() as directory:
        archive = Path(directory) / "backend.tar.gz"
        print(json.dumps({"stage": "capture", "region": region}), flush=True)
        rows = capture(Path("/source"), archive)
        ciphertext = Path(directory) / "ciphertext.age"
        print(json.dumps({"stage": "encrypt", "region": region}), flush=True)
        encrypt(archive, Path("/backup-recipient/recipient.txt"), ciphertext)
        name = (
            "cvat-backend-"
            + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            + "-"
            + digest(ciphertext)
            + ".tar.gz.age"
        )
        ciphertext = ciphertext.rename(Path(directory) / name)
        print(json.dumps({"stage": "publish", "region": region}), flush=True)
        print(json.dumps(publish(client, ciphertext, rows, region), sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # SDK exception bodies can include request credentials. Report only the type.
        print(json.dumps({"status": "failed", "errorType": type(error).__name__}), flush=True)
        raise SystemExit(1) from None
