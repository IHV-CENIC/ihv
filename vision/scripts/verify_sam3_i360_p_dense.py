"""Verify every SAM3 I360 P candidate, review sample, and source frame count."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import boto3
from vision.cvat.scripts.import_sam3_i360_p_review_masks import secret_data
from vision.scripts.sam3_marker_validation import has_matching_data_object

BUCKET = "ihv-cenic"
PREFIX = "_cvat/semantic/i360-p-20260724-161356-001"
CLASSES = ("canopy", "ground_soil", "sky_road", "trellis_row", "canopy_refined")
EXPECTED_FRAMES = 28159


def read_json(s3, key: str) -> dict:
    return json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--partial", action="store_true", help="report a run still in progress"
    )
    args = parser.parse_args()
    creds = secret_data("s3-credentials")
    s3 = boto3.client(
        "s3",
        endpoint_url="https://s3-west.nrp-nautilus.io",
        aws_access_key_id=creds["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=creds["AWS_SECRET_ACCESS_KEY"],
    )
    objects = {
        item["Key"]: item["Size"]
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=PREFIX)
        for item in page.get("Contents", [])
    }
    manifest = read_json(s3, f"{PREFIX}/manifest.json")
    streams = read_json(s3, f"{PREFIX}/source-streams.json")["streams"]
    source_frames = {
        stream["index"]: int(stream["nb_frames"])
        for stream in streams
        if stream["codec_type"] == "video"
    }
    if manifest["segments_per_stream"] != 32 or source_frames != {
        0: EXPECTED_FRAMES,
        1: EXPECTED_FRAMES,
    }:
        raise ValueError(f"source manifest/frame mismatch: {manifest}, {source_frames}")

    marker_keys = [
        f"{PREFIX}/candidates/stream{stream}/segment-{segment:03d}/{name}.json"
        for stream in (0, 1)
        for segment in range(32)
        for name in CLASSES
    ]
    present = [key for key in marker_keys if key in objects]
    with ThreadPoolExecutor(max_workers=12) as pool:
        markers = dict(
            zip(present, pool.map(lambda key: read_json(s3, key), present), strict=True)
        )
    failures = []
    for stream in (0, 1):
        for segment in range(32):
            expected_frames = 900 if segment < 31 else 259
            for name in CLASSES:
                key = f"{PREFIX}/candidates/stream{stream}/segment-{segment:03d}/{name}.json"
                marker = markers.get(key)
                if marker is None:
                    if not args.partial:
                        failures.append(f"missing marker {key}")
                    continue
                if (
                    marker.get("status") != "complete"
                    or marker.get("frames") != expected_frames
                    or marker.get("stream") != stream
                    or marker.get("segment") != segment
                    or marker.get("shape") != [expected_frames, 294912]
                    or marker.get("bit_order") != "big"
                    or marker.get("height") != 1536
                    or marker.get("width") != 1536
                    or not has_matching_data_object(marker, objects)
                ):
                    failures.append(f"invalid marker or data: {key}")
                if name == "canopy_refined":
                    samples = marker.get("samples", [])
                    if len(samples) != 3 or [item["image_number"] for item in samples] != [
                        segment * 3 + offset for offset in (1, 2, 3)
                    ]:
                        failures.append(f"invalid sample map: {key}")
        for kind, suffix in (("frames", ".png"), ("overlays", ".jpg")):
            keys = [
                f"{PREFIX}/review/stream{stream}/{kind}/raw-fisheye-{number:06d}{suffix}"
                for number in range(1, 97)
            ]
            count = sum(objects.get(key, 0) > 0 for key in keys)
            print(f"stream={stream} {kind}={count}/96")
            if count != 96 and not args.partial:
                failures.append(f"stream {stream}: {kind} count {count}/96")
        media_keys = [
            f"{PREFIX}/segments/stream{stream}/segment-{segment:03d}.mp4"
            for segment in range(32)
        ]
        media_count = sum(objects.get(key, 0) > 0 for key in media_keys)
        print(f"stream={stream} media={media_count}/32")
        if media_count != 32:
            failures.append(f"stream {stream}: media count {media_count}/32")
        for name in CLASSES:
            matches = [
                markers.get(
                    f"{PREFIX}/candidates/stream{stream}/segment-{segment:03d}/{name}.json"
                )
                for segment in range(32)
            ]
            count = sum(marker is not None for marker in matches)
            frames = sum(marker["frames"] for marker in matches if marker)
            positive = sum(marker["positive_frames"] for marker in matches if marker)
            coverage = (
                sum(marker["mean_coverage"] * marker["frames"] for marker in matches if marker)
                / frames
                if frames
                else 0.0
            )
            empty_segments = sum(
                marker is not None and marker["positive_frames"] == 0 for marker in matches
            )
            print(
                f"stream={stream} class={name} segments={count}/32 "
                f"frames={frames}/{EXPECTED_FRAMES} positive={positive} "
                f"mean_coverage={coverage:.4f} empty_segments={empty_segments}"
            )
            if not args.partial and (count != 32 or frames != EXPECTED_FRAMES):
                failures.append(f"stream {stream}: {name} incomplete")
    if failures:
        raise ValueError("\n".join(failures))
    print("verification complete" if not args.partial else "partial verification complete")


if __name__ == "__main__":
    main()
