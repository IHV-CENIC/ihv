"""Create and restore verified, content-addressed direct-ODM state snapshots."""

from __future__ import annotations

import argparse
from contextlib import closing
import io
import json
import os
from pathlib import Path
import re
import shutil
import tarfile
import tempfile
from typing import Any

from common.io.file_hashes import sha256_file


STATE_PATHS = (
    "direct-odm-batch-approval.json",
    "direct-odm-batch-latest.json",
    "direct-odm-batch",
)
MAX_SOURCE_BYTES = 128 * 1024 * 1024
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
RETAINED_VERSIONS = 30
ARCHIVE_NAME = re.compile(r"[0-9a-f]{64}\.tar\Z")


def _walk_error(error: OSError) -> None:
    """Reject incomplete directory enumeration instead of silently omitting history."""
    raise error


def inventory(source: Path) -> list[dict[str, Any]]:
    """Hash the complete required state set, rejecting links and missing roots."""
    files: list[Path] = []
    for name in STATE_PATHS:
        root = source / name
        if root.is_symlink() or not root.exists():
            raise ValueError(f"Missing or linked state root: {name}")
        if root.is_file():
            files.append(root)
        else:
            for base, directories, names in os.walk(
                root, followlinks=False, onerror=_walk_error
            ):
                if any((Path(base) / child).is_symlink() for child in directories):
                    raise ValueError("Linked state directory")
                files.extend(Path(base) / child for child in names)
    records = []
    for path in sorted(files):
        if path.name == ".DS_Store" or path.name.startswith("._"):
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError("State contains a nonregular file")
        records.append(
            {
                "path": path.relative_to(source).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    return records


def snapshot(source: Path, archive: Path) -> dict[str, Any]:
    """Write a deterministic archive only if the complete source stays unchanged."""
    before = inventory(source)
    if len(before) > 10_000 or sum(record["bytes"] for record in before) > MAX_SOURCE_BYTES:
        raise ValueError("Source exceeds the 128 MiB or 10,000-file backup limit")
    manifest = {"schema": 1, "files": before}
    encoded = json.dumps(manifest, sort_keys=True).encode()
    with tarfile.open(archive, "w") as bundle:
        for record in before:
            path = source / record["path"]
            info = tarfile.TarInfo(record["path"])
            info.size = record["bytes"]
            info.mode = 0o600
            with path.open("rb") as stream:
                bundle.addfile(info, stream)
        info = tarfile.TarInfo("manifest.json")
        info.size = len(encoded)
        info.mode = 0o600
        bundle.addfile(info, io.BytesIO(encoded))
    if before != inventory(source):
        raise RuntimeError("Source changed during snapshot; retry without publishing")
    if archive.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("Archive exceeds the 256 MiB backup limit")
    with tempfile.TemporaryDirectory() as directory:
        restore(archive, Path(directory) / "verified")
    return manifest


def restore(archive: Path, destination: Path) -> dict[str, Any]:
    """Verify every member before atomically publishing to a new restore directory."""
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        stage = Path(temporary) / "state"
        stage.mkdir()
        with tarfile.open(archive) as bundle:
            members = bundle.getmembers()
            names = [member.name for member in members]
            if len(names) != len(set(names)):
                raise ValueError("Duplicate archive paths")
            for member in members:
                path = Path(member.name)
                if not member.isfile() or path.is_absolute() or ".." in path.parts:
                    raise ValueError("Unsafe archive member")
                stream = bundle.extractfile(member)
                if stream is None:
                    raise ValueError("Missing archive content")
                with stream:
                    target = stage / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as output:
                        shutil.copyfileobj(stream, output)
            manifest = json.loads((stage / "manifest.json").read_text())
            if manifest.get("schema") != 1 or inventory(stage) != manifest["files"]:
                raise ValueError("Snapshot manifest or content mismatch")
            expected = {record["path"] for record in manifest["files"]} | {"manifest.json"}
            if set(names) != expected:
                raise ValueError("Unexpected archive members")
        stage.rename(destination)
    return manifest


def retain_versions(destination: str, current: str, client: Any = None) -> None:
    """Keep the verified current archive and the newest 29 other owned versions."""
    if destination.startswith("s3://"):
        bucket, prefix = destination[5:].split("/", 1)
        prefix = prefix.rstrip("/") + "/"
        current_key = current.removeprefix(f"s3://{bucket}/")
        current_head = client.head_object(Bucket=bucket, Key=current_key)
        current_version = current_head.get("VersionId", "null")
        versions = []
        for page in client.get_paginator("list_object_versions").paginate(
            Bucket=bucket, Prefix=prefix
        ):
            for version in page.get("Versions", []):
                if ARCHIVE_NAME.fullmatch(version["Key"].removeprefix(prefix)):
                    versions.append(version)
        pinned = [
            version
            for version in versions
            if version["Key"] == current_key and version["VersionId"] == current_version
        ]
        if len(pinned) != 1:
            raise ValueError("Verified S3 version missing from retention inventory")
        older = sorted(
            (version for version in versions if version not in pinned),
            key=lambda version: version["LastModified"],
            reverse=True,
        )
        for version in older[RETAINED_VERSIONS - 1 :]:
            client.delete_object(
                Bucket=bucket, Key=version["Key"], VersionId=version["VersionId"]
            )
    else:
        root = Path(destination)
        pinned_path = Path(current)
        if (
            pinned_path.parent.resolve() != root.resolve()
            or not pinned_path.is_file()
            or pinned_path.is_symlink()
        ):
            raise ValueError("Verified local archive missing before retention")
        older_paths = sorted(
            (
                path
                for path in root.iterdir()
                if path != pinned_path
                and ARCHIVE_NAME.fullmatch(path.name)
                and path.is_file()
                and not path.is_symlink()
            ),
            key=lambda path: path.stat().st_mtime_ns,
            reverse=True,
        )
        for path in older_paths[RETAINED_VERSIONS - 1 :]:
            path.unlink()


def publish(archive: Path, destination: str, client: Any = None) -> str:
    """Publish one snapshot and verify a full independent destination readback."""
    digest = sha256_file(archive)
    name = digest + ".tar"
    with tempfile.TemporaryDirectory() as directory:
        readback = Path(directory) / name
        if destination.startswith("s3://"):
            from botocore.exceptions import ClientError

            bucket, prefix = destination[5:].split("/", 1)
            key = prefix.rstrip("/") + "/" + name
            try:
                client.head_object(Bucket=bucket, Key=key)
            except ClientError as error:
                if error.response["Error"]["Code"] not in {"404", "NoSuchKey", "NotFound"}:
                    raise
                client.upload_file(str(archive), bucket, key)
            client.download_file(bucket, key, str(readback))
            location = f"s3://{bucket}/{key}"
        else:
            root = Path(destination)
            root.mkdir(parents=True, exist_ok=True)
            target = root / name
            if not target.exists():
                with tempfile.NamedTemporaryFile(dir=root, delete=False) as output:
                    pending = Path(output.name)
                    try:
                        with archive.open("rb") as source:
                            shutil.copyfileobj(source, output)
                        output.flush()
                        os.fsync(output.fileno())
                        pending.replace(target)
                    finally:
                        pending.unlink(missing_ok=True)
            shutil.copyfile(target, readback)
            location = str(target)
        if sha256_file(readback) != digest:
            raise ValueError("Destination readback hash mismatch")
        restore(readback, Path(directory) / "restored")
    return location


def verify_catalog(destination: Path, connection: Any) -> dict[str, int]:
    """Compare restored approvals with published catalog records using read-only SQL."""
    approval = json.loads((destination / STATE_PATHS[0]).read_text())
    completed = 0
    failed = 0
    with connection.cursor() as cursor:
        for candidate in approval["candidates"]:
            state = candidate["execution"]["state"]
            if state not in {"completed", "failed"}:
                raise ValueError("Approval has unfinished work; inspect before recovery")
            cursor.execute(
                "select record from gis.map_catalog_datasets "
                "where record->>'source_set_id' = %s and record->>'source' = 'derived'",
                (candidate["dataset_id"],),
            )
            records = [row[0] for row in cursor.fetchall()]
            if state == "completed":
                if (
                    len(records) != 1
                    or records[0].get("processing_state") != "published"
                    or not records[0].get("public_asset_uri")
                ):
                    raise ValueError("Completed approval does not match published catalog")
                completed += 1
            else:
                if records:
                    raise ValueError("Failed approval has a derived catalog record")
                failed += 1
    return {"completed_catalog_matches": completed, "failed_preserved": failed}


def main() -> None:
    """Back up the read-only source or restore an explicitly selected archive."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("backup", "restore"))
    parser.add_argument("source")
    parser.add_argument("destination")
    parser.add_argument("--verify-catalog", action="store_true")
    args = parser.parse_args()
    if args.mode == "restore":
        manifest = restore(Path(args.source), Path(args.destination))
        result = {"restored_files": len(manifest["files"])}
        if args.verify_catalog:
            import psycopg2

            with closing(
                psycopg2.connect(
                    host=os.environ.get("POSTGRES_HOST", "map-postgis"),
                    dbname=os.environ["POSTGRES_DB"],
                    user=os.environ["POSTGRES_USER"],
                    password=os.environ["POSTGRES_PASSWORD"],
                    sslmode="require",
                    connect_timeout=10,
                    options="-c default_transaction_read_only=on -c statement_timeout=10000",
                )
            ) as connection:
                result.update(verify_catalog(Path(args.destination), connection))
        print(json.dumps(result))
        return
    if args.verify_catalog:
        parser.error("--verify-catalog applies only to restore")
    client = None
    if args.destination.startswith("s3://"):
        import boto3

        client = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])
    with tempfile.TemporaryDirectory() as directory:
        archive = Path(directory) / "snapshot.tar"
        manifest = snapshot(Path(args.source), archive)
        location = publish(archive, args.destination, client)
        retain_versions(args.destination, location, client)
        print(
            json.dumps(
                {
                    "location": location,
                    "sha256": sha256_file(archive),
                    "files": len(manifest["files"]),
                    "bytes": sum(record["bytes"] for record in manifest["files"]),
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
