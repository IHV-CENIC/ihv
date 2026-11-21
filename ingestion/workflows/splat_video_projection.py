"""Project sampled panoramas into calibrated views without losing capture positions."""

from __future__ import annotations

from collections.abc import Sequence
import json
import math
from pathlib import Path
import subprocess
from typing import Any

DEFAULT_PANORAMA_YAWS = (0, 90, 180, -90)


def colmap_panorama_rig(
    cameras: Sequence[dict[str, Any]], *, image_prefix: str = ""
) -> dict[str, Any]:
    """Bind colocated perspective views to their known reference-camera rotations.

    All cameras must use the same projection pitch. Prefixes are relative to the
    COLMAP image root; a caller can add a source prefix when assembling clips.
    """
    if not cameras or any(c["pitch_degrees"] != cameras[0]["pitch_degrees"] for c in cameras):
        raise ValueError("panorama rig cameras must share one projection pitch")
    rig_cameras = []
    pitch = math.radians(-cameras[0]["pitch_degrees"])
    for view, camera in enumerate(cameras):
        relative_yaw = math.radians(-(camera["yaw_degrees"] - cameras[0]["yaw_degrees"]))
        sine = math.sin(relative_yaw / 2)
        sensor = {
            "image_prefix": image_prefix + Path(camera["folder"]).name + "/",
            "camera_model_name": camera["model"],
            "camera_params": camera["params"],
        }
        if view == 0:
            sensor["ref_sensor"] = True
        else:
            # FFmpeg v360 uses camera_from_panorama = Rx(-pitch) Ry(-yaw).
            sensor["cam_from_rig_rotation"] = [
                math.cos(relative_yaw / 2),
                0.0,
                sine * math.cos(pitch),
                sine * math.sin(pitch),
            ]
            sensor["cam_from_rig_translation"] = [0.0, 0.0, 0.0]
        rig_cameras.append(sensor)
    return {"cameras": rig_cameras}


def prepare_equirectangular_views(
    panoramas: Path,
    output: Path,
    *,
    frame_indices: Sequence[int],
    image_size: int = 1280,
    fov_degrees: float = 110,
    pitch_degrees: float = -20,
    yaws: Sequence[float] = DEFAULT_PANORAMA_YAWS,
    ffmpeg_binary: str = "ffmpeg",
) -> dict[str, Any]:
    """Export one camera folder per view and retain physical-frame membership.

    The input filenames are zero-based source frame indices, as exported by MediaSDK.
    Intrinsics describe square pinhole images. The manifest keeps each physical position
    together for evaluation splits before reprojection. It does not supply world poses.
    Require a new output directory so retries cannot use stale frames.
    """
    indices = list(frame_indices)
    if (
        not indices
        or any(isinstance(i, bool) or not isinstance(i, int) or i < 0 for i in indices)
        or indices != sorted(set(indices))
    ):
        raise ValueError("panorama frame indices must be ordered unique nonnegative integers")
    if isinstance(image_size, bool) or image_size <= 0 or image_size % 2:
        raise ValueError("projection image size must be a positive even integer")
    if not math.isfinite(fov_degrees) or not 0 < fov_degrees < 180:
        raise ValueError("projection field of view must be between zero and 180 degrees")
    if not math.isfinite(pitch_degrees) or not -90 <= pitch_degrees <= 90:
        raise ValueError("projection pitch must be between -90 and 90 degrees")
    if not yaws or any(not math.isfinite(yaw) for yaw in yaws):
        raise ValueError("projection yaws must be finite and distinct")
    # FFmpeg accepts yaw only within [-180, 180]; equivalent turns must not
    # silently create duplicate cameras (for example 0 and 360 degrees).
    normalized_yaws = [(yaw + 180) % 360 - 180 for yaw in yaws]
    if len(set(normalized_yaws)) != len(normalized_yaws):
        raise ValueError("projection yaws must be finite and distinct")
    sources = [panoramas / f"{index}.jpg" for index in indices]
    if any(not path.is_file() or path.stat().st_size == 0 for path in sources):
        raise ValueError("requested panorama frame is missing or empty")
    output.mkdir(parents=True, exist_ok=False)
    sequence = output / "panorama-sequence"
    sequence.mkdir()
    for ordinal, source in enumerate(sources, 1):
        (sequence / f"frame_{ordinal:06d}.jpg").symlink_to(source.resolve())
    focal = image_size / (2 * math.tan(math.radians(fov_degrees) / 2))
    frames: list[dict[str, Any]] = []
    cameras: list[dict[str, Any]] = []
    for view, yaw in enumerate(normalized_yaws):
        folder = f"images/view-{view:02d}"
        destination = output / folder
        destination.mkdir(parents=True)
        subprocess.run(
            [
                ffmpeg_binary,
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(sequence / "frame_%06d.jpg"),
                "-vf",
                f"v360=input=equirect:output=flat:w={image_size}:h={image_size}:h_fov={fov_degrees}:v_fov={fov_degrees}:yaw={yaw}:pitch={pitch_degrees}",
                "-q:v",
                "3",
                str(destination / "frame_%06d.jpg"),
            ],
            check=True,
        )
        expected = {f"frame_{ordinal:06d}.jpg" for ordinal in range(1, len(indices) + 1)}
        files = list(destination.iterdir())
        if {path.name for path in files} != expected or any(
            path.stat().st_size == 0 for path in files
        ):
            raise RuntimeError("perspective projection did not produce all requested images")
        cameras.append(
            {
                "folder": folder,
                "model": "PINHOLE",
                "width": image_size,
                "height": image_size,
                "params": [focal, focal, image_size / 2, image_size / 2],
                "yaw_degrees": yaw,
                "pitch_degrees": pitch_degrees,
                "fov_degrees": fov_degrees,
            }
        )
        frames.extend(
            {
                "source_frame_index": index,
                "physical_capture_id": f"frame-{index}",
                "image_path": f"{folder}/frame_{ordinal:06d}.jpg",
                "camera_folder": folder,
            }
            for ordinal, index in enumerate(indices, 1)
        )
    result = {
        "schema_version": 1,
        "cameras": cameras,
        "frames": frames,
        "evaluation_split_unit": "physical_capture_id",
        "world_poses": "not_estimated",
    }
    result["colmap_rig"] = colmap_panorama_rig(cameras)
    (output / "rig.json").write_text(json.dumps([result["colmap_rig"]], indent=2) + "\n")
    (output / "projection.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


__all__ = ["DEFAULT_PANORAMA_YAWS", "prepare_equirectangular_views", "colmap_panorama_rig"]
