"""Prepare bounded, calibrated image datasets from native Insta360 source clips."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
from typing import Any

from common.io.file_hashes import sha256_file
from ingestion.media.i360_media_sdk_adapter import run_adapter, validate_mediasdk_frame_export
from ingestion.workflows.splat_video_projection import (
    DEFAULT_PANORAMA_YAWS,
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
    stitch_type: str = "optflow",
    image_processing_accel: str = "cpu",
    source_identity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify source bytes, sample stabilized panoramas, and project calibrated camera views.

    One call handles a logical clip, including its lens pair. Recording continuations remain
    separate calls. S3 object identity is checked by the upstream transfer stage; this stage
    records full local SHA-256 digests and every exported image digest for provenance.
    """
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
    output.mkdir(parents=True, exist_ok=False)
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
    (output / "sampling.json").write_text(json.dumps(selection, indent=2) + "\n")
    args = [item for path in inputs for item in ["--input", str(path)]]
    args += [
        "--image-sequence-dir",
        str(output / "panoramas"),
        "--frame-indices",
        ",".join(str(index) for index in indices),
        "--output-size",
        panorama_size,
        "--stitch-type",
        stitch_type,
        "--enable-flowstate",
        "--software-decode",
        "--image-processing-accel",
        image_processing_accel,
    ]
    args += ["--source-frame-count", str(frame_count)]
    if indices[-1] == frame_count - 1:
        args.append("--allow-terminal-frame-missing")
    print(f"Exporting {len(indices)} stabilized panoramas", flush=True)
    run_adapter(args)
    return finalize_i360_source(
        output,
        perspective_size=perspective_size,
        fov_degrees=fov_degrees,
        pitch_degrees=pitch_degrees,
    )


def finalize_i360_source(
    output: Path,
    *,
    perspective_size: int = 1280,
    fov_degrees: float = 110,
    pitch_degrees: float = -20,
    yaws: Sequence[float] = DEFAULT_PANORAMA_YAWS,
    source_identity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate cached native samples and finish projections without stitching them again."""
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
        "--stitch-type", choices=("template", "optflow", "aiflow"), default="optflow"
    )
    parser.add_argument("--image-processing-accel", choices=("auto", "cpu"), default="cpu")
    parser.add_argument("--source-identity")
    parser.add_argument("--finalize-existing", action="store_true")
    args = parser.parse_args(argv)
    if args.finalize_existing:
        finalize_i360_source(
            Path(args.output),
            perspective_size=args.perspective_size,
            fov_degrees=args.fov_degrees,
            pitch_degrees=args.pitch_degrees,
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
        stitch_type=args.stitch_type,
        image_processing_accel=args.image_processing_accel,
        source_identity=json.loads(Path(args.source_identity).read_text())
        if args.source_identity
        else None,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["prepare_i360_source", "finalize_i360_source", "sample_frame_indices"]
