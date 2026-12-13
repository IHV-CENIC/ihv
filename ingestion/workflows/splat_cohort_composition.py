"""Compose a declared cohort of trained Splat tiles on CPU and publish the verified result.

The request is a parameter file. It names each tile's trained work folder, its half-open XY
core, the coverage holds, the output domain, the source-to-world similarity, the claim folder,
and the S3 prefix. The compositor image runs `python -m` on this module.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import time
from typing import Any

import numpy as np

from common.io.file_hashes import sha256_file
from common.s3.client import S3ClientRuntime, build_s3_client, is_missing_object_error
from ingestion.workflows.splat_composition import canonical_similarity, compose_gaussian_tiles


def hold_tiles(request: dict[str, Any], tile_ids: list[str], reason: str) -> dict[str, Any]:
    """Return a copy of the request whose named tiles are coverage holds with one reason."""
    named = set(tile_ids)
    unknown = sorted(named - {tile["id"] for tile in request["tiles"]})
    if unknown:
        raise ValueError(f"Unknown tiles to hold: {', '.join(unknown)}")
    variant = copy.deepcopy(request)
    held = [tile for tile in variant["tiles"] if tile["id"] in named]
    variant["tiles"] = [tile for tile in variant["tiles"] if tile["id"] not in named]
    variant["uncovered_regions"] = variant.get("uncovered_regions", []) + [
        {"id": "hold-" + tile["id"], "bounds": tile["bounds"], "reason": reason}
        for tile in held
    ]
    return variant


def tile_source(work: Path, world: np.ndarray, *, steps: int) -> dict[str, Any]:
    """Read a finished tile's export identity and map its trainer frame to the world."""
    result = json.loads((work / "result.json").read_text())
    if result["actual_checkpoint_step"] != steps - 1:
        raise ValueError(
            f"Tile {work} stopped at step {result['actual_checkpoint_step']}, not {steps - 1}"
        )
    parsers = list(work.rglob("dataparser_transforms.json"))
    if len(parsers) != 1:
        raise ValueError(f"Tile {work} needs one trainer frame, found {len(parsers)}")
    parser = json.loads(parsers[0].read_text())
    trainer = np.eye(4)
    trainer[:3, :] = np.asarray(parser["transform"], dtype="f8") * float(parser["scale"])
    transform = np.asarray(world, dtype="f8") @ np.linalg.inv(trainer)
    canonical_similarity(transform)
    export = result["exports"]["exports/splat.ply"]
    return {
        "transform": transform.tolist(),
        "export": work / "exports/splat.ply",
        "sha256": export["sha256"],
        "bytes": export["bytes"],
    }


def _copy_verified(source: Path, destination: Path, sha256: str) -> None:
    """Copy a file beside its destination, check its hash, and then move it in place."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    pending = destination.with_name(destination.name + ".pending")
    shutil.copyfile(source, pending)
    if sha256_file(pending) != sha256:
        pending.unlink()
        raise ValueError(f"Copy of {source} does not have SHA-256 {sha256}")
    os.replace(pending, destination)


def compose_cohort(request: dict[str, Any], scratch: Path) -> tuple[dict[str, Any], Path]:
    """Stage each verified tile export and compose the cohort with its coverage holds."""
    start = time.monotonic()
    world = np.asarray(request["source_to_world"], dtype="f8")
    steps = int(request.get("steps_per_tile", 4000))
    rows = []
    artifacts = []
    for tile in request["tiles"]:
        source = tile_source(Path(tile["work"]), world, steps=steps)
        staged = scratch / "inputs" / (tile["id"] + ".ply")
        _copy_verified(source["export"], staged, source["sha256"])
        rows.append({**tile, "ply": str(staged), "transform": source["transform"]})
        artifacts.append(
            {
                "id": tile["id"],
                "work": tile["work"],
                "bytes": source["bytes"],
                "sha256": source["sha256"],
            }
        )
    manifest = scratch / "composition.json"
    manifest.write_text(
        json.dumps(
            {
                "bounds": request["bounds"],
                "tiles": rows,
                "uncovered_regions": request.get("uncovered_regions", []),
                "coordinate_units": request.get("coordinate_units", "metres"),
            }
        )
    )
    composed = scratch / "composed.ply"
    proof = compose_gaussian_tiles(manifest, composed, timeout=2400)
    memory_peak = Path("/sys/fs/cgroup/memory.peak")
    proof.update(
        request_id=request["id"],
        source_artifacts=artifacts,
        bounds=request["bounds"],
        steps_per_tile=steps,
        gpu_requested=0,
        source_to_world=world.tolist(),
        composition_seconds=time.monotonic() - start,
        cgroup_memory_peak_bytes=(
            int(memory_peak.read_text()) if memory_peak.exists() else None
        ),
        self_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        child_peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    )
    return proof, composed


def publish_cohort(
    request: dict[str, Any], proof: dict[str, Any], composed: Path, client: Any, *, bucket: str
) -> dict[str, Any]:
    """Copy the composition to the claim and S3 under its hash, and read the object back."""
    root = Path(request["output_root"])
    stitched = root / ("stitched-" + proof["sha256"][:16] + ".ply")
    if stitched.exists():
        if sha256_file(stitched) != proof["sha256"]:
            raise ValueError(f"Claim copy {stitched} differs from the composition")
    else:
        _copy_verified(composed, stitched, proof["sha256"])
    proof = {**proof, "cloud_output": str(stitched)}
    (root / "composition-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    key = f"{request['s3_prefix'].rstrip('/')}/{request['id']}/{stitched.name}"
    try:
        head = client.head_object(Bucket=bucket, Key=key)
    except Exception as error:
        if not is_missing_object_error(error):
            raise
        head = None
    if head is not None and (
        head["ContentLength"] != proof["bytes"]
        or head["Metadata"].get("sha256") != proof["sha256"]
    ):
        raise ValueError(f"Existing object {key} differs from the composition")
    if head is None:
        from boto3.s3.transfer import TransferConfig

        client.upload_file(
            str(composed),
            bucket,
            key,
            ExtraArgs={
                "Metadata": {"sha256": proof["sha256"]},
                "ContentType": "application/octet-stream",
            },
            Config=TransferConfig(
                multipart_threshold=16 * 1024 * 1024,
                multipart_chunksize=16 * 1024 * 1024,
                max_concurrency=4,
            ),
        )
    body = client.get_object(Bucket=bucket, Key=key)["Body"]
    digest = hashlib.sha256()
    size = 0
    try:
        while block := body.read(8 * 1024 * 1024):
            digest.update(block)
            size += len(block)
    finally:
        body.close()
    if digest.hexdigest() != proof["sha256"] or size != proof["bytes"]:
        raise ValueError(f"Readback of {key} does not match the composition")
    result = {
        **proof,
        "s3": {
            "bucket": bucket,
            "key": key,
            "sha256": proof["sha256"],
            "bytes": size,
            "full_readback_verified": True,
        },
    }
    text = json.dumps(result, indent=2) + "\n"
    (root / "result.json").write_text(text)
    client.put_object(
        Bucket=bucket, Key=key + ".json", Body=text.encode(), ContentType="application/json"
    )
    return result


def main(argv: list[str] | None = None) -> None:
    """Compose the request in a scratch folder and publish the verified result."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("request", type=Path, help="cohort request JSON")
    parser.add_argument("--scratch", type=Path, default=Path("/scratch"))
    parser.add_argument("--bucket", default="ihv-cenic")
    args = parser.parse_args(argv)
    request = json.loads(args.request.read_text())
    print(json.dumps({"phase": "cohort_start", "id": request["id"]}), flush=True)
    proof, composed = compose_cohort(request, args.scratch)
    print(
        json.dumps(
            {
                "phase": "cohort_composed",
                "gaussians": proof["gaussians"],
                "sha256": proof["sha256"],
            }
        ),
        flush=True,
    )
    client = build_s3_client(
        S3ClientRuntime(
            endpoint_url=os.environ["S3_ENDPOINT_URL"],
            region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
            connect_timeout=15,
            read_timeout=600,
            max_pool_connections=8,
            addressing_style="path",
        )
    )
    result = publish_cohort(request, proof, composed, client, bucket=args.bucket)
    print("COMPOSITION_RESULT " + json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
