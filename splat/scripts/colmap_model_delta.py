"""Create and restore byte-exact COLMAP models using the native delta format."""

from __future__ import annotations

import argparse
from ctypes import CDLL, get_errno
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from struct import Struct
import sys
from tempfile import TemporaryDirectory
from typing import TypedDict, cast

from splat.scripts.colmap_checkpoint_files import FileReceipt, copy_verified, digest


_REQUIRED_MODELS = {"cameras.bin", "images.bin", "points3D.bin"}
_MODEL_NAMES = _REQUIRED_MODELS | {"frames.bin", "rigs.bin"}
_BLOCK = 4096
_CHUNK = 8 * 2**20
_HEADER = b"IHV-MODEL-DELTA-1\n"
_RECORD = Struct("<QI")
_FORMAT = "native-model-delta-v1"
_READY = "exact_native_model_delta_ready"
_AT_FDCWD = -100
_RENAME_NOREPLACE = 1
_RENAME_EXCL = 4


class PatchReceipt(TypedDict):
    """Byte counts and SHA-256 hashes for one model file and its patch."""

    base_sha256: str
    base_bytes: int
    sha256: str
    bytes: int
    patch: str
    patch_sha256: str
    patch_bytes: int
    changed_bytes: int
    ranges: int


class DeltaReceipt(TypedDict):
    """Ready marker for a complete native model delta."""

    format: str
    files: dict[str, PatchReceipt]
    block_bytes: int
    status: str
    native_model_bytes: int
    patch_bytes: int


class RestoreReceipt(TypedDict):
    """File hashes and lengths of the restored model."""

    status: str
    files: dict[str, FileReceipt]


def _require_unused(destination: Path) -> None:
    if os.path.lexists(destination):
        raise FileExistsError(destination)


def _file_state(path: Path) -> tuple[int, int, int, int, int]:
    metadata = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError(f"Expected a regular file at {path}")
    return (
        metadata.st_size,
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def _rename_exclusive(staged: Path, destination: Path) -> None:
    source, target = os.fsencode(staged), os.fsencode(destination)
    if b"\0" in source or b"\0" in target:
        raise ValueError("Model delta paths must not contain a NUL byte")
    library = CDLL(None, use_errno=True)
    if sys.platform == "linux":
        result = library.renameat2(_AT_FDCWD, source, _AT_FDCWD, target, _RENAME_NOREPLACE)
    elif sys.platform == "darwin":
        result = library.renamex_np(source, target, _RENAME_EXCL)
    else:
        raise NotImplementedError("Exclusive directory publication requires Linux or macOS")
    if result != 0:
        code = get_errno()
        raise OSError(code, os.strerror(code), destination)


def _write_patch(base: Path, model: Path, patch: Path) -> PatchReceipt:
    base_state, model_state = _file_state(base), _file_state(model)
    base_hash, model_hash = sha256(), sha256()
    changed = count = offset = 0
    with base.open("rb") as original, model.open("rb") as updated, patch.open("xb") as output:
        output.write(_HEADER)
        while True:
            old, new = original.read(_CHUNK), updated.read(_CHUNK)
            if not old and not new:
                break
            base_hash.update(old)
            model_hash.update(new)
            if old != new:
                for start in range(0, len(new), _BLOCK):
                    payload = new[start : start + _BLOCK]
                    if payload != old[start : start + _BLOCK]:
                        output.write(_RECORD.pack(offset + start, len(payload)))
                        output.write(payload)
                        changed += len(payload)
                        count += 1
            offset += _CHUNK
    if _file_state(base) != base_state or _file_state(model) != model_state:
        raise ValueError(f"Model input changed while generating {patch.name}")
    return {
        "base_sha256": base_hash.hexdigest(),
        "base_bytes": base_state[0],
        "sha256": model_hash.hexdigest(),
        "bytes": model_state[0],
        "patch": patch.name,
        "patch_sha256": digest(patch),
        "patch_bytes": patch.stat().st_size,
        "changed_bytes": changed,
        "ranges": count,
    }


def create_checkpoint(
    base: Path | str, model: Path | str, destination: Path | str
) -> DeltaReceipt:
    """Publish the native patch files and ready receipt at an unused destination."""
    base, model, destination = Path(base), Path(model), Path(destination)
    _require_unused(destination)
    names = {path.name for path in model.iterdir() if path.is_file()}
    if not _REQUIRED_MODELS <= names <= _MODEL_NAMES:
        raise ValueError("The model must contain the three required COLMAP files")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".colmap-delta-", dir=destination.parent) as scratch:
        staged = Path(scratch) / "package"
        staged.mkdir()
        files = {
            name: _write_patch(base / name, model / name, staged / (name + ".patch"))
            for name in sorted(names)
        }
        receipt: DeltaReceipt = {
            "format": _FORMAT,
            "files": files,
            "block_bytes": _BLOCK,
            "status": _READY,
            "native_model_bytes": sum(entry["bytes"] for entry in files.values()),
            "patch_bytes": sum(entry["patch_bytes"] for entry in files.values()),
        }
        (staged / "ready.json").write_text(json.dumps(receipt, indent=2) + "\n")
        _rename_exclusive(staged, destination)
    return receipt


def _read_files(package: Path) -> dict[str, PatchReceipt]:
    path = package / "ready.json"
    if _file_state(path)[0] > 64 * 1024:
        raise ValueError("Model delta receipt is too large")
    receipt = json.loads(path.read_text())
    if (
        not isinstance(receipt, dict)
        or receipt.get("format") != _FORMAT
        or receipt.get("status") != _READY
        or receipt.get("block_bytes") != _BLOCK
    ):
        raise ValueError("Unexpected model delta receipt")
    files = receipt.get("files")
    if not isinstance(files, dict) or not _REQUIRED_MODELS <= files.keys() <= _MODEL_NAMES:
        raise ValueError("Model delta receipt has invalid model files")
    for name, record in files.items():
        if not isinstance(record, dict) or record.get("patch") != name + ".patch":
            raise ValueError(f"Model delta receipt has an invalid patch name for {name}")
        for field in ("base_bytes", "bytes", "patch_bytes", "changed_bytes", "ranges"):
            value = record.get(field)
            if type(value) is not int or value < 0:
                raise ValueError(f"Model delta receipt has an invalid {field} for {name}")
        for field in ("base_sha256", "sha256", "patch_sha256"):
            value = record.get(field)
            if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
                raise ValueError(f"Model delta receipt has an invalid {field} for {name}")
    verified = cast(dict[str, PatchReceipt], files)
    if receipt.get("native_model_bytes") != sum(row["bytes"] for row in verified.values()):
        raise ValueError("Model delta receipt has an invalid model byte total")
    if receipt.get("patch_bytes") != sum(row["patch_bytes"] for row in verified.values()):
        raise ValueError("Model delta receipt has an invalid patch byte total")
    return verified


def _validate_file(path: Path, size: int, sha: str) -> None:
    if _file_state(path)[0] != size or digest(path) != sha:
        raise ValueError(f"Model delta input does not match its receipt at {path}")


def _apply_patch(base: Path, patch: Path, output: Path, record: PatchReceipt) -> FileReceipt:
    copy_verified(base, output, record["base_sha256"])
    last_end = count = changed = 0
    with output.open("r+b") as target, patch.open("rb") as patch_data:
        if patch_data.read(len(_HEADER)) != _HEADER:
            raise ValueError(f"Invalid model delta header in {patch.name}")
        while encoded := patch_data.read(_RECORD.size):
            if len(encoded) != _RECORD.size:
                raise ValueError(f"Incomplete model delta record in {patch.name}")
            offset, length = _RECORD.unpack(encoded)
            if (
                not 0 < length <= _BLOCK
                or not last_end <= offset <= max(record["base_bytes"], last_end)
                or offset + length > record["bytes"]
            ):
                raise ValueError(f"Invalid model delta range in {patch.name}")
            payload = patch_data.read(length)
            if len(payload) != length:
                raise ValueError(f"Incomplete model delta payload in {patch.name}")
            target.seek(offset)
            target.write(payload)
            last_end = offset + length
            count += 1
            changed += length
        if record["bytes"] > max(record["base_bytes"], last_end):
            raise ValueError(
                f"Model delta cannot reach its declared byte count in {patch.name}"
            )
        target.truncate(record["bytes"])
    if count != record["ranges"] or changed != record["changed_bytes"]:
        raise ValueError(f"Model delta counts do not match the receipt for {patch.name}")
    _validate_file(output, record["bytes"], record["sha256"])
    return {"sha256": record["sha256"], "bytes": record["bytes"]}


def restore_checkpoint(
    base: Path | str, package: Path | str, destination: Path | str
) -> RestoreReceipt:
    """Verify a native delta and publish all restored model files together."""
    base, package, destination = Path(base), Path(package), Path(destination)
    _require_unused(destination)
    files = _read_files(package)
    for name, record in files.items():
        _validate_file(base / name, record["base_bytes"], record["base_sha256"])
        _validate_file(
            package / record["patch"], record["patch_bytes"], record["patch_sha256"]
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".colmap-delta-", dir=destination.parent) as scratch:
        staged = Path(scratch) / "model"
        staged.mkdir()
        proof = {
            name: _apply_patch(base / name, package / record["patch"], staged / name, record)
            for name, record in files.items()
        }
        _rename_exclusive(staged, destination)
    return {"status": "native_model_restored_byte_identically", "files": proof}


def main() -> None:
    """Run the native model delta creator or restorer."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("create", "restore"))
    parser.add_argument("base", type=Path)
    parser.add_argument(
        "source", type=Path, help="Updated model for create or delta package for restore"
    )
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    operation = create_checkpoint if args.command == "create" else restore_checkpoint
    print(json.dumps(operation(args.base, args.source, args.destination)), flush=True)


if __name__ == "__main__":
    main()
