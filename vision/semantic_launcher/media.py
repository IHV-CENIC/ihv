"""Inspect IHV source videos and publish deterministic SAM3 review media.

Kubernetes Jobs run this module on the shared scratch volume. The controller
only trusts manifests published after all source and output checks pass.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess

from common.io.file_hashes import sha256_file

from vision.semantic_launcher.contracts import OUTPUT_ROOT, output_prefix, validate_source_key
from vision.semantic_launcher.storage import BUCKET, client as _s3, read_json as _json
from vision.semantic_launcher.storage import write_json as _put_json

SCRATCH = Path("/scratch/semantic-selfservice")
WIDTH = 1536
HEIGHT = 1536
SEGMENT_SECONDS = 30


def _run(*command: str) -> str:
    try:
        return subprocess.run(command, check=True, text=True, capture_output=True).stdout
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"{' '.join(command[:2])} failed: {exc.stderr[-4000:]}") from exc


def _probe(path: Path) -> dict:
    return json.loads(
        _run(
            "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)
        )
    )


def _source_path(identifier: str, key: str) -> Path:
    suffix = Path(key).suffix.lower()
    return SCRATCH / identifier / f"source{suffix}"


def _source_frame_count(path: Path, ordinal: int, stream: dict) -> int:
    declared = stream.get("nb_frames", "")
    if str(declared).isdigit() and int(declared) > 0:
        return int(declared)
    counted = json.loads(
        _run(
            "ffprobe",
            "-v",
            "error",
            "-count_frames",
            "-select_streams",
            f"v:{ordinal}",
            "-show_entries",
            "stream=nb_read_frames",
            "-of",
            "json",
            str(path),
        )
    )["streams"][0].get("nb_read_frames")
    if not str(counted).isdigit() or int(counted) < 1:
        raise ValueError(f"cannot count frames in source stream {ordinal}")
    return int(counted)


def _get_source(s3, identity: dict, identifier: str) -> Path:
    """Reuse or download source bytes after checking their selected S3 identity.

    Args:
        s3: S3 client for length, ETag, and download operations.
        identity: Selected key, ETag, and size, with an optional expected digest.
        identifier: Scratch-directory identifier for the inspection or run.

    Returns:
        Checked local source path. Add its digest to ``identity`` in place.

    Raises:
        ValueError: If the source key, S3 identity, length, or expected digest differs.
        OSError: If local source bytes cannot be inspected or hashed.

    Compare S3 identity before and after materializing the local file.
    """
    key = validate_source_key(identity["key"])
    obj = s3.head_object(Bucket=BUCKET, Key=key)
    if obj["ETag"] != identity["etag"] or obj["ContentLength"] != identity["size"]:
        raise ValueError("source object changed after selection; inspect it again")
    path = _source_path(identifier, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.stat().st_size != identity["size"]:
        s3.download_file(BUCKET, key, str(path))
    if path.stat().st_size != identity["size"]:
        raise ValueError("source download size differs from S3")
    current = s3.head_object(Bucket=BUCKET, Key=key)
    if current["ETag"] != identity["etag"] or current["ContentLength"] != identity["size"]:
        raise ValueError("source object changed during download; inspect it again")
    digest = sha256_file(path)
    if expected := identity.get("sha256"):
        if digest != expected:
            raise ValueError("source download checksum differs from inspection")
    identity["sha256"] = digest
    return path


def inspect() -> None:
    """Probe the selected source, publish video-stream metadata and previews."""

    identity = json.loads(os.environ["SOURCE_IDENTITY_JSON"])
    identifier = os.environ["INSPECTION_ID"]
    s3 = _s3()
    source = _get_source(s3, identity, identifier)
    probe = _probe(source)
    duration = float(probe.get("format", {}).get("duration") or 0)
    preview_second = min(5.0, duration / 2) if duration > 0 else 0.0
    streams = []
    for ordinal, video in enumerate(
        stream for stream in probe["streams"] if stream.get("codec_type") == "video"
    ):
        if not video.get("width") or not video.get("height"):
            raise ValueError(f"video stream {ordinal} has no frame dimensions")
        preview = source.parent / f"preview-{ordinal}.jpg"
        for second in (preview_second, 0.0):
            try:
                _run(
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-ss",
                    str(second),
                    "-i",
                    str(source),
                    "-map",
                    f"0:v:{ordinal}",
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=768:768:flags=lanczos",
                    "-q:v",
                    "3",
                    "-y",
                    str(preview),
                )
            except RuntimeError:
                if second == 0.0:
                    raise
            if preview.is_file() and preview.stat().st_size:
                break
        if not preview.is_file() or preview.stat().st_size == 0:
            raise ValueError(f"video stream {ordinal} has no preview frame")
        preview_key = f"{OUTPUT_ROOT}/inspections/{identifier}/preview-{ordinal}.jpg"
        s3.upload_file(
            str(preview), BUCKET, preview_key, ExtraArgs={"ContentType": "image/jpeg"}
        )
        streams.append(
            {
                "ordinal": ordinal,
                "ffprobe_index": video["index"],
                "codec": video.get("codec_name"),
                "width": video["width"],
                "height": video["height"],
                "frame_rate": video.get("avg_frame_rate") or video.get("r_frame_rate"),
                "frames": _source_frame_count(source, ordinal, video),
                "preview_key": preview_key,
            }
        )
    if not streams:
        raise ValueError("the selected source has no video stream")
    manifest = {
        "status": "complete",
        "source": identity,
        "duration_seconds": duration,
        "streams": streams,
        "ffprobe": probe,
        "ffmpeg_version": _run("ffmpeg", "-version").splitlines()[0],
    }
    _put_json(s3, f"{OUTPUT_ROOT}/inspections/{identifier}/manifest.json", manifest)
    print(f"inspection complete: {identifier}, {len(streams)} video streams", flush=True)


def _segment_frame_count(path: Path) -> int:
    probe = _probe(path)
    videos = [stream for stream in probe["streams"] if stream.get("codec_type") == "video"]
    if len(videos) != 1 or (videos[0].get("width"), videos[0].get("height")) != (
        WIDTH,
        HEIGHT,
    ):
        raise ValueError(f"invalid prepared video segment: {path}")
    frames = videos[0].get("nb_frames")
    if not frames or not str(frames).isdigit() or int(frames) < 1:
        raise ValueError(f"prepared segment has no frames: {path}")
    return int(frames)


def _upload_checked(s3, path: Path, key: str, content_type: str) -> dict:
    """Hash and upload prepared bytes, then check the stored object length.

    Args:
        s3: S3 client for uploads and stored length checks.
        path: Local prepared segment or review frame.
        key: Destination key within ``BUCKET``.
        content_type: Media type supplied to the upload.

    Returns:
        Manifest record with the key, local byte length, and local digest.

    Raises:
        ValueError: If the stored byte length differs from the local file.
        OSError: If the local file cannot be hashed or inspected.

    This checks remote length. Full verification later reads the stored bytes.
    """
    digest = sha256_file(path)
    size = path.stat().st_size
    s3.upload_file(str(path), BUCKET, key, ExtraArgs={"ContentType": content_type})
    if s3.head_object(Bucket=BUCKET, Key=key)["ContentLength"] != size:
        raise ValueError(f"published object has a different byte count: {key}")
    return {"key": key, "bytes": size, "sha256": digest}


def _extract_samples(segment: Path, directory: Path, frames: int) -> list[tuple[int, Path]]:
    indexes = (
        list(range(frames)) if frames < 3 else [frames // 4, frames // 2, (3 * frames) // 4]
    )
    if len(set(indexes)) != len(indexes):
        raise ValueError(f"review sample indexes are not distinct: {segment}")
    expression = "+".join(f"eq(n\\,{index})" for index in indexes)
    pattern = directory / "sample-%d.png"
    _run(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(segment),
        "-vf",
        f"select={expression}",
        "-fps_mode",
        "passthrough",
        "-frames:v",
        str(len(indexes)),
        "-y",
        str(pattern),
    )
    paths = [directory / f"sample-{index}.png" for index in range(1, len(indexes) + 1)]
    if any(not path.is_file() or path.stat().st_size == 0 for path in paths):
        raise ValueError(f"could not extract all review frames: {segment}")
    return list(zip(indexes, paths, strict=True))


def _encode_command(source: Path, source_ordinal: int, directory: Path) -> tuple[str, ...]:
    """Return the ffmpeg command that encodes one source stream into sealed segments.

    The scale filter names the limited output range. Without it, ffmpeg 7 keeps the full range
    of a camera source, but ffmpeg 5 converted it to the limited range of the earlier runs.
    """

    return (
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-map",
        f"0:v:{source_ordinal}",
        "-an",
        "-vf",
        f"scale={WIDTH}:{HEIGHT}:flags=lanczos:out_range=tv,format=yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        "-threads",
        "6",
        "-g",
        "30",
        "-keyint_min",
        "30",
        "-sc_threshold",
        "0",
        "-fps_mode",
        "passthrough",
        "-f",
        "segment",
        "-segment_time",
        str(SEGMENT_SECONDS),
        "-reset_timestamps",
        "1",
        str(directory / "segment-%03d.mp4"),
    )


def prepare() -> None:
    """Encode sealed stream segments and sampled CVAT frames from one source."""

    spec = json.loads(os.environ["RUN_SPEC_JSON"])
    identifier = spec["id"]
    s3 = _s3()
    inspection = _json(s3, f"{OUTPUT_ROOT}/inspections/{spec['inspection_id']}/manifest.json")
    identity = inspection["source"]
    source = _get_source(s3, identity, spec["inspection_id"])
    prefix = output_prefix(identifier)
    run_dir = SCRATCH / spec["inspection_id"] / f"run-{identifier}"
    run_dir.mkdir(parents=True, exist_ok=True)
    selected = {stream["ordinal"]: stream for stream in inspection["streams"]}
    manifest = {
        "status": "complete",
        "inspection_id": spec["inspection_id"],
        "source": identity,
        "profile": spec["profile"],
        "revision": spec["revision"],
        "profile_hashes": spec["profile_hashes"],
        "launcher_image": spec["launcher_image"],
        "gpu_image": spec["gpu_image"],
        "model_etag": spec["model_etag"],
        "runtime_etag": spec["runtime_etag"],
        "representation": "raw_fisheye_scaled_h264_1536_crf16",
        "encoding": {
            "video_codec": "libx264",
            "size": [WIDTH, HEIGHT],
            "preset": "veryfast",
            "crf": 16,
            "fps_mode": "passthrough",
            "segment_seconds": SEGMENT_SECONDS,
            "review_samples_per_segment": 3,
        },
        "segment_seconds": SEGMENT_SECONDS,
        "ffmpeg_version": _run("ffmpeg", "-version").splitlines()[0],
        "streams": [],
    }
    for output_stream, source_ordinal in enumerate(spec["streams"]):
        metadata = selected[source_ordinal]
        directory = run_dir / f"stream{output_stream}"
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir()
        command = _encode_command(source, source_ordinal, directory)
        _run(*command)
        segments = sorted(directory.glob("segment-*.mp4"))
        if not segments or len(segments) > 999:
            raise ValueError("preparation produced an invalid segment count")
        stream_manifest = {
            "output_stream": output_stream,
            "source_video_ordinal": source_ordinal,
            "source_stream_index": metadata["ffprobe_index"],
            "source_frames": metadata["frames"],
            "source_metadata": metadata,
            "ffmpeg_argv": list(command),
            "segments": [],
        }
        total_frames = 0
        review_image_number = 0
        for segment_number, segment in enumerate(segments):
            if segment.name != f"segment-{segment_number:03d}.mp4":
                raise ValueError("prepared segments are not contiguous")
            frames = _segment_frame_count(segment)
            media = _upload_checked(
                s3,
                segment,
                f"{prefix}/segments/stream{output_stream}/{segment.name}",
                "video/mp4",
            )
            sample_files = _extract_samples(segment, directory, frames)
            samples = []
            for frame_index, image in sample_files:
                review_image_number += 1
                image_number = review_image_number
                published = _upload_checked(
                    s3,
                    image,
                    f"{prefix}/review/stream{output_stream}/frames/"
                    f"raw-fisheye-{image_number:06d}.png",
                    "image/png",
                )
                samples.append(
                    {"frame": frame_index, "image_number": image_number, **published}
                )
                image.unlink()
            stream_manifest["segments"].append(
                {
                    "number": segment_number,
                    "frames": frames,
                    "media": media,
                    "samples": samples,
                }
            )
            total_frames += frames
            segment.unlink()
            print(
                f"prepared stream={output_stream} segment={segment_number} frames={frames}",
                flush=True,
            )
        if total_frames != metadata["frames"]:
            raise ValueError(
                f"stream {source_ordinal}: {total_frames} prepared frames differ from "
                f"{metadata['frames']} source frames"
            )
        stream_manifest["frames"] = total_frames
        manifest["streams"].append(stream_manifest)
    _put_json(s3, f"{prefix}/manifest.json", manifest)
    shutil.rmtree(run_dir)
    source.unlink(missing_ok=True)
    print(f"preparation complete: {identifier}", flush=True)


if __name__ == "__main__":
    match os.environ.get("MEDIA_ACTION"):
        case "inspect":
            inspect()
        case "prepare":
            prepare()
        case value:
            raise ValueError(f"invalid media action: {value}")
