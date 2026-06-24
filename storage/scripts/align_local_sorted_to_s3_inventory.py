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


@dataclass(frozen=True)
class PrefixMove:
    """One source-to-destination sorted prefix correction."""

    source_prefix: str
    destination_prefix: str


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


def load_local_entries(
    root: Path,
    *,
    folder_structure: str | None,
    include_hidden: bool,
) -> list[ObjectEntry]:
    """Load local entries from a live scan or a captured folder-structure file."""

    if folder_structure:
        return list_folder_structure_entries(
            Path(folder_structure),
            include_hidden=include_hidden,
        )
    return list_local_entries(root, include_hidden=include_hidden)


def list_folder_structure_entries(path: Path, *, include_hidden: bool) -> list[ObjectEntry]:
    """Parse a `find | sed` folder structure capture into file entries."""

    items: list[tuple[int, str]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parsed = parse_folder_structure_line(line)
        if parsed is not None:
            items.append(parsed)

    entries: list[ObjectEntry] = []
    stack: list[str] = []
    for index, (depth, name) in enumerate(items):
        if depth == 0:
            stack = []
            continue
        stack = stack[: depth - 1]
        next_depth = items[index + 1][0] if index + 1 < len(items) else 0
        is_directory = next_depth > depth
        relative = "/".join([*stack, name])
        if is_directory:
            stack.append(name)
            continue
        if should_ignore(relative, include_hidden=include_hidden):
            continue
        entries.append(ObjectEntry(relative, 0))
    return entries


def parse_folder_structure_line(line: str) -> tuple[int, str] | None:
    """Parse one visual folder-tree line into depth and path segment."""

    if line == ".":
        return 0, "."
    marker = "____"
    marker_index = line.rfind(marker)
    if marker_index < 0:
        return None
    return line[:marker_index].count("|"), line[marker_index + len(marker) :]


def should_ignore(relative_path: str, *, include_hidden: bool) -> bool:
    """Return whether a local or S3 path should be skipped during alignment."""

    if include_hidden:
        return False
    name = PurePosixPath(relative_path).name
    return name in IGNORED_NAMES or name.startswith("._")


def load_prefix_moves_from_report(
    report_path: Path,
    *,
    bucket: str,
    root_prefix: str,
) -> list[PrefixMove]:
    """Load applied S3 sorted-prefix moves from a mismatch correction report."""

    payload = json.loads(report_path.read_text(encoding="utf-8"))
    prefix_moves: list[PrefixMove] = []
    seen: set[tuple[str, str]] = set()
    for item in payload.get("syncs", []):
        if not isinstance(item, dict):
            continue
        prefix_move = prefix_move_from_report_sync(
            item,
            bucket=bucket,
            root_prefix=root_prefix,
        )
        if prefix_move is None:
            continue
        key = (prefix_move.source_prefix, prefix_move.destination_prefix)
        if key in seen:
            continue
        seen.add(key)
        prefix_moves.append(prefix_move)
    return prefix_moves


def prefix_move_from_report_sync(
    item: dict[object, object],
    *,
    bucket: str,
    root_prefix: str,
) -> PrefixMove | None:
    """Convert one correction-report sync row into a local prefix move.

    Args:
        item: One `syncs` row from a sorted mismatch correction report.
        bucket: Expected S3 bucket for report URIs.
        root_prefix: Sorted `BLOCKS` root prefix inside the bucket.

    Returns:
        A `PrefixMove` for completed source-to-destination syncs, or `None` for rows that
        were not synced or do not move a prefix.

    Raises:
        ValueError: If a synced row references a non-S3 URI, a different bucket, or a key
            outside `root_prefix`.
    """

    if item.get("status") != "synced":
        return None
    source = s3_uri_to_relative_prefix(
        str(item.get("source_uri") or ""),
        bucket=bucket,
        root_prefix=root_prefix,
    )
    destination = s3_uri_to_relative_prefix(
        str(item.get("destination_uri") or ""),
        bucket=bucket,
        root_prefix=root_prefix,
    )
    if not source or not destination or source == destination:
        return None
    return PrefixMove(source, destination)


def s3_uri_to_relative_prefix(uri: str, *, bucket: str, root_prefix: str) -> str:
    """Convert a report S3 URI into a path relative to the sorted BLOCKS root."""

    if not uri.startswith("s3://"):
        raise ValueError(f"expected s3:// URI in sync report: {uri}")
    body = uri.removeprefix("s3://")
    uri_bucket, _, key = body.partition("/")
    if uri_bucket != bucket:
        raise ValueError(f"sync report bucket {uri_bucket!r} does not match {bucket!r}")
    if not key.startswith(root_prefix):
        raise ValueError(f"sync report URI is outside sorted root: {uri}")
    return key[len(root_prefix) :].strip("/")
