"""Verify complete archive inventories through bounded, read-only checksum batches."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time
from typing import Any

_DATABASES = ("chirpstack", "chirpstack_integration", "chirpstack_state")
_HASH = re.compile(r"[0-9a-f]{64}")
_NAME = re.compile(r"[A-Za-z0-9_.-]+\.age")


def _state(path: Path) -> dict[str, int]:
    value = path.lstat()
    if not stat.S_ISREG(value.st_mode):
        raise ValueError(f"Archive file is not regular: {path.name}")
    return {"size": value.st_size, "inode": value.st_ino, "mtime_ns": value.st_mtime_ns}


def _relative(relative: str) -> list[str]:
    parts = relative.split("/")
    if len(parts) != 2 or parts[0] not in _DATABASES or not _NAME.fullmatch(parts[1]):
        raise ValueError("Archive path is invalid")
    return parts


def _path(root: Path, relative: str) -> Path:
    parts = _relative(relative)
    if root.is_symlink() or (root / parts[0]).is_symlink():
        raise ValueError("Archive directory is a symbolic link")
    return root / relative


def _sidecar(path: Path) -> tuple[bytes, dict[str, int]]:
    before = _state(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        content = stream.read(4097)
    if len(content) > 4096 or _state(path) != before:
        raise ValueError("Checksum sidecar changed or is too large")
    return content, before


def capture_inventory(root: Path) -> dict[str, Any]:
    """Read all ciphertext names and checksums without hashing the ciphertext.

    Args:
        root: Archive root with the three database directories.

    Returns:
        A fixed inventory with sizes, file identities and sidecar hashes.

    Raises:
        ValueError: If the archive is empty, unpaired, unsafe or changes during a read.
        OSError: If an archive entry cannot be read.
    """
    if {p.name for p in root.iterdir()} != set(_DATABASES):
        raise ValueError("Archive root must contain only the three database directories")
    entries: dict[str, Path] = {}
    staging = []
    for database in _DATABASES:
        folder = root / database
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError("Archive database directory is invalid")
        for path in folder.iterdir():
            if path.name == ".incoming" and path.is_dir() and not path.is_symlink():
                if any(path.iterdir()):
                    raise ValueError("Archive staging directory contains unfinished data")
                staging.append(f"{database}/.incoming")
            else:
                entries[f"{database}/{path.name}"] = path
    payloads = sorted(name for name in entries if name.endswith(".age"))
    if not payloads or set(entries) != set(payloads) | {p + ".sha256" for p in payloads}:
        raise ValueError("Archive must contain complete ciphertext and checksum pairs")
    if any(not any(p.startswith(database + "/") for p in payloads) for database in _DATABASES):
        raise ValueError("Each archive database must contain a complete checksum pair")
    files = []
    for relative in payloads:
        path = _path(root, relative)
        before = _state(path)
        content, sidecar_state = _sidecar(entries[relative + ".sha256"])
        match = re.fullmatch(rb"([0-9a-fA-F]{64}) [ *]([^\r\n]+)\n?", content)
        if match is None or match[2].decode("ascii") != path.name:
            raise ValueError("Checksum sidecar must name its paired ciphertext")
        if before != _state(path):
            raise ValueError("Ciphertext changed during inventory capture")
        files.append(
            {
                "path": relative,
                "size": before["size"],
                "sha256": match[1].decode("ascii").lower(),
                "state": before,
                "sidecar_state": sidecar_state,
                "sidecar_sha256": hashlib.sha256(content).hexdigest(),
            }
        )
    return {"version": 1, "files": files, "empty_staging_directories": sorted(staging)}


def plan_batches(inventory: dict[str, Any], *, max_bytes: int = 2 * 1024**3) -> dict[str, Any]:
    """Bind the complete inventory to non-overlapping batches with a byte limit.

    Args:
        inventory: Complete inventory from capture_inventory.
        max_bytes: Maximum ciphertext bytes per batch. Oversize files fail closed.

    Returns:
        A content-bound plan with every file assigned once.

    Raises:
        ValueError: If inventory or size limits are invalid.
    """
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("Batch byte limit must be positive")
    if inventory.get("version") != 1 or not inventory.get("files"):
        raise ValueError("Archive inventory is empty or has an unknown version")
    paths = []
    batches: list[dict[str, Any]] = []
    current: dict[str, Any] = {"index": 0, "paths": [], "total_bytes": 0}
    for entry in inventory["files"]:
        path = entry["path"]
        _relative(path)
        size = entry["size"]
        if type(size) is not int or size <= 0 or size > max_bytes:
            raise ValueError("Ciphertext size exceeds the batch limit or is invalid")
        if not _HASH.fullmatch(entry["sha256"]) or not _HASH.fullmatch(
            entry["sidecar_sha256"]
        ):
            raise ValueError("Inventory checksum is invalid")
        for state in (entry["state"], entry["sidecar_state"]):
            if set(state) != {"size", "inode", "mtime_ns"} or any(
                type(v) is not int or v < 0 for v in state.values()
            ):
                raise ValueError("Inventory file identity is invalid")
        if entry["state"]["size"] != size:
            raise ValueError("Inventory file sizes disagree")
        if current["paths"] and current["total_bytes"] + size > max_bytes:
            batches.append(current)
            current = {"index": len(batches), "paths": [], "total_bytes": 0}
        current["paths"].append(path)
        current["total_bytes"] += size
        paths.append(path)
    if paths != sorted(set(paths)):
        raise ValueError("Inventory paths must be unique and sorted")
    if {path.split("/")[0] for path in paths} != set(_DATABASES):
        raise ValueError("Each archive database must contain a complete checksum pair")
    batches.append(current)
    plan = {
        "version": 1,
        "inventory": inventory,
        "max_batch_bytes": max_bytes,
        "batches": batches,
    }
    plan_id = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    return {**plan, "id": plan_id}


def _validate_plan(plan: dict[str, Any]) -> None:
    if plan != plan_batches(plan["inventory"], max_bytes=plan["max_batch_bytes"]):
        raise ValueError("Readback plan does not match its complete fixed inventory")


def verify_batch(root: Path, plan: dict[str, Any], index: int) -> dict[str, Any]:
    """Hash one fixed batch once and compare every file with its frozen checksum.

    Args:
        root: Read-only archive mount.
        plan: Content-bound complete inventory and batch assignments.
        index: Exact batch index to check.

    Returns:
        A receipt bound to the plan, batch and checked file hashes.

    Raises:
        ValueError: If a file, sidecar, plan or checksum differs.
        OSError: If any required file cannot be read.
    """
    started = time.monotonic()
    _validate_plan(plan)
    if type(index) is not int or not 0 <= index < len(plan["batches"]):
        raise ValueError("Readback batch index is invalid")
    entries = {entry["path"]: entry for entry in plan["inventory"]["files"]}
    checked = []
    for relative in plan["batches"][index]["paths"]:
        entry = entries[relative]
        path = _path(root, relative)
        content, sidecar_state = _sidecar(path.with_name(path.name + ".sha256"))
        if (
            sidecar_state != entry["sidecar_state"]
            or hashlib.sha256(content).hexdigest() != entry["sidecar_sha256"]
        ):
            raise ValueError("Checksum sidecar differs from the fixed inventory")
        if _state(path) != entry["state"]:
            raise ValueError("Ciphertext differs from the fixed inventory")
        digest = hashlib.sha256()
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
            opened = os.fstat(stream.fileno())
            if {
                "size": opened.st_size,
                "inode": opened.st_ino,
                "mtime_ns": opened.st_mtime_ns,
            } != entry["state"]:
                raise ValueError("Ciphertext changed before checksum reading")
            for chunk in iter(lambda: stream.read(8 * 1024**2), b""):
                digest.update(chunk)
        if _state(path) != entry["state"] or digest.hexdigest() != entry["sha256"]:
            raise ValueError("Ciphertext changed or its checksum does not match")
        checked.append({"path": relative, "size": entry["size"], "sha256": digest.hexdigest()})
    return {
        "qualified": True,
        "plan_id": plan["id"],
        "batch_index": index,
        "files": checked,
        "elapsed_seconds": time.monotonic() - started,
    }


def qualify_readback(
    plan: dict[str, Any], receipts: list[dict[str, Any]], final_inventory: dict[str, Any]
) -> dict[str, Any]:
    """Require all fixed batches and an unchanged final inventory for full readback.

    Args:
        plan: Complete fixed inventory and batch assignments.
        receipts: Successful receipts for every batch exactly once.
        final_inventory: Fresh inventory after all batches finish.

    Returns:
        Complete file and byte totals only when all checks pass.

    Raises:
        ValueError: If receipts are missing, duplicated, mixed or inconsistent.
    """
    _validate_plan(plan)
    if final_inventory != plan["inventory"]:
        raise ValueError("Final archive inventory differs from the fixed inventory")
    if len(receipts) != len(plan["batches"]):
        raise ValueError("Full readback requires every batch exactly once")
    by_index = {r["batch_index"]: r for r in receipts}
    if set(by_index) != set(range(len(plan["batches"]))):
        raise ValueError("Readback batch indices are missing, duplicated or invalid")
    entries = {
        e["path"]: {k: e[k] for k in ("path", "size", "sha256")}
        for e in plan["inventory"]["files"]
    }
    for batch in plan["batches"]:
        receipt = by_index[batch["index"]]
        expected = [entries[path] for path in batch["paths"]]
        if (
            receipt.get("qualified") is not True
            or receipt["plan_id"] != plan["id"]
            or receipt["files"] != expected
            or not 0 <= receipt["elapsed_seconds"] < 900
        ):
            raise ValueError("Readback receipt does not qualify its assigned fixed batch")
    return {
        "qualified": True,
        "plan_id": plan["id"],
        "batches": len(receipts),
        "files": len(entries),
        "bytes": sum(e["size"] for e in entries.values()),
        "final_inventory_unchanged": True,
    }


def main(argv: list[str] | None = None) -> int:
    """Print inventory, plan, batch receipt or full qualification as JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-code-sha256")
    commands = parser.add_subparsers(dest="command", required=True)
    inventory = commands.add_parser("inventory")
    inventory.add_argument("--root", type=Path, required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--inventory", type=Path, required=True)
    plan.add_argument("--max-bytes", type=int, default=2 * 1024**3)
    verify = commands.add_parser("verify")
    verify.add_argument("--root", type=Path, required=True)
    verify.add_argument("--plan", type=Path, required=True)
    verify.add_argument("--batch", type=int, required=True)
    qualify = commands.add_parser("qualify")
    qualify.add_argument("--plan", type=Path, required=True)
    qualify.add_argument("--final-inventory", type=Path, required=True)
    qualify.add_argument("--receipts", type=Path, nargs="+", required=True)
    args = parser.parse_args(argv)
    try:
        if args.expected_code_sha256:
            digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
            if digest != args.expected_code_sha256:
                raise ValueError("Readback image code differs from the reviewed source")
        if args.command == "inventory":
            result = capture_inventory(args.root)
        elif args.command == "plan":
            result = plan_batches(
                json.loads(args.inventory.read_text()), max_bytes=args.max_bytes
            )
        elif args.command == "verify":
            result = verify_batch(args.root, json.loads(args.plan.read_text()), args.batch)
        else:
            result = qualify_readback(
                json.loads(args.plan.read_text()),
                [json.loads(p.read_text()) for p in args.receipts],
                json.loads(args.final_inventory.read_text()),
            )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
