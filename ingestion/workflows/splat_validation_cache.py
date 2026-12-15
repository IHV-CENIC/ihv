"""Reuse completed native checks only for exact immutable inputs and validator policy.

Geometry depends on model files. Feature binding also depends on the normalized
database. Neither receipt establishes GPS, coverage or training acceptance.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import hashlib
from importlib import import_module
import json
import platform
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import Any

if __package__:
    from ingestion.workflows import splat_feature_binding, splat_geometry
else:
    splat_feature_binding = import_module("splat_feature_binding")
    splat_geometry = import_module("splat_geometry")

_MODEL_FILES = ("cameras.bin", "images.bin", "points3D.bin", "rigs.bin", "frames.bin")
DEFAULT_POLICY = {"check_contract": "all_native_tracks_and_exact_raw_features_v1"}


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _digest(path: Path) -> dict[str, Any]:
    before = path.stat()
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    after = path.stat()
    if (before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise ValueError("Validation input changed during hashing")
    return {"sha256": digest, "bytes": after.st_size}


def _validator_fingerprints() -> dict[str, Any]:
    return {
        "projection_library": splat_geometry.projection_fingerprint(),
        "sources": {
            name: _digest(Path(path))
            for name, path in {
                "cache": __file__,
                "geometry": splat_geometry.__file__,
                "features": splat_feature_binding.__file__,
            }.items()
        },
        "python": sys.version,
        "runtime_image": os.environ.get("SPLAT_VALIDATION_RUNTIME_IMAGE"),
        "machine": platform.machine(),
        "byteorder": sys.byteorder,
        "optimize": sys.flags.optimize,
    }


def _identity(model: Path, database: Path | None, policy: Mapping[str, Any], kind: str):
    for name in _MODEL_FILES[:3]:
        if not (model / name).is_file():
            raise ValueError("Required native model file is missing")
    if database is not None:
        for suffix in ("-wal", "-journal"):
            journal = database.with_name(database.name + suffix)
            if journal.exists() and journal.stat().st_size:
                raise ValueError(
                    "Validation requires a checkpointed database without journals"
                )
    return {
        "schema": 1,
        "kind": kind,
        "models": {
            name: _digest(model / name) for name in _MODEL_FILES if (model / name).is_file()
        },
        "database": _digest(database) if database is not None else None,
        "validators": _validator_fingerprints(),
        "policy": json.loads(_canonical(dict(policy))),
    }


def _read_receipt(path: Path, identity: dict[str, Any], key: str):
    try:
        receipt = json.loads(path.read_text())
        result = receipt["result"]
        expected = (
            "all_native_tracks_reprojected"
            if identity["kind"] == "geometry"
            else ("all_raw_feature_rows_exactly_bound_to_database")
        )
        if (
            receipt["identity"] != identity
            or receipt["key"] != key
            or receipt["result_sha256"] != hashlib.sha256(_canonical(result)).hexdigest()
            or result["status"] != expected
        ):
            return None, "invalid_receipt"
        return result, "matched"
    except FileNotFoundError:
        return None, "absent"
    except (OSError, ValueError, KeyError, TypeError):
        return None, "invalid_receipt"


def _publish(path: Path, receipt: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(_canonical(receipt))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _validate(
    model: Path,
    database: Path | None,
    cache: Path,
    policy: Mapping[str, Any],
    kind: str,
    check: Callable[[], dict[str, Any]],
    force: bool,
) -> dict[str, Any]:
    start = time.monotonic()
    identity = _identity(model, database, policy, kind)
    key = hashlib.sha256(_canonical(identity)).hexdigest()
    path = cache / (key + ".json")
    result, reason = (None, "forced") if force else _read_receipt(path, identity, key)
    hit = result is not None
    if not hit:
        result = check()
    if identity != _identity(model, database, policy, kind):
        raise ValueError("Validation inputs or validator changed during checking")
    evidence = {"cache_hit": hit, "reason": reason, "key": key, "kind": kind}
    if not hit:
        receipt = {
            "key": key,
            "identity": identity,
            "result": result,
            "result_sha256": hashlib.sha256(_canonical(result)).hexdigest(),
        }
        try:
            _publish(path, receipt)
        except OSError as error:
            evidence["publication_error"] = {
                "type": type(error).__name__,
                "errno": error.errno,
            }
    evidence["seconds"] = time.monotonic() - start
    return {"result": result, "evidence": evidence}


def validate_geometry(
    model: Path | str,
    cache: Path | str,
    policy: Mapping[str, Any],
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Reuse a complete geometry audit, or force one for every changed-output publication."""
    model = Path(model)
    return _validate(
        model,
        None,
        Path(cache),
        policy,
        "geometry",
        lambda: splat_geometry.audit(model),
        force,
    )


def validate_features(
    model: Path | str,
    database: Path | str,
    cache: Path | str,
    policy: Mapping[str, Any],
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Reuse binding only for matching model, database, validator and policy hashes."""
    model, database = Path(model), Path(database)
    return _validate(
        model,
        database,
        Path(cache),
        policy,
        "features",
        lambda: splat_feature_binding.verify_raw_database(model, database),
        force,
    )
