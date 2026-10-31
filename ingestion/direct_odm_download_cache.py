"""Restore selected partial download caches to the original member layout."""

from __future__ import annotations

import base64
import filecmp
import gzip
import json
import os
import sys
from pathlib import Path
from collections.abc import Mapping, Sequence


def _validate_recovery_path(path: Path) -> None:
    """Reject symbolic links and non-directory ancestors before any cache move."""
    if any(component.is_symlink() for component in (path, *path.parents)):
        raise ValueError("Recovery paths must not contain symbolic links")
    if any(parent.exists() and not parent.is_dir() for parent in path.parents):
        raise ValueError("Recovery destination parent must be a directory")


def normalize_cache(
    workdir: Path, members: Mapping[str, int], quarantine: Path
) -> dict[str, int]:
    """Preserve bytes while restoring flat files and retaining interrupted fragments.

    The caller must first stop every writer for this exact workdir. Members contain only
    validated, unique root image basenames from the immutable spectral selection.
    """
    _validate_recovery_path(workdir)
    _validate_recovery_path(quarantine)
    if (
        workdir.resolve() == quarantine.resolve()
        or workdir.resolve() in quarantine.resolve().parents
    ):
        raise ValueError("Quarantine must remain outside the product workspace")
    for name, member in members.items():
        if (
            not name
            or Path(name).name != name
            or name in {".", ".."}
            or type(member) is not int
            or member < 0
        ):
            raise ValueError("Invalid selected cache identity")
    roots = [
        workdir / "images",
        *(workdir / f"member-{i}" / "images" for i in sorted(set(members.values()))),
    ]
    actions: list[tuple[Path, Path, str]] = []
    for root in roots:
        if root.is_symlink() or root.parent.is_symlink():
            raise ValueError("Cache directories must not be symbolic links")
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                raise ValueError("Cache files must not be symbolic links")
            if path.is_dir():
                raise ValueError("Selected root images must not have nested directories")
            if not path.is_file():
                raise ValueError("Unexpected cache file type")
            if path.name not in members:
                if not path.name.endswith(".partial"):
                    raise ValueError("Unrecognized scratch image file")
                target = quarantine / "fragments" / path.relative_to(workdir)
                if target.exists():
                    raise ValueError("Retained fragment already exists")
                actions.append((path, target, "fragment"))
            elif root == workdir / "images":
                target = workdir / f"member-{members[path.name]}" / "images" / path.name
                if (
                    target.parent.is_symlink()
                    or target.parent.parent.is_symlink()
                    or target.is_symlink()
                ):
                    raise ValueError("Cache destination must not be a symbolic link")
                if target.exists():
                    if not target.is_file() or not filecmp.cmp(path, target, shallow=False):
                        raise ValueError("Selected cache copies differ")
                    target = quarantine / "duplicates" / path.name
                    if target.exists():
                        raise ValueError("Retained duplicate already exists")
                    actions.append((path, target, "duplicate"))
                else:
                    actions.append((path, target, "restored"))
            elif root != workdir / f"member-{members[path.name]}" / "images":
                raise ValueError("Selected cache file belongs to another member")
    result = {"restored": 0, "fragment": 0, "duplicate": 0, "bytes_preserved": 0}
    for _, target, _ in actions:
        _validate_recovery_path(target)
    # Validate the full layout before the first move. Rename stays on the same scratch PVC.
    for source, target, kind in actions:
        stat = source.stat()
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)
        after = target.stat()
        if (stat.st_ino, stat.st_size, stat.st_mtime_ns) != (
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise RuntimeError("Cache file identity changed during recovery")
        result[kind] += 1
        result["bytes_preserved"] += stat.st_size
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Run the standard-library init payload with bounded encoded mapping arguments."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 3:
        raise ValueError("Cache recovery requires paths and a selected image mapping")
    uid = os.environ.get("POD_UID", "")
    if not uid or Path(uid).name != uid or uid in {".", ".."}:
        raise ValueError("Cache recovery requires a Pod identity")
    members = json.loads(gzip.decompress(base64.b64decode("".join(args[2:]), validate=True)))
    if not isinstance(members, dict):
        raise ValueError("The selected image mapping must be an object")
    result = normalize_cache(Path(args[0]), members, Path(args[1]) / uid)
    print(json.dumps({"status": "cache_normalized", **result}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
