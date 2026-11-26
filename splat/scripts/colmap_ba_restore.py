"""Restore, screen, and publish the approved fixed-calibration CPU model."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from typing import Any

from ingestion.workflows.splat_camera_registration import (
    assess_camera_registration,
    read_camera_centers,
)
from splat.scripts.colmap_checkpoint_files import (
    CheckpointFileChangedError,
    copy_verified,
    digest,
    require_model_names,
    sync_directory,
)
from splat.scripts.colmap_model_delta import RestoreReceipt, restore_checkpoint


_RECEIPTS = ("checkpoint-receipt.json", "camera-centers.json", "result.json")
_SUMMARY_EXCLUDE = {"camera_screen", "models", "publication", "command"}


def _read_object(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return data


def _file_hashes(document: dict[str, Any], field: str) -> dict[str, str]:
    entries = document.get(field)
    if not isinstance(entries, dict):
        raise ValueError(f"Missing file receipts in {field}")
    hashes = {}
    for name, entry in entries.items():
        value = entry.get("sha256") if isinstance(entry, dict) else None
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError(f"Missing SHA-256 for {name} in {field}")
        hashes[name] = value
    return hashes


def _restore_local(
    source: Path, compute: Path, scratch: Path, ready: dict[str, Any], result: dict[str, Any]
) -> RestoreReceipt:
    approved = _file_hashes(ready, "models")
    require_model_names(approved.keys())
    supplied = _file_hashes(result, "inputs")
    if any(supplied.get(name) != checksum for name, checksum in approved.items()):
        raise ValueError("Compute inputs do not match the approved model SHA-256 values")
    publication = _file_hashes(result, "publication")
    patches = set(publication) - {"ready.json"}
    if "ready.json" not in publication or not all(name.endswith(".patch") for name in patches):
        raise ValueError("Compute result is missing the published delta receipt or patches")
    model_names = {name.removesuffix(".patch") for name in patches}
    require_model_names(model_names)
    if not model_names <= approved.keys():
        raise ValueError("Delta patches include files outside the approved model")
    base = scratch / "base"
    package = scratch / "package"
    for name, checksum in approved.items():
        copy_verified(source / "model" / name, base / name, checksum)
    for name, checksum in publication.items():
        copy_verified(compute / "checkpoint" / name, package / name, checksum)
    restored = restore_checkpoint(base, package, scratch / "model")
    if restored["files"].keys() != model_names:
        raise ValueError("Delta receipt does not match the published patch list")
    return restored


def _camera_rows(rows: object) -> dict[str, list[str]]:
    if not isinstance(rows, list):
        raise ValueError("Fixed calibration requires a list of approved camera rows")
    cameras = {}
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) < 5
            or not all(isinstance(v, str) for v in row)
        ):
            raise ValueError("Fixed calibration contains an invalid camera row")
        if row[0] in cameras:
            raise ValueError("Fixed calibration contains a duplicate camera ID")
        cameras[row[0]] = row
    return cameras


def _calibration_difference(approved_rows: object, cameras_file: Path) -> float:
    approved = _camera_rows(approved_rows)
    actual = _camera_rows(
        [
            line.split()
            for line in cameras_file.read_text().splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
    )
    if actual.keys() != approved.keys():
        raise ValueError("Fixed calibration changed camera IDs")
    maximum = 0.0
    for camera_id, before in approved.items():
        after = actual[camera_id]
        if before[:4] != after[:4] or len(before) != len(after):
            raise ValueError("Fixed calibration changed the camera model or dimensions")
        for a, b in zip(before[4:], after[4:], strict=True):
            reference = float(a)
            change = abs(reference - float(b))
            if not math.isfinite(change) or change > max(1e-5, abs(reference) * 1e-7):
                raise ValueError("Fixed calibration changed beyond float32 quantization")
            maximum = max(maximum, change)
    return maximum


def _regular_hash(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise FileExistsError(path)
    return digest(path)


def _check_matching_file(staged: Path, destination: Path) -> None:
    expected = _regular_hash(staged)
    try:
        published = _regular_hash(destination)
    except CheckpointFileChangedError:
        # Another publisher can remove its staging hard link during this read.
        published = _regular_hash(destination)
    if expected != published:
        raise FileExistsError(destination)


def _link_verified(staged: Path, destination: Path) -> None:
    try:
        os.link(staged, destination, follow_symlinks=False)
    except FileExistsError:
        _check_matching_file(staged, destination)


def _check_existing_model(staged: Path, destination: Path, *, allow_partial: bool) -> set[str]:
    if destination.is_symlink() or not destination.is_dir():
        raise FileExistsError(destination)
    expected = {entry.name for entry in staged.iterdir()}
    found = {entry.name for entry in destination.iterdir()}
    if not found <= expected or (not allow_partial and found != expected):
        raise FileExistsError(destination)
    for name in sorted(found):
        _check_matching_file(staged / name, destination / name)
    return found


def _publish(staged: Path, compute: Path) -> None:
    checkpoint, centers, result = (compute / name for name in _RECEIPTS)
    completed = os.path.lexists(result)
    for target in (checkpoint, centers, result):
        if os.path.lexists(target):
            _check_matching_file(staged / target.name, target)
        elif completed:
            raise FileNotFoundError(target)
    model = compute / "restored-model"
    staged_model = staged / model.name
    has_model = os.path.lexists(model)
    existing_model_files: set[str] = set()
    if has_model:
        existing_model_files = _check_existing_model(
            staged_model,
            model,
            allow_partial=os.path.lexists(checkpoint) and not completed,
        )
    elif completed:
        raise FileNotFoundError(model)
    if completed:
        sync_directory(compute)
        return

    # Keep the existing checkpoint receipt durable before creating a resumable model.
    _link_verified(staged / checkpoint.name, checkpoint)
    sync_directory(compute)
    if not has_model:
        try:
            model.mkdir()
        except FileExistsError:
            existing_model_files = _check_existing_model(
                staged_model, model, allow_partial=True
            )
    for entry in sorted(staged_model.iterdir()):
        if entry.name not in existing_model_files:
            _link_verified(entry, model / entry.name)
    sync_directory(model)
    _link_verified(staged / centers.name, centers)

    # The archived result marks completion. Link it only after syncing the outputs.
    sync_directory(compute)
    _link_verified(staged / result.name, result)
    sync_directory(compute)


def _write_json(path: Path, data: object, *, indent: int | None = None) -> None:
    with path.open("x") as output:
        json.dump(data, output, indent=indent)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())


def restore_and_publish(
    input_root: Path, compute_root: Path, expected_images: Path, work_root: Path
) -> dict[str, Any]:
    """Publish the archived CPU restore outputs after all native checks pass."""
    ready = _read_object(input_root / "ready.json")
    result = _read_object(compute_root / "compute-result.json")
    if ready.get("status") != "native_4_2_pinhole_ba_input_qualified":
        raise ValueError("CPU restore requires approved fixed pinhole input")
    if result.get("status") != "native_ba_finished_exact_delta_published_cpu_restore_pending":
        raise ValueError("Compute result is missing the finished delta checkpoint")
    expected = json.loads(expected_images.read_text())
    if not isinstance(expected, list) or not all(isinstance(row, dict) for row in expected):
        raise ValueError("Expected a list of source images for camera screening")
    work_root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".colmap-ba-restore-", dir=work_root) as local:
        scratch = Path(local)
        restored = _restore_local(input_root, compute_root, scratch, ready, result)
        text = scratch / "text"
        text.mkdir()
        subprocess.run(
            [
                "colmap",
                "model_converter",
                "--input_path",
                str(scratch / "model"),
                "--output_path",
                str(text),
                "--output_type",
                "TXT",
            ],
            check=True,
        )
        screen = assess_camera_registration(expected, text)
        if screen["status"] != "registration_screen_passed":
            raise ValueError(f"Camera registration failed: {screen['holds']}")
        maximum = _calibration_difference(ready.get("camera_models"), text / "cameras.txt")
        centers = read_camera_centers(text)
        with TemporaryDirectory(prefix=".colmap-ba-publish-", dir=compute_root) as publication:
            staged = Path(publication)
            models = {
                name: copy_verified(
                    scratch / "model" / name, staged / "restored-model" / name, proof["sha256"]
                )
                for name, proof in restored["files"].items()
            }
            copy_verified(
                scratch / "package" / "ready.json", staged / "checkpoint-receipt.json"
            )
            result.update(
                status="native_ba_restored_and_registration_screen_passed",
                restore_proof=restored,
                models=models,
                camera_screen=screen,
                gpu_allocation_during_restore=0,
                geometry="requires cross-backend residual/trajectory comparison",
                maximum_fixed_calibration_difference=maximum,
            )
            _write_json(staged / "camera-centers.json", centers)
            _write_json(staged / "result.json", result, indent=2)
            _publish(staged, compute_root)
    return {key: value for key, value in result.items() if key not in _SUMMARY_EXCLUDE}


def main() -> None:
    """Run CPU restore and print the archived result summary."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", required=True, type=Path)
    parser.add_argument("--compute-root", required=True, type=Path)
    parser.add_argument(
        "--expected-images", type=Path, default=Path("/qualification/expected-images.json")
    )
    parser.add_argument("--work-root", type=Path, default=Path("/scratch"))
    args = parser.parse_args()
    result = restore_and_publish(
        args.input_root, args.compute_root, args.expected_images, args.work_root
    )
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
