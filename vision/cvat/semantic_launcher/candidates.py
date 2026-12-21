"""Validate packed semantic candidates and derive dirt before CVAT writes.

The postprocess worker calls this owner for dirt derivation and complete input
verification. S3 markers bind each compressed array to its stream, segment,
label, geometry, byte count, and digest. Arrays remain memory-mapped while read.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import numpy as np
import zstandard as zstd
from botocore.exceptions import ClientError
from common.io.file_hashes import sha256_file
from common.s3.client import is_missing_object_error
from vision.cvat.semantic_launcher.contracts import GPU_LABELS, output_prefix
from vision.cvat.semantic_launcher.storage import BUCKET, read_optional_json, upload_checked
from vision.cvat.semantic_launcher.storage import client as s3_client
from vision.cvat.semantic_launcher.storage import read_json as get_json
from vision.cvat.semantic_launcher.storage import write_json as put_json

HEIGHT = WIDTH = 1536
PACKED_WIDTH = HEIGHT * WIDTH // 8


def check_s3_object(s3, record: dict) -> None:
    """Read back and hash one prepared video segment or review frame.

    Args:
        s3: S3 client used to stream the object body.
        record: Manifest record with ``key``, ``bytes``, and ``sha256`` fields.

    Raises:
        ValueError: If the actual length or digest differs from the manifest.
    """
    obj = s3.get_object(Bucket=BUCKET, Key=record["key"])
    import hashlib

    digest = hashlib.sha256()
    size = 0
    for block in obj["Body"].iter_chunks(chunk_size=4 * 1024 * 1024):
        digest.update(block)
        size += len(block)
    if size != record["bytes"] or digest.hexdigest() != record["sha256"]:
        raise ValueError(f"prepared media checksum mismatch: {record['key']}")


def marker_key(prefix: str, stream: int, segment: int, label: str) -> str:
    """Return the marker key for one run-relative candidate.

    Args:
        prefix: Run output prefix.
        stream: Manifest stream index.
        segment: Manifest segment index.
        label: Candidate class name.

    Returns:
        JSON marker key with a zero-padded segment number.
    """
    return f"{prefix}/candidates/stream{stream}/segment-{segment:03d}/{label}.json"


def checked_marker(
    s3,
    prefix: str,
    stream: int,
    segment: int,
    label: str,
    frames: int,
    *,
    download: Path | None = None,
) -> dict:
    """Validate one candidate marker and optionally download its compressed array.

    Args:
        s3: S3 client for marker reads, length checks, and downloads.
        prefix: Run output prefix.
        stream: Expected manifest stream index.
        segment: Expected manifest segment index.
        label: Expected candidate class name.
        frames: Expected array frame count.
        download: Destination for an optional download with digest verification.

    Returns:
        Validated marker with its original fields.

    Raises:
        ValueError: If marker fields, data key, length, or downloaded digest differ.
        KeyError: If the marker lacks a required data field.

    A call without ``download`` checks the object length but does not read its bytes.
    """
    key = marker_key(prefix, stream, segment, label)
    marker = get_json(s3, key)
    expected = {
        "status": "complete",
        "review_status": "unreviewed_candidate",
        "stream": stream,
        "segment": segment,
        "label": label,
        "frames": frames,
        "height": HEIGHT,
        "width": WIDTH,
        "shape": [frames, PACKED_WIDTH],
        "dtype": "uint8",
        "bit_order": "big",
    }
    for field, value in expected.items():
        if marker.get(field) != value:
            raise ValueError(f"invalid {field} in {key}: {marker.get(field)!r}")
    data_key = marker["data_key"]
    if data_key != key.removesuffix(".json") + ".packed.npy.zst":
        raise ValueError(f"invalid data key in {key}")
    if s3.head_object(Bucket=BUCKET, Key=data_key)["ContentLength"] != marker["data_bytes"]:
        raise ValueError(f"mask byte count mismatch: {data_key}")
    if download is not None:
        s3.download_file(BUCKET, data_key, str(download))
        if sha256_file(download) != marker["sha256"]:
            raise ValueError(f"mask checksum mismatch: {data_key}")
    return marker


def load_mask(compressed: Path, raw: Path, frames: int):
    """Decompress a candidate and return its validated memory-mapped array.

    Args:
        compressed: Zstandard-compressed NumPy array.
        raw: Destination overwritten with the decompressed array.
        frames: Required number of packed frames.

    Returns:
        Read-only array with uint8 values and shape ``(frames, PACKED_WIDTH)``.

    Raises:
        ValueError: If NumPy loading fails or the array dtype or shape differs.

    The caller releases the array before removing its backing file.
    """
    with compressed.open("rb") as source, raw.open("wb") as target:
        zstd.ZstdDecompressor().copy_stream(source, target)
    masks = np.load(raw, mmap_mode="r")
    if masks.dtype != np.uint8 or masks.shape != (frames, PACKED_WIDTH):
        raise ValueError(f"invalid packed mask array: {compressed}")
    return masks


def derive_dirt() -> None:
    """Publish bare-soil bits that are absent from the ground-cover candidate.

    Read ``RUN_SPEC_JSON`` and ``SEGMENT_COORD`` from the worker environment.
    Validate and download both inputs before checking for a reusable dirt marker.
    Reuse requires matching input identities and a valid existing marker.
    Otherwise upload the derived compressed array, check its length, and publish
    the completion marker. Temporary arrays are removed when the call exits.

    Raises:
        ValueError: If input validation or the uploaded byte count fails.
        ClientError: If an S3 call fails except for a missing existing marker.
    """
    spec = json.loads(os.environ["RUN_SPEC_JSON"])
    prefix = output_prefix(spec["id"])
    stream, segment = (int(x) for x in os.environ["SEGMENT_COORD"].split(":"))
    s3 = s3_client()
    manifest = get_json(s3, f"{prefix}/manifest.json")
    frames = manifest["streams"][stream]["segments"][segment]["frames"]
    with tempfile.TemporaryDirectory(prefix="semantic-dirt-") as temporary:
        work = Path(temporary)
        sources = {}
        masks = {}
        for label in ("bare_soil", "ground_cover"):
            compressed, raw = work / f"{label}.zst", work / f"{label}.npy"
            marker = checked_marker(
                s3, prefix, stream, segment, label, frames, download=compressed
            )
            sources[label] = {"data_key": marker["data_key"], "sha256": marker["sha256"]}
            masks[label] = load_mask(compressed, raw, frames)
        key = marker_key(prefix, stream, segment, "dirt")
        old = read_optional_json(s3, key)
        if old is not None and old.get("inputs") == sources:
            try:
                checked_marker(s3, prefix, stream, segment, "dirt", frames)
            except ClientError as exc:
                # A missing data object means the marker is stale, so derive it again.
                if not is_missing_object_error(exc):
                    raise
            else:
                print(f"reuse {key}", flush=True)
                return
        raw = work / "dirt.npy"
        result = np.lib.format.open_memmap(
            raw, mode="w+", dtype=np.uint8, shape=(frames, PACKED_WIDTH)
        )
        positive = 0
        for frame in range(frames):
            packed = np.bitwise_and(
                masks["bare_soil"][frame], np.bitwise_not(masks["ground_cover"][frame])
            )
            result[frame] = packed
            positive += bool(packed.any())
        result.flush()
        del result, masks
        compressed = work / "dirt.zst"
        with raw.open("rb") as source, compressed.open("wb") as target:
            zstd.ZstdCompressor(level=6, threads=2).copy_stream(source, target)
        data_key = key.removesuffix(".json") + ".packed.npy.zst"
        published = upload_checked(s3, compressed, data_key)
        put_json(
            s3,
            key,
            {
                "status": "complete",
                "review_status": "unreviewed_candidate",
                "stream": stream,
                "segment": segment,
                "label": "dirt",
                "frames": frames,
                "height": HEIGHT,
                "width": WIDTH,
                "shape": [frames, PACKED_WIDTH],
                "dtype": "uint8",
                "bit_order": "big",
                "data_key": data_key,
                "data_bytes": published["bytes"],
                "sha256": published["sha256"],
                "positive_frames": positive,
                "algorithm": "bare-soil-minus-ground-cover-v1",
                "inputs": sources,
                "source_video": manifest["streams"][stream]["segments"][segment]["media"][
                    "key"
                ],
            },
        )
        print(f"derived stream={stream} segment={segment} frames={frames}", flush=True)


def verify_all(s3, manifest: dict, prefix: str) -> dict:
    """Read and validate every mask array before any CVAT write.

    Args:
        s3: S3 client for full media reads and candidate downloads.
        manifest: Prepared stream records, segments, frames, and review samples.
        prefix: Run output prefix.

    Returns:
        Ordered stream summaries with frame, segment, and verified-mask counts.

    Raises:
        ValueError: If media, candidates, dirt algorithm, or frame totals differ.

    Verify every GPU label and dirt for each segment, then each review sample.
    Remove temporary downloads and decompressed arrays as verification proceeds.
    """
    summary: dict[str, list[dict]] = {"streams": []}
    with tempfile.TemporaryDirectory(prefix="semantic-verify-") as temporary:
        compressed = Path(temporary) / "mask.zst"
        raw = Path(temporary) / "mask.npy"
        for stream, entry in enumerate(manifest["streams"]):
            count = 0
            for segment, detail in enumerate(entry["segments"]):
                frames = detail["frames"]
                check_s3_object(s3, detail["media"])
                for label in (*GPU_LABELS, "dirt"):
                    marker = checked_marker(
                        s3, prefix, stream, segment, label, frames, download=compressed
                    )
                    if (
                        label == "dirt"
                        and marker.get("algorithm") != "bare-soil-minus-ground-cover-v1"
                    ):
                        raise ValueError("dirt algorithm mismatch")
                    masks = load_mask(compressed, raw, frames)
                    del masks
                    compressed.unlink()
                    raw.unlink()
                    count += 1
                for sample in detail["samples"]:
                    check_s3_object(s3, sample)
            if sum(segment["frames"] for segment in entry["segments"]) != entry["frames"]:
                raise ValueError(f"prepared stream {stream} frame count mismatch")
            summary["streams"].append(
                {
                    "stream": stream,
                    "source_video_ordinal": entry["source_video_ordinal"],
                    "frames": entry["frames"],
                    "segments": len(entry["segments"]),
                    "verified_masks": count,
                }
            )
    return summary
