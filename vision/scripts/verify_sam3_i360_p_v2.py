"""Verify dense revised I360 concepts and the derived dirt mask on both streams."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import boto3
from vision.cvat.scripts.import_sam3_i360_p_review_masks import secret_data
from vision.scripts.sam3_marker_validation import has_matching_data_object

BUCKET = "ihv-cenic"
SOURCE_PREFIX = "_cvat/semantic/i360-p-20260724-161356-001"
OUTPUT_PREFIX = f"{SOURCE_PREFIX}-v2"
PROMPTS = json.loads(
    (Path(__file__).resolve().parents[1] / "vineyard-semantic-v2.prompts.json").read_text()
)
CLASSES = (*PROMPTS, "dirt")
EXPECTED_FRAMES = 28159


def read_json(s3, key: str) -> dict:
    """Fetch one marker or source manifest from the configured bucket."""
    return json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


def main() -> None:
    """Validate every new marker and report coverage across both source streams."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partial", action="store_true", help="report an active run")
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
        for page in s3.get_paginator("list_objects_v2").paginate(
            Bucket=BUCKET, Prefix=OUTPUT_PREFIX
        )
        for item in page.get("Contents", [])
    }
    manifest = read_json(s3, f"{SOURCE_PREFIX}/manifest.json")
    streams = read_json(s3, f"{SOURCE_PREFIX}/source-streams.json")["streams"]
    source_frames = {
        stream["index"]: int(stream["nb_frames"])
        for stream in streams
        if stream["codec_type"] == "video"
    }
    if manifest["segments_per_stream"] != 32 or source_frames != {
        0: EXPECTED_FRAMES,
        1: EXPECTED_FRAMES,
    }:
        raise ValueError("source manifest/frame count mismatch")
    marker_keys = [
        f"{OUTPUT_PREFIX}/candidates/stream{stream}/segment-{segment:03d}/{name}.json"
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
                key = (
                    f"{OUTPUT_PREFIX}/candidates/stream{stream}/"
                    f"segment-{segment:03d}/{name}.json"
                )
                marker = markers.get(key)
                if marker is None:
                    if not args.partial:
                        failures.append(f"missing marker: {key}")
                    continue
                valid = (
                    marker.get("status") == "complete"
                    and marker.get("review_status") == "unreviewed_candidate"
                    and marker.get("stream") == stream
                    and marker.get("segment") == segment
                    and marker.get("label") == name
                    and marker.get("frames") == expected_frames
                    and marker.get("height") == 1536
                    and marker.get("width") == 1536
                    and marker.get("shape") == [expected_frames, 294912]
                    and marker.get("dtype") == "uint8"
                    and marker.get("bit_order") == "big"
                    and has_matching_data_object(marker, objects)
                )
                if name in PROMPTS:
                    valid = valid and marker.get("prompt") == PROMPTS[name]
                else:
                    valid = (
                        valid
                        and marker.get("algorithm") == "bare-soil-minus-dry-grass-v1"
                        and set(marker.get("inputs", {})) == {"bare_soil", "ground_cover"}
                    )
                if not valid:
                    failures.append(f"invalid marker/data: {key}")
        for name in CLASSES:
            matches = [
                markers.get(
                    f"{OUTPUT_PREFIX}/candidates/stream{stream}/"
                    f"segment-{segment:03d}/{name}.json"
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
            print(
                f"stream={stream} class={name} segments={count}/32 "
                f"frames={frames}/{EXPECTED_FRAMES} positive={positive} "
                f"mean_coverage={coverage:.4f}"
            )
            if not args.partial and (count != 32 or frames != EXPECTED_FRAMES):
                failures.append(f"incomplete class: stream {stream} {name}")
    if failures:
        raise ValueError("\n".join(failures))
    print("verification complete" if not args.partial else "partial verification complete")


if __name__ == "__main__":
    main()
