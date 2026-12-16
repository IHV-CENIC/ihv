"""Compose a declared cohort of trained Splat tiles on CPU and publish the verified result.

The request is a parameter file. It names each tile's trained work folder, its half-open XY
core, the coverage holds, the output domain, the source-to-world similarity, the claim folder,
and the S3 prefix. An optional `spz_version` adds an SPZ copy that a browser loads quickly. An
optional `maximum_standard_deviation` drops Gaussians wider than that many metres. The
compositor image runs `python -m` on this module.
"""

from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import time
from typing import Any

import numpy as np

from common.io.file_hashes import sha256_file
from common.s3.client import S3ClientRuntime, build_s3_client, is_missing_object_error
from ingestion.workflows.splat_composition import canonical_similarity, compose_gaussian_tiles
from ingestion.workflows.splat_execution_budget import StageMeter

SPZ_MAGIC = 0x5053474E
# The viewer reads version 3, and only version 3 wraps the whole file in gzip.
SPZ_VERSIONS = (3,)
SPZ_COPY = Path(__file__).resolve().parents[2] / "splat/tools/spz_copy.mjs"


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
    meter = StageMeter()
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
                "maximum_standard_deviation": request.get("maximum_standard_deviation"),
            }
        )
    )
    composed = scratch / "composed.ply"
    proof = compose_gaussian_tiles(manifest, composed, timeout=2400)
    proof.update(
        request_id=request["id"],
        source_artifacts=artifacts,
        bounds=request["bounds"],
        steps_per_tile=steps,
        gpu_requested=0,
        source_to_world=world.tolist(),
        composition_seconds=time.monotonic() - start,
        resources=meter.receipt(),
    )
    return proof, composed


def read_spz_header(path: Path) -> dict[str, int]:
    """Return the version, Gaussian count, and spherical harmonics degree of an SPZ file."""
    with gzip.open(path, "rb") as stream:
        header = stream.read(16)
    if len(header) < 16 or struct.unpack_from("<I", header)[0] != SPZ_MAGIC:
        raise ValueError(f"{path} is not an SPZ file")
    version, gaussians, sh_degree = struct.unpack_from("<IIB", header, 4)
    return {"version": version, "gaussians": gaussians, "sh_degree": sh_degree}


def write_spz_copy(composed: Path, output: Path, *, version: int, gaussians: int) -> None:
    """Write an SPZ copy of the composition and check its header against the PLY."""
    subprocess.run(
        ["node", str(SPZ_COPY), str(composed), str(output), str(version)],
        capture_output=True,
        text=True,
        check=True,
        timeout=2400,
    )
    expected = {"version": version, "gaussians": gaussians, "sh_degree": 3}
    if read_spz_header(output) != expected:
        raise ValueError(f"SPZ copy {output} does not hold {expected}")


def _claim_copy(path: Path, stitched: Path, sha256: str) -> None:
    """Copy one output to the claim, or check the copy that a run before us left there."""
    if stitched.exists():
        if sha256_file(stitched) != sha256:
            raise ValueError(f"Claim copy {stitched} differs from the composition")
    else:
        _copy_verified(path, stitched, sha256)


def _upload_verified(
    path: Path, client: Any, *, bucket: str, key: str, sha256: str, metadata: dict[str, str]
) -> dict[str, Any]:
    """Upload one output under its hash unless the same object exists, and read it back."""
    size = path.stat().st_size
    try:
        head = client.head_object(Bucket=bucket, Key=key)
    except Exception as error:
        if not is_missing_object_error(error):
            raise
        head = None
    if head is not None and (
        head["ContentLength"] != size or head["Metadata"].get("sha256") != sha256
    ):
        raise ValueError(f"Existing object {key} differs from the composition")
    if head is None:
        from boto3.s3.transfer import TransferConfig

        client.upload_file(
            str(path),
            bucket,
            key,
            ExtraArgs={"Metadata": metadata, "ContentType": "application/octet-stream"},
            Config=TransferConfig(
                multipart_threshold=16 * 1024 * 1024,
                multipart_chunksize=16 * 1024 * 1024,
                max_concurrency=4,
            ),
        )
    body = client.get_object(Bucket=bucket, Key=key)["Body"]
    digest = hashlib.sha256()
    read = 0
    try:
        while block := body.read(8 * 1024 * 1024):
            digest.update(block)
            read += len(block)
    finally:
        body.close()
    if digest.hexdigest() != sha256 or read != size:
        raise ValueError(f"Readback of {key} does not match the composition")
    return {
        "bucket": bucket,
        "key": key,
        "sha256": sha256,
        "bytes": read,
        "full_readback_verified": True,
    }


def publish_cohort(
    request: dict[str, Any], proof: dict[str, Any], composed: Path, client: Any, *, bucket: str
) -> dict[str, Any]:
    """Copy the composition to the claim and S3 under its hash, and read the object back.

    With ``spz_version`` in the request, an SPZ copy of that version goes beside the PLY,
    under its own hash, with the PLY hash as ``source-sha256`` metadata.
    """
    version = request.get("spz_version")
    if version is not None and (type(version) is not int or version not in SPZ_VERSIONS):
        raise ValueError(f"Unknown SPZ version {version!r}, use one of {SPZ_VERSIONS}")
    root = Path(request["output_root"])
    prefix = f"{request['s3_prefix'].rstrip('/')}/{request['id']}"
    stitched = root / ("stitched-" + proof["sha256"][:16] + ".ply")
    _claim_copy(composed, stitched, proof["sha256"])
    proof = {**proof, "cloud_output": str(stitched)}
    (root / "composition-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    s3 = _upload_verified(
        composed,
        client,
        bucket=bucket,
        key=f"{prefix}/{stitched.name}",
        sha256=proof["sha256"],
        metadata={"sha256": proof["sha256"]},
    )
    result = {**proof, "s3": s3}
    if version is not None:
        spz = composed.with_suffix(".spz")
        write_spz_copy(composed, spz, version=version, gaussians=proof["gaussians"])
        spz_sha256 = sha256_file(spz)
        copy_path = root / ("stitched-" + spz_sha256[:16] + ".spz")
        _claim_copy(spz, copy_path, spz_sha256)
        result["spz"] = {
            "version": version,
            "path": str(copy_path),
            "sha256": spz_sha256,
            "bytes": spz.stat().st_size,
            "source_sha256": proof["sha256"],
            "s3": _upload_verified(
                spz,
                client,
                bucket=bucket,
                key=f"{prefix}/{copy_path.name}",
                sha256=spz_sha256,
                metadata={"sha256": spz_sha256, "source-sha256": proof["sha256"]},
            ),
        }
    text = json.dumps(result, indent=2) + "\n"
    (root / "result.json").write_text(text)
    client.put_object(
        Bucket=bucket,
        Key=f"{prefix}/{stitched.name}.json",
        Body=text.encode(),
        ContentType="application/json",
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
