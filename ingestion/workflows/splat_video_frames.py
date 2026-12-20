"""Prepare bounded, calibrated image datasets from native Insta360 source clips."""

from __future__ import annotations

import argparse
from errno import EEXIST, ENOTEMPTY
from collections.abc import Sequence
from fractions import Fraction
import os
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from typing import Any

from common.io.file_hashes import sha256_file
from common.io.json_helpers import write_json_object_atomically
from ingestion.media.i360_media_sdk_adapter import run_adapter, validate_mediasdk_frame_export
from ingestion.workflows.splat_video_projection import (
    DEFAULT_PANORAMA_YAWS,
    UNRECORDED_PANORAMA_YAWS,
    held_out_captures,
    prepare_equirectangular_views,
)


def sample_frame_indices(
    *,
    frame_count: int,
    fps: float,
    sample_fps: float,
    max_frames: int | None = None,
    start_seconds: float = 0,
    end_seconds: float | None = None,
) -> list[int]:
    """Distribute a frame budget across a complete clip or an explicit variant interval."""
    if (
        isinstance(frame_count, bool)
        or frame_count <= 0
        or (max_frames is not None and (type(max_frames) is not int or max_frames <= 0))
        or not math.isfinite(fps)
        or fps <= 0
        or not math.isfinite(sample_fps)
        or sample_fps <= 0
        or not math.isfinite(start_seconds)
        or start_seconds < 0
    ):
        raise ValueError("frame counts and sampling rates must be positive")
    duration = frame_count / fps
    end = duration if end_seconds is None else end_seconds
    if not math.isfinite(end) or not start_seconds < end <= duration + 1e-6:
        raise ValueError("sampling interval must be within the source recording")
    first = min(frame_count - 1, math.ceil(start_seconds * fps))
    last = min(frame_count - 1, math.ceil(end * fps) - 1)
    count = min(last - first + 1, max(1, math.ceil((end - start_seconds) * sample_fps)))
    if max_frames is not None:
        count = min(count, max_frames)
    if count == 1:
        return [first]
    return [round(first + index * (last - first) / (count - 1)) for index in range(count)]


def prepare_i360_source(
    inputs: list[Path],
    output: Path,
    *,
    sample_fps: float = 2,
    max_frames: int | None = None,
    start_seconds: float = 0,
    end_seconds: float | None = None,
    panorama_size: str = "4096x2048",
    perspective_size: int = 1280,
    fov_degrees: float = 110,
    pitch_degrees: float = -20,
    yaws: Sequence[float] = DEFAULT_PANORAMA_YAWS,
    pitches: Sequence[float] | None = None,
    stitch_type: str = "optflow",
    image_processing_accel: str = "cpu",
    source_identity: dict[str, Any] | None = None,
    batch_size: int | None = None,
    scratch_dir: Path | None = None,
    eval_every: int | None = None,
    eval_offset: int = 0,
) -> dict[str, Any]:
    """Verify source bytes, sample stabilized panoramas, and project calibrated camera views.

    One call handles a logical clip, including its lens pair. Recording continuations remain
    separate calls. S3 object identity is checked by the upstream transfer stage; this stage
    records full local SHA-256 digests and every exported image digest for provenance.
    With ``eval_every``, every such capture from position ``eval_offset`` is held out, and
    the image names carry each view's split.
    """
    if batch_size is not None and (type(batch_size) is not int or batch_size <= 0):
        raise ValueError("batch size must be positive")
    if scratch_dir is not None and batch_size is None:
        raise ValueError("scratch directory requires batched preparation")
    if len(inputs) not in (1, 2) or any(not path.is_file() for path in inputs):
        raise ValueError("one logical Insta360 clip with one or two source files is required")
    if (
        len(inputs) == 2
        and sorted(
            path.name.replace("_00_", "_lens_").replace("_10_", "_lens_") for path in inputs
        )[0]
        != sorted(
            path.name.replace("_00_", "_lens_").replace("_10_", "_lens_") for path in inputs
        )[1]
    ):
        raise ValueError("Insta360 source files must be a lens pair from one logical clip")
    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(inputs[0]),
            ],
            text=True,
        )
    )
    stream = probe["streams"][0]
    fps = float(Fraction(stream["r_frame_rate"]))
    frame_count = int(stream["nb_frames"])
    indices = sample_frame_indices(
        frame_count=frame_count,
        fps=fps,
        sample_fps=sample_fps,
        max_frames=max_frames,
        start_seconds=start_seconds,
        end_seconds=end_seconds,
    )
    if batch_size is None and output.exists():
        raise FileExistsError(output)
    print("Hashing native source files", flush=True)
    source_files = [
        {"name": path.name, "size": path.stat().st_size, "sha256": sha256_file(path)}
        for path in inputs
    ]
    selection = {
        "schema_version": 1,
        "source_identity": source_identity or {},
        "source_files": source_files,
        "source_probe": probe,
        "frame_indices": indices,
        "native_fps": fps,
        "start_seconds": start_seconds,
        "end_seconds": end_seconds,
        "sample_fps_limit": sample_fps,
        "max_frames": max_frames,
        "distribution": "uniform_across_selected_interval",
        "stitch_type": stitch_type,
        "flowstate": True,
        "panorama_size": panorama_size,
        "image_processing_accel": image_processing_accel,
    }
    projection: dict[str, Any] = {
        "perspective_size": perspective_size,
        "fov_degrees": fov_degrees,
        "pitch_degrees": pitch_degrees,
    }
    # A plan records its faces unless they are the four that earlier plans left out, so the
    # binding of a plan made before December 20 still holds.
    if tuple(yaws) != UNRECORDED_PANORAMA_YAWS:
        projection["yaws"] = list(yaws)
    if pitches is not None:
        projection["pitches"] = list(pitches)
    # The plan holds the global list, because a batch's sample has only its own captures.
    if eval_every is not None:
        projection["eval_captures"] = held_out_captures(
            indices, every=eval_every, offset=eval_offset
        )
    if batch_size is not None:
        return _prepare_batches(inputs, output, selection, projection, batch_size, scratch_dir)
    return _export_selection(inputs, output, selection, projection)


def _export_selection(
    inputs: list[Path], output: Path, selection: dict[str, Any], projection: dict[str, Any]
) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=False)
    indices = selection["frame_indices"]
    frame_count = int(selection["source_probe"]["streams"][0]["nb_frames"])
    (output / "sampling.json").write_text(json.dumps(selection, indent=2) + "\n")
    args = [item for path in inputs for item in ["--input", str(path)]]
    args += [
        "--image-sequence-dir",
        str(output / "panoramas"),
        "--frame-indices",
        ",".join(str(index) for index in indices),
        "--output-size",
        selection["panorama_size"],
        "--stitch-type",
        selection["stitch_type"],
        "--enable-flowstate",
        "--software-decode",
        "--image-processing-accel",
        selection["image_processing_accel"],
    ]
    args += ["--source-frame-count", str(frame_count)]
    if indices[-1] == frame_count - 1:
        args.append("--allow-terminal-frame-missing")
    print(f"Exporting {len(indices)} stabilized panoramas", flush=True)
    run_adapter(args)
    return finalize_i360_source(output, **{**projection, "yaws": _plan_yaws(projection)})


def _plan_yaws(projection: dict[str, Any]) -> list[float]:
    """Return the face yaws of a plan projection, the four early faces when it records none."""
    return list(projection.get("yaws", UNRECORDED_PANORAMA_YAWS))


def _prepare_batches(
    inputs: list[Path],
    output: Path,
    selection: dict[str, Any],
    projection: dict[str, Any],
    batch_size: int,
    scratch_dir: Path | None,
) -> dict[str, Any]:
    """Publish one verified batch at a time on the durable filesystem."""
    if scratch_dir is not None:
        scratch_dir.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    plan = {**selection, "batch_size": batch_size, "projection": projection}
    plan_path = output / "batch-plan.json"
    # The probe includes the local filename. Identical source bytes may be restaged elsewhere.
    binding = {key: value for key, value in plan.items() if key != "source_probe"}
    if not plan_path.exists():
        with TemporaryDirectory(prefix=".i360-plan-", dir=output) as temporary:
            staged_plan = Path(temporary) / "plan.json"
            write_json_object_atomically(staged_plan, plan)
            try:
                os.link(staged_plan, plan_path)
            except FileExistsError:
                pass
    saved = json.loads(plan_path.read_text())
    saved.pop("source_probe")
    if saved != binding:
        raise ValueError("existing batch plan differs from the requested inputs or settings")

    indices = selection["frame_indices"]
    batches: list[dict[str, str | int]] = []
    retained = []
    omitted = []
    for start in range(0, len(indices), batch_size):
        name = f"batch-{start // batch_size:04d}"
        destination = output / name
        requested = indices[start : start + batch_size]
        expected = {**selection, "frame_indices": requested, "batch_index": len(batches)}
        reused = destination.exists()
        if not reused:
            with TemporaryDirectory(prefix="i360-sample-", dir=scratch_dir) as local:
                built = Path(local) / name
                exported = _export_selection(inputs, built, expected, projection)
                sequence = built / "perspective/panorama-sequence"
                if sequence.is_dir():
                    shutil.rmtree(sequence)
                write_json_object_atomically(built / "prepared-source.json", exported)
                with TemporaryDirectory(prefix=".i360-publish-", dir=output) as persistent:
                    staged = Path(persistent) / name
                    shutil.copytree(built, staged)
                    try:
                        staged.rename(destination)
                    except OSError as error:
                        if error.errno not in (EEXIST, ENOTEMPTY):
                            raise
                        reused = True
        receipt = json.loads((destination / "prepared-source.json").read_text())
        actual = receipt["frame_indices"]
        missing = receipt["omitted_terminal_frame_indices"]
        allowed = [int(selection["source_probe"]["streams"][0]["nb_frames"]) - 1]
        if (
            receipt.get("status") != "prepared_images"
            or receipt.get("source_files") != selection["source_files"]
            or receipt.get("source_identity") != selection["source_identity"]
            or receipt.get("requested_frame_indices") != requested
            or missing not in ([], allowed)
            or sorted(actual + missing) != requested
        ):
            raise ValueError(f"completed batch differs from the source plan: {name}")
        _verify_batch_views(
            destination,
            receipt,
            actual,
            check_digests=reused,
            view_count=len(_plan_yaws(projection)),
        )
        retained.extend(actual)
        omitted.extend(missing)
        batches.append(
            {"batch": name, "captures": len(actual), "views": len(receipt["frames"])}
        )
        print(f"I360_BATCH_READY {name}: {len(actual)} captures", flush=True)

    result = {
        **plan,
        "status": "prepared_image_batches",
        "requested_frame_indices": indices,
        "frame_indices": retained,
        "omitted_terminal_frame_indices": omitted,
        "batches": batches,
    }
    write_json_object_atomically(output / "prepared-batches.json", result)
    return result


def _verify_batch_views(
    destination: Path,
    receipt: dict[str, Any],
    indices: list[int],
    *,
    check_digests: bool,
    view_count: int,
) -> None:
    """Reject incomplete frame inventories and verify the bytes of resumed views."""
    expected_folders = {f"perspective/images/view-{index:02d}" for index in range(view_count)}
    frames = receipt["frames"]
    cameras = receipt["cameras"]
    paths = [Path(row["image_path"]) for row in frames]
    expected = {(frame, folder) for frame in indices for folder in expected_folders}
    actual = {
        (row["source_frame_index"], str(path.parent)) for row, path in zip(frames, paths)
    }
    if (
        {row["folder"] for row in cameras} != expected_folders
        or len(cameras) != len(expected_folders)
        or expected != actual
        or len(set(paths)) != len(frames)
        or len(frames) != len(expected)
    ):
        raise ValueError(f"completed batch has incomplete projected views: {destination.name}")
    root = destination.resolve()
    for row, path in zip(frames, paths):
        file = (destination / path).resolve()
        if (
            not file.is_relative_to(root)
            or not file.is_file()
            or (check_digests and sha256_file(file) != row["sha256"])
        ):
            raise ValueError(f"completed batch has a missing or invalid view: {file}")


def finalize_i360_source(
    output: Path,
    *,
    perspective_size: int = 1280,
    fov_degrees: float = 110,
    pitch_degrees: float = -20,
    yaws: Sequence[float] = DEFAULT_PANORAMA_YAWS,
    pitches: Sequence[float] | None = None,
    eval_captures: Sequence[int] | None = None,
    source_identity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate cached native samples and finish projections without stitching them again.

    ``pitches`` gives one pitch for each yaw. Without it, every view uses ``pitch_degrees``.
    ``eval_captures`` lists the held-out source frames of the whole plan. This call uses
    those that the export retained.
    """
    selection = json.loads((output / "sampling.json").read_text())
    if source_identity is not None:
        previous = selection.get("source_identity", {})
        if previous.get("objects") != source_identity.get("objects"):
            raise ValueError("cached panorama source objects differ from the requested source")
        selection["original_source_identity"] = previous
        selection["source_identity"] = source_identity
        selection["identity_rebinding_basis"] = "unchanged_native_media_objects"
    requested = selection["frame_indices"]
    frame_count = int(selection["source_probe"]["streams"][0]["nb_frames"])
    indices = validate_mediasdk_frame_export(
        output / "panoramas",
        requested,
        source_frame_count=frame_count,
        allow_terminal_frame_missing=requested[-1] == frame_count - 1,
    )
    fps = selection["native_fps"]
    selection = {
        **selection,
        "requested_frame_indices": requested,
        "frame_indices": indices,
        "omitted_terminal_frame_indices": sorted(set(requested) - set(indices)),
    }
    projection = prepare_equirectangular_views(
        output / "panoramas",
        output / "perspective",
        frame_indices=indices,
        image_size=perspective_size,
        fov_degrees=fov_degrees,
        pitch_degrees=pitch_degrees,
        yaws=yaws,
        pitches=pitches,
        eval_captures=None
        if eval_captures is None
        else sorted(set(eval_captures) & set(indices)),
    )
    for frame in projection["frames"]:
        frame["image_path"] = "perspective/" + frame["image_path"]
        frame["sha256"] = sha256_file(output / frame["image_path"])
        frame["source_time_seconds"] = frame["source_frame_index"] / fps
    for camera in projection["cameras"]:
        camera["folder"] = "perspective/" + camera["folder"]
    result = {
        **selection,
        **projection,
        "status": "prepared_images",
        "world_poses": "not_estimated",
    }
    (output / "prepared-source.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"Prepared {len(projection['frames'])} perspective images", flush=True)
    return result


def _angles(text: str) -> list[float]:
    """Parse a comma-separated list of angles in degrees."""
    return [float(value) for value in text.split(",")]


def main(argv: list[str] | None = None) -> int:
    """Prepare one logical source clip using explicit sampling and projection settings."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", action="append", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--sample-fps", type=float, default=2)
    parser.add_argument("--max-frames", type=int, help="Optional cap for a comparison run")
    parser.add_argument("--start-seconds", type=float, default=0)
    parser.add_argument("--end-seconds", type=float)
    parser.add_argument("--panorama-size", default="4096x2048")
    parser.add_argument("--perspective-size", type=int, default=1280)
    parser.add_argument("--fov-degrees", type=float, default=110)
    parser.add_argument("--pitch-degrees", type=float, default=-20)
    parser.add_argument(
        "--yaws",
        type=_angles,
        default=list(DEFAULT_PANORAMA_YAWS),
        help="Comma-separated face yaws in degrees. A plan made before December 20 resumes "
        "only with 0,90,180,-90",
    )
    parser.add_argument(
        "--pitches", type=_angles, help="Comma-separated face pitches, one for each yaw"
    )
    parser.add_argument(
        "--stitch-type", choices=("template", "optflow", "aiflow"), default="optflow"
    )
    parser.add_argument("--image-processing-accel", choices=("auto", "cpu"), default="cpu")
    parser.add_argument("--source-identity")
    parser.add_argument("--batch-size", type=int, help="Publish a checkpoint per sample batch")
    parser.add_argument(
        "--scratch-dir", type=Path, help="Use this workspace before batch publication"
    )
    parser.add_argument("--finalize-existing", action="store_true")
    parser.add_argument("--eval-every", type=int, help="Hold out every nth capture")
    parser.add_argument("--eval-offset", type=int, default=0, help="Position of the first one")
    args = parser.parse_args(argv)
    if args.finalize_existing:
        if args.batch_size is not None or args.scratch_dir is not None:
            parser.error("cached projection finalization does not accept batch options")
        finalize_i360_source(
            Path(args.output),
            perspective_size=args.perspective_size,
            fov_degrees=args.fov_degrees,
            pitch_degrees=args.pitch_degrees,
            yaws=args.yaws,
            pitches=args.pitches,
            eval_captures=None
            if args.eval_every is None
            else held_out_captures(
                json.loads((Path(args.output) / "sampling.json").read_text())["frame_indices"],
                every=args.eval_every,
                offset=args.eval_offset,
            ),
            source_identity=json.loads(Path(args.source_identity).read_text())
            if args.source_identity
            else None,
        )
        return 0
    prepare_i360_source(
        [Path(path) for path in args.input],
        Path(args.output),
        sample_fps=args.sample_fps,
        max_frames=args.max_frames,
        start_seconds=args.start_seconds,
        end_seconds=args.end_seconds,
        panorama_size=args.panorama_size,
        perspective_size=args.perspective_size,
        fov_degrees=args.fov_degrees,
        pitch_degrees=args.pitch_degrees,
        yaws=args.yaws,
        pitches=args.pitches,
        stitch_type=args.stitch_type,
        image_processing_accel=args.image_processing_accel,
        batch_size=args.batch_size,
        scratch_dir=args.scratch_dir,
        eval_every=args.eval_every,
        eval_offset=args.eval_offset,
        source_identity=json.loads(Path(args.source_identity).read_text())
        if args.source_identity
        else None,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["prepare_i360_source", "finalize_i360_source", "sample_frame_indices"]
