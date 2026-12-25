"""Stage immutable pairs on the registry claim. The publisher sends this module on stdin."""

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

FILES = ("cluster-node-exclusions.json.gz", "cluster-node-consumers.json.gz")


def generation(files: dict[str, bytes]) -> str:
    """Identify the exact bytes and paths independently of their send order."""

    if set(files) != set(FILES):
        raise ValueError("Expected both registry files")
    hashes = [hashlib.sha256(files[name]).hexdigest() for name in FILES]
    return hashlib.sha256(json.dumps(hashes).encode()).hexdigest()


def current(root: Path) -> str | None:
    """Read the single pointer shared by both mounted paths."""

    link = root / "current"
    if not link.is_symlink() and not link.exists():
        return None
    target = os.readlink(link)
    if not re.fullmatch("[a-f0-9]{64}", target):
        raise ValueError("Unexpected registry target")
    return target


def verify(root: Path, identity: str) -> None:
    """Fail closed on missing, substituted or damaged files."""

    if not re.fullmatch("[a-f0-9]{64}", identity) or (root / identity).is_symlink():
        raise ValueError("Unexpected generation")
    paths = {name: root / identity / name for name in FILES}
    if (
        any(p.is_symlink() for p in paths.values())
        or generation({name: p.read_bytes() for name, p in paths.items()}) != identity
    ):
        raise ValueError("Published registry differs from the checked files")


def stage(root: Path, files: dict[str, bytes]) -> str:
    """Prepare and verify a pair. Existing readers keep their original target."""

    identity = generation(files)
    with (root / ".publish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for name in FILES:
            destination = root / name
            target = f"current/{name}"
            if destination.is_symlink():
                if os.readlink(destination) != target:
                    raise ValueError("Unexpected registry link")
            elif destination.exists():
                raise ValueError("Refusing to replace an unmanaged file")
            else:
                destination.symlink_to(target)
        if not (root / identity).exists():
            with tempfile.TemporaryDirectory(dir=root) as work:
                pair = Path(work) / "pair"
                pair.mkdir(mode=0o755)
                for name in FILES:
                    (pair / name).write_bytes(files[name])
                    (pair / name).chmod(0o444)
                pair.chmod(0o755)
                pair.rename(root / identity)
        verify(root, identity)
    return identity


def activate(root: Path, identity: str, expected: str | None) -> None:
    """Switch the pair only if another writer has not moved the pointer."""

    with (root / ".publish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if current(root) != expected:
            raise ValueError("Registry changed since staging")
        verify(root, identity)
        with tempfile.TemporaryDirectory(dir=root) as work:
            link = Path(work) / "next"
            link.symlink_to(identity)
            link.replace(root / "current")
        if generation({name: (root / name).read_bytes() for name in FILES}) != identity:
            raise ValueError("Readback failed")
