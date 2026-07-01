"""Load local and S3 inventories for local sorted-storage alignment."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import subprocess


DEFAULT_S3_ROOT = "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
IGNORED_NAMES = {".DS_Store", ".gitkeep"}


@dataclass(frozen=True)
class ObjectEntry:
    """One S3 object or local file entry relative to the sorted BLOCKS root."""

    relative_path: str
    size: int

    @property
    def name(self) -> str:
        """Return the file name used for S3/local candidate matching."""

        return PurePosixPath(self.relative_path).name


def resolve_blocks_root(path: Path) -> Path:
    """Accept either `_sorted_data` or `_sorted_data/BLOCKS` and return the BLOCKS root."""

    if path.name == "BLOCKS":
        return path
    blocks = path / "BLOCKS"
    if blocks.is_dir():
        return blocks
    return path


def parse_s3_uri(uri: str) -> tuple[str, str]:
    """Split an S3 URI into bucket and normalized prefix."""

    if not uri.startswith("s3://"):
        raise ValueError(f"expected s3:// URI: {uri}")
    body = uri.removeprefix("s3://")
    bucket, _, prefix = body.partition("/")
    if not bucket:
        raise ValueError(f"missing bucket in S3 URI: {uri}")
    prefix = prefix.strip("/")
    if prefix:
        prefix += "/"
    return bucket, prefix


def list_s3_entries(
    aws_bin: str,
    bucket: str,
    prefix: str,
    *,
    endpoint_url: str | None,
    profile: str | None,
    include_hidden: bool,
) -> list[ObjectEntry]:
    """List S3 objects under the sorted root as relative object entries."""

    entries: list[ObjectEntry] = []
    token: str | None = None
    while True:
        command = list_s3_objects_command(
            aws_bin,
            bucket,
            prefix,
            endpoint_url=endpoint_url,
            profile=profile,
            continuation_token=token,
        )
        payload = json.loads(subprocess.check_output(command, text=True))
        entries.extend(
            object_entries_from_s3_page(
                payload,
                prefix,
                include_hidden=include_hidden,
            )
        )
        if not payload.get("IsTruncated"):
            break
        token = payload.get("NextContinuationToken")
        if not token:
            break
    return entries


def object_entries_from_s3_page(
    payload: dict[str, object],
    prefix: str,
    *,
    include_hidden: bool,
) -> list[ObjectEntry]:
    """Extract sorted-root object entries from one S3 list response.

    Args:
        payload: Decoded `list-objects-v2` JSON response.
        prefix: S3 root prefix that entries must live under.
        include_hidden: Whether ignored macOS/helper files should be retained.

    Returns:
        Object entries relative to `prefix`, excluding folder markers and out-of-root keys.
    """

    entries: list[ObjectEntry] = []
    contents = payload.get("Contents", [])
    if not isinstance(contents, list):
        return entries
    for item in contents:
        if not isinstance(item, dict):
            continue
        key = str(item.get("Key") or "")
        if key.endswith("/") or not key.startswith(prefix):
            continue
        relative = key[len(prefix) :]
        size = int(item.get("Size") or 0)
        if should_ignore(relative, include_hidden=include_hidden):
            continue
        entries.append(ObjectEntry(relative, size))
    return entries


def list_s3_objects_command(
    aws_bin: str,
    bucket: str,
    prefix: str,
    *,
    endpoint_url: str | None,
    profile: str | None,
    continuation_token: str | None,
) -> list[str]:
    """Build the AWS CLI command used to list one page of sorted S3 objects.

    Args:
        aws_bin: AWS CLI executable path or name.
        bucket: S3 bucket to query.
        prefix: S3 prefix to list.
        endpoint_url: Optional S3-compatible endpoint override.
        profile: Optional AWS profile name.
        continuation_token: Optional pagination token from a prior response.

    Returns:
        Argument vector suitable for `subprocess.check_output`.
    """

    command = [aws_bin]
    if profile:
        command.extend(["--profile", profile])
    if endpoint_url:
        command.extend(["--endpoint-url", endpoint_url])
    command.extend(
        [
            "s3api",
            "list-objects-v2",
            "--bucket",
            bucket,
            "--prefix",
            prefix,
            "--output",
            "json",
        ]
    )
    if continuation_token:
        command.extend(["--continuation-token", continuation_token])
    return command


def list_local_entries(root: Path, *, include_hidden: bool) -> list[ObjectEntry]:
    """Scan the local BLOCKS tree into relative file entries."""

    entries: list[ObjectEntry] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if should_ignore(relative, include_hidden=include_hidden):
            continue
        entries.append(ObjectEntry(relative, path.stat().st_size))
    return entries


def should_ignore(relative_path: str, *, include_hidden: bool) -> bool:
    """Return whether a local or S3 path should be skipped during alignment."""

    if include_hidden:
        return False
    name = PurePosixPath(relative_path).name
    return name in IGNORED_NAMES or name.startswith("._")
