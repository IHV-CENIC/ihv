"""Admit a fixed-pose candidate model as the training geometry of one ground patch.

The stage screens the candidate's registration, then repeats the training-subset
preparation. Each time views keep too few supported points, COLMAP's image deleter
removes those views and the stage tries again. It holds the patch when either split
would fall below the screen's capture fraction. Then it checks that every kept pose
and the cameras are unchanged, and that no observation lies behind its camera.

The stage writes the registered training model, its support masks, the admitted
expected-image rows, the Nerfstudio split lists and a status file. The binding step then
copies each admitted view and writes its loss mask, the person mask times the support mask.
"""

from __future__ import annotations

import argparse
from collections.abc import Collection, Mapping, Sequence
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

from common.io.file_hashes import sha256_file
from ingestion.workflows.splat_camera_registration import assess_camera_registration
from ingestion.workflows.splat_fixed_pose import pose_change, read_fixed_poses
from ingestion.workflows.splat_geometry import audit, cameras
from ingestion.workflows.splat_training_subset import (
    InsufficientImageSupport,
    prepare_training_subset,
)

DEFAULT_SUBSET_POLICY: dict[str, float] = {
    "minimum_training_views": 3,
    "minimum_triangulation_degrees": 2.0,
    "minimum_image_points": 50,
    "mask_margin": 8,
}
DEFAULT_POSE_TOLERANCE: dict[str, float] = {"max_rotation_deg": 1e-6, "max_center_shift": 1e-6}
IDENTITY = [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]
COLMAP_TIMEOUT_SECONDS = 600


class AdmissionHold(ValueError):
    """The candidate fails the screen or cannot keep enough captures in both splits."""


def capture_counts(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Count the distinct physical captures of each split."""
    return {
        split: len({row["physical_capture_id"] for row in rows if row["split"] == split})
        for split in ("train", "eval")
    }


def xy_bounds(points_text: Path, *, margin: float = 1.0) -> list[float]:
    """Return the XY extent of a text point model, widened by ``margin`` model units."""
    xs, ys = [], []
    with points_text.open() as handle:
        for line in handle:
            if line.startswith("#") or not line.strip():
                continue
            _, x, y, *_ = line.split(maxsplit=4)
            xs.append(float(x))
            ys.append(float(y))
    if not xs or min(xs) >= max(xs) or min(ys) >= max(ys):
        raise ValueError("the candidate has no nondegenerate XY extent")
    return [min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin]


def _colmap(binary: str, *arguments: str) -> None:
    subprocess.run([binary, *arguments], check=True, timeout=COLMAP_TIMEOUT_SECONDS)


def _save(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def _copy_model(source: Path, target: Path) -> None:
    """Copy a model's cameras, images and points into a new folder, without its rig.

    The image deleter keeps the stored poses of independent frames, as in the native run.
    On a model with ``rigs.bin`` and ``frames.bin`` it works on whole frames instead.
    """
    target.mkdir()
    for name in ("cameras.bin", "images.bin", "points3D.bin"):
        shutil.copyfile(source / name, target / name)


def admit_ground_patch(
    candidate: Path,
    expected_images: Sequence[Mapping[str, Any]],
    destination: Path,
    *,
    screen_policy: Mapping[str, Any] | None = None,
    subset_policy: Mapping[str, Any] | None = None,
    pose_tolerance: Mapping[str, float] | None = None,
    rejected_views: Collection[str] = (),
    colmap: str = "colmap",
) -> dict[str, Any]:
    """Screen, prune and check one candidate model, then publish its training geometry.

    ``expected_images`` holds rows with name, source_id, physical_capture_id and split.
    ``destination`` must not exist. Raise ``AdmissionHold`` for a patch that cannot pass.
    Each registered view in ``rejected_views``, such as a held-out view that failed the
    audit, leaves the candidate before the screen, as the image deleter of the native run
    removed it.
    """
    candidate, destination = Path(candidate), Path(destination)
    registered_names = set(read_fixed_poses(candidate))
    if not registered_names <= {row["name"] for row in expected_images}:
        raise ValueError("the candidate registers images outside the expected views")
    destination.mkdir(parents=True)
    rejected = sorted(registered_names & set(rejected_views))
    if rejected:
        rejected_list = destination / "rejected-views.txt"
        rejected_list.write_text("".join(f"{view}\n" for view in rejected))
        staged = destination / "rejection-input"
        _copy_model(candidate, staged)
        (destination / "rejected").mkdir()
        _colmap(
            colmap,
            "image_deleter",
            "--input_path",
            str(staged),
            "--output_path",
            str(destination / "rejected"),
            "--image_names_path",
            str(rejected_list),
        )
        candidate = destination / "rejected"
    rows = [
        dict(row)
        for row in expected_images
        if row["name"] in registered_names and row["name"] not in rejected
    ]
    text = destination / "qualification/text"
    text.mkdir(parents=True)
    _colmap(
        colmap,
        "model_converter",
        "--input_path",
        str(candidate),
        "--output_path",
        str(text),
        "--output_type",
        "TXT",
    )
    registration = assess_camera_registration(rows, text, **(screen_policy or {}))
    _save(destination / "qualification/registration.json", registration)
    if registration["status"] != "registration_screen_passed":
        raise AdmissionHold("the candidate does not pass the registration screen")
    original = destination / "original"
    _copy_model(candidate, original)
    context = xy_bounds(text / "points3D.txt")
    floor = registration["policy"]["min_source_fraction"]
    inputs = capture_counts(rows)
    policy = {**DEFAULT_SUBSET_POLICY, **(subset_policy or {})}
    registered = destination / "pilot/sfm/registered"
    model, pruning = original, []
    while True:
        try:
            report = prepare_training_subset(
                model,
                registered,
                image_splits={row["name"]: row["split"] for row in rows},
                image_capture_ids={row["name"]: row["physical_capture_id"] for row in rows},
                source_to_world=IDENTITY,
                context_bounds=context,
                **policy,
            )
            break
        except InsufficientImageSupport as error:
            rows = [row for row in rows if row["name"] not in error.insufficient_views]
            counts = capture_counts(rows)
            pruning.append(
                {"unsupported_views": error.insufficient_views, "remaining": counts}
            )
            if any(counts[split] < floor * total for split, total in inputs.items()):
                raise AdmissionHold(
                    "pruning the unsupported views leaves too few captures in a split"
                ) from error
            trial = destination / f"pruning/supported-{len(pruning):02d}"
            trial.mkdir(parents=True)
            names = trial.with_suffix(".txt")
            names.write_text("".join(f"{view}\n" for view in sorted(error.insufficient_views)))
            _colmap(
                colmap,
                "image_deleter",
                "--input_path",
                str(model),
                "--output_path",
                str(trial),
                "--image_names_path",
                str(names),
            )
            model = trial
    change = pose_change(original, registered, subset=True)
    tolerance = {**DEFAULT_POSE_TOLERANCE, **(pose_tolerance or {})}
    if any(change[key] > limit for key, limit in tolerance.items()):
        raise ValueError(f"view selection changed a pose: {change}")
    if cameras(registered) != cameras(original):
        raise ValueError("view selection changed a camera")
    geometry = audit(registered)
    if geometry["negative_depth_observations"]:
        raise ValueError("the training geometry has observations behind a camera")
    scene = destination / "pilot"
    _save(scene / "expected-images.json", rows)
    for listing, split in (("train", "train"), ("val", "eval"), ("test", "eval")):
        names_text = "".join(row["name"] + "\n" for row in rows if row["split"] == split)
        (scene / f"{listing}_list.txt").write_text(names_text)
    summary = {
        "status": "ground_geometry_admitted",
        "candidate_images": len(registered_names),
        "rejected_views": rejected,
        "retained_images": len(rows),
        "retained_captures_by_split": capture_counts(rows),
        "support_pruning": pruning,
        "pose_change": change,
        "retained_points": report["retained_points"],
        "minimum_retained_training_captures": report["minimum_retained_training_captures"],
        "minimum_retained_triangulation_degrees": report[
            "minimum_retained_triangulation_degrees"
        ],
        "reprojection_rms_px": geometry["radial_pixel_rms"],
        "policy": {"subset": policy, "pose": tolerance, "screen": registration["policy"]},
    }
    _save(destination / "status.json", summary)
    return summary


SKY_INFERRED = "sky_masks_inferred"
SKY_OVERLAY = "sky_loss_masks_prepared"


def _sky_mask(sky_masks: Path, record: Mapping[str, Any] | None, name: str, digest: str):
    """Return the checked sky mask of one bound view from the sky stage receipt."""
    from PIL import Image

    if record is None or record["image_sha256"] != digest:
        raise ValueError(f"view differs from its sky mask record: {name}")
    path = Path(sky_masks) / record["sky"]
    if sha256_file(path) != record["sha256"]:
        raise ValueError(f"the sky mask differs from its record: {name}")
    with Image.open(path) as image:
        sky = image.convert("L")
    if any(sky.histogram()[1:255]):
        raise ValueError(f"the sky mask is not binary: {name}")
    return sky


def bind_training_inputs(
    admitted: Path, images: Path, person_masks: Path, sky_masks: Path | None = None
) -> dict[str, Any]:
    """Copy each admitted view and write its loss mask into the scene's input folders.

    The loss mask keeps a pixel only when the person mask and the support mask of the
    training geometry both keep it. Each source view and person mask must match its record
    in ``person_masks/masks.json``. The scene manifest lists each view with its digests.
    With ``sky_masks``, the output of ``sky_mask_prepare.py``, the loss mask also drops the
    sky of each view. Then ``input/sky`` holds the overlay that ``sky_losses`` reads, bound to
    the new manifest.
    """
    from PIL import Image, ImageChops, ImageOps

    scene = Path(admitted) / "pilot"
    registered = scene / "sfm/registered"
    rows = json.loads((scene / "expected-images.json").read_text())
    support = json.loads((registered / "training-geometry.json").read_text())["masks"]
    records = json.loads((Path(person_masks) / "masks.json").read_text())["images"]
    persons = {record["image"]: record for record in records}
    sky_receipt: dict[str, Any] | None = None
    sky_receipt_sha256 = ""
    if sky_masks is not None:
        receipt_path = Path(sky_masks) / "ready.json"
        sky_receipt = json.loads(receipt_path.read_text())
        sky_receipt_sha256 = sha256_file(receipt_path)
        if sky_receipt.get("status") != SKY_INFERRED:
            raise ValueError("the sky masks are not prepared")
    skies = {frame["image"]: frame for frame in (sky_receipt or {}).get("frames", [])}
    frames, sky_frames = [], []
    for row in rows:
        name = row["name"]
        if name not in persons or name not in support:
            raise ValueError(f"no person mask or support mask for {name}")
        rgb = scene / "input/images" / name
        rgb.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(images) / name, rgb)
        person = Path(person_masks) / f"{name}.png"
        digest = sha256_file(rgb)
        if (digest, sha256_file(person)) != (
            persons[name]["image_sha256"],
            persons[name]["mask_sha256"],
        ):
            raise ValueError(
                f"view or person mask differs from its person-mask record: {name}"
            )
        target = (scene / "input/masks" / name).with_suffix(".png")
        target.parent.mkdir(parents=True, exist_ok=True)
        with (
            Image.open(person) as exclude,
            Image.open(registered / support[name]["file"]) as keep,
        ):
            mask = ImageChops.multiply(exclude.convert("L"), keep.convert("L"))
        if sky_masks is not None:
            sky = _sky_mask(sky_masks, skies.get(name), name, digest)
            if sky.size != mask.size:
                raise ValueError(f"the sky mask of {name} is {sky.size}, not {mask.size}")
            mask = ImageChops.multiply(mask, ImageOps.invert(sky))
            # The sky loss pulls all sky to zero opacity, also the sky that the person or
            # support mask drops. No RGB loss reaches that sky, so only this term clears its
            # floaters. In the sweep of December 18 this target at weight 0.05 left less sky
            # and cut fewer skyline pixels than the sky inside the loss mask.
            overlay_mask = (scene / "input/sky/masks" / name).with_suffix(".png")
            overlay_mask.parent.mkdir(parents=True, exist_ok=True)
            sky.save(overlay_mask)
            sky_frames.append(
                {
                    "image": name,
                    "split": row["split"],
                    "sky": overlay_mask.relative_to(scene / "input/sky").as_posix(),
                    "sha256": sha256_file(overlay_mask),
                }
            )
        if mask.getbbox() is None:
            raise ValueError(f"no pixel remains in the loss mask of {name}")
        mask.save(target)
        frames.append(
            {
                "image": name,
                "split": row["split"],
                "sha256": digest,
                "mask_sha256": sha256_file(target),
            }
        )
    manifest = {"schema_version": 1, "frames": frames}
    _save(scene / "manifest.json", manifest)
    if sky_receipt is not None:
        _save(
            scene / "input/sky/ready.json",
            {
                "status": SKY_OVERLAY,
                "manifest_sha256": sha256_file(scene / "manifest.json"),
                "model": sky_receipt.get("model"),
                "threshold": sky_receipt.get("threshold"),
                "sky_receipt_sha256": sky_receipt_sha256,
                "frames": sky_frames,
            },
        )
    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    """Admit one candidate. Exit 1 with a held status file when the patch cannot pass."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, help="fixed-pose COLMAP binary model")
    parser.add_argument("expected", type=Path, help="JSON list of expected-image rows")
    parser.add_argument("destination", type=Path, help="new output folder")
    parser.add_argument("--policy", type=Path, help="JSON with screen, subset and pose keys")
    parser.add_argument("--colmap", default="colmap")
    parser.add_argument("--images", type=Path, help="source view folder to bind")
    parser.add_argument("--person-masks", type=Path, help="person-mask folder with masks.json")
    parser.add_argument("--sky-masks", type=Path, help="sky_mask_prepare.py output to bind")
    args = parser.parse_args(argv)
    if (args.images is None) != (args.person_masks is None):
        parser.error("binding needs both --images and --person-masks")
    if args.sky_masks is not None and args.images is None:
        parser.error("--sky-masks needs --images and --person-masks")
    policy = {} if args.policy is None else json.loads(args.policy.read_text())
    try:
        summary = admit_ground_patch(
            args.candidate,
            json.loads(args.expected.read_text()),
            args.destination,
            screen_policy=policy.get("screen"),
            subset_policy=policy.get("subset"),
            pose_tolerance=policy.get("pose"),
            colmap=args.colmap,
        )
    except AdmissionHold as hold:
        _save(
            args.destination / "status.json", {"status": "admission_held", "reason": str(hold)}
        )
        print("GROUND_ADMISSION_HELD", str(hold))
        return 1
    if args.images is not None:
        manifest = bind_training_inputs(
            args.destination, args.images, args.person_masks, args.sky_masks
        )
        summary["bound_views"] = len(manifest["frames"])
        _save(args.destination / "status.json", summary)
    print("GROUND_ADMISSION", json.dumps({"status": summary["status"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
