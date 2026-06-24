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
        command = [
            aws_bin,
            "s3api",
            "list-objects-v2",
            "--bucket",
            bucket,
            "--prefix",
            prefix,
            "--output",
            "json",
        ]
        if endpoint_url:
            command[1:1] = ["--endpoint-url", endpoint_url]
        if profile:
            command[1:1] = ["--profile", profile]
        if token:
            command.extend(["--continuation-token", token])
        payload = json.loads(subprocess.check_output(command, text=True))
        for item in payload.get("Contents", []):
            key = str(item.get("Key") or "")
            if key.endswith("/") or not key.startswith(prefix):
                continue
            relative = key[len(prefix) :]
            size = int(item.get("Size") or 0)
            if should_ignore(relative, include_hidden=include_hidden):
                continue
            entries.append(ObjectEntry(relative, size))
        if not payload.get("IsTruncated"):
            break
        token = payload.get("NextContinuationToken")
        if not token:
            break
    return entries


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
        if item.get("status") != "synced":
            continue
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
            continue
        key = (source, destination)
        if key in seen:
            continue
        seen.add(key)
        prefix_moves.append(PrefixMove(source, destination))
    return prefix_moves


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
