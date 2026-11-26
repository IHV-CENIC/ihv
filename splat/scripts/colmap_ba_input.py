"""Stage approved COLMAP bundle adjustment inputs and separate solver metadata."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from splat.scripts.colmap_checkpoint_files import (
    FileReceipt,
    copy_verified,
    digest,
    rename_new_path,
    require_model_names,
)


_POSE_PRIOR_STATUS = "native_4_2_pose_prior_ba_input_qualified"
_APPROVED_STATUSES = {
    "native_4_2_pinhole_ba_input_qualified",
    "native_4_2_simple_radial_ba_input_qualified",
    _POSE_PRIOR_STATUS,
}
_SUMMARY = "prior-summary.json"


def _require_unused(destination: Path) -> None:
    try:
        destination.lstat()
    except FileNotFoundError:
        return
    raise FileExistsError(destination)


def _approved_hash(record: object, name: str) -> str:
    value = record.get("sha256") if isinstance(record, dict) else None
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError(f"Missing approved SHA-256 for {name}")
    return value


def _publish_priors(staged: Path, destination: Path, expected: str) -> None:
    try:
        os.link(staged, destination)
    except FileExistsError:
        if (
            destination.is_symlink()
            or not destination.is_file()
            or digest(destination) != expected
        ):
            raise


def stage_model_input(root: Path | str, destination: Path | str) -> dict[str, FileReceipt]:
    """Stage a complete hash-bound model in a caller-owned work directory.

    Publish the pose prior first when the approval requires it. A retry can
    reuse the same prior bytes if the model directory was not published.
    """
    root, destination = Path(root), Path(destination)
    _require_unused(destination)
    ready = json.loads((root / "ready.json").read_text())
    status = ready.get("status") if isinstance(ready, dict) else None
    if not isinstance(status, str) or status not in _APPROVED_STATUSES:
        raise ValueError("Bundle adjustment input is missing an approved status")
    models = ready.get("models")
    if not isinstance(models, dict):
        raise ValueError("Bundle adjustment approval is missing its model files")
    require_model_names(models.keys())
    hashes = {name: _approved_hash(record, name) for name, record in models.items()}
    prior_hash = (
        _approved_hash(ready.get("priors"), "priors.txt")
        if status == _POSE_PRIOR_STATUS
        else None
    )
    if prior_hash is not None and destination.name == "priors.txt":
        raise ValueError("The model destination must differ from the pose prior path")
    destination.parent.mkdir(parents=True, exist_ok=True)
    _require_unused(destination)
    with TemporaryDirectory(prefix=".colmap-ba-input-", dir=destination.parent) as scratch:
        staged = Path(scratch)
        model = staged / "model"
        proof = {
            name: copy_verified(root / "model" / name, model / name, checksum)
            for name, checksum in hashes.items()
        }
        if prior_hash is not None:
            priors = staged / "priors.txt"
            proof["priors.txt"] = copy_verified(root / "priors.txt", priors, prior_hash)
            _publish_priors(priors, destination.parent / "priors.txt", prior_hash)
        rename_new_path(model, destination)
    return proof


def detach_prior_summary(model: Path | str, sidecar: Path | str) -> dict[str, object]:
    """Move the solver summary out of a complete model without replacing a sidecar."""
    model, sidecar = Path(model), Path(sidecar)
    if sidecar.parent.resolve().is_relative_to(model.resolve()):
        raise ValueError("Move the solver summary outside the native model directory")
    require_model_names(
        {path.name for path in model.iterdir() if path.name != _SUMMARY and path.is_file()}
    )
    source = model / _SUMMARY
    if source.is_symlink() or not source.is_file():
        raise ValueError("Expected a regular solver summary file")
    result = json.loads(source.read_text())
    if not isinstance(result, dict):
        raise ValueError("Expected an object in the solver summary")
    rename_new_path(source, sidecar)
    return result


def main() -> None:
    """Stage the approved model and print the file receipts used by the benchmark."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage_model_input(args.root, args.destination)), flush=True)


if __name__ == "__main__":
    main()
