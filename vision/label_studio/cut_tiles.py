"""Cut S3 frames into overlapping JPEG tiles for Label Studio and instance training.

This stage runs in the Dagster image, which ships ``vision/label_studio/``. It replaces the
pilot Pods that packed ``tiles.py`` into an environment variable. The grid comes from
``vision.label_studio.tiles``: 1,024 px tiles with 256 px overlap by default. A frame entry can
name a region, such as one tile, and the stage then cuts that region into smaller tiles that
keep their frame offsets in their names.

Each tile keeps the JPEG quantization tables and chroma sampling of its frame. The stage never
overwrites an object. It skips a tile key that exists, and it stops before any write when the
manifest exists. The manifest, written last, maps each tile to its frame, offset, and hash. A
dry run writes nothing and prints the manifest, so a new image can be compared with an earlier
manifest.

Usage (S3 credentials and ``S3_ENDPOINT_URL`` come from the environment)::

    python -m vision.label_studio.cut_tiles --frames-file frames.json \\
        --manifest IHV_UPLOAD/_dagster_artifacts/label-studio/tiles/_manifests/<run>.json

``frames.json`` holds a list of frame keys, or objects with ``key`` and ``region``
(``[x, y, width, height]`` in frame pixels).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from botocore.exceptions import ClientError
from PIL import Image, ImageOps, JpegImagePlugin

from vision.label_studio import tiles

DEFAULT_BUCKET = "ihv-cenic"
DEFAULT_SOURCE_PREFIX = "IHV/SORTED/"
# Gateway bucket "tiles" shows this prefix, and the nightly sync copies it for the SAM3 shim.
DEFAULT_DEST_PREFIX = "IHV_UPLOAD/_dagster_artifacts/label-studio/tiles/"
DEFAULT_URI_PREFIX = "s3://tiles/"
MISSING_CODES = frozenset({"404", "NoSuchKey", "NotFound"})

Region = tuple[int, int, int, int]


class ObjectStore(Protocol):
    """The S3 client calls that the stage makes."""

    def head_object(self, *, Bucket: str, Key: str) -> Any:
        """Return the metadata of an object, or raise ``ClientError`` when it is missing."""

    def get_object(self, *, Bucket: str, Key: str) -> Any:
        """Return a response whose ``Body`` reads the object."""

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> Any:
        """Store an object."""


@dataclass(frozen=True)
class FrameSpec:
    """One frame to cut, with an optional region ``(x, y, width, height)`` in frame pixels."""

    key: str
    region: Region | None = None


@dataclass(frozen=True)
class Tile:
    """One encoded tile and its box in frame pixels."""

    name: str
    x: int
    y: int
    width: int
    height: int
    body: bytes


def key_exists(store: ObjectStore, bucket: str, key: str) -> bool:
    """Return whether the object exists.

    Raises:
        ClientError: S3 answered with an error other than a missing key.
    """
    try:
        store.head_object(Bucket=bucket, Key=key)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in MISSING_CODES:
            return False
        raise
    return True


def encode_tiles(
    raw: bytes, stem: str, *, size: int, overlap: int, region: Region | None = None
) -> tuple[int, int, Iterator[Tile]]:
    """Return the frame size and the tiles of the frame or of one region of it.

    The frame is turned upright from its EXIF orientation first, as Label Studio shows it.

    Raises:
        ValueError: The frame is not a JPEG, or the region does not lie inside the frame.
    """
    source = Image.open(io.BytesIO(raw))
    if not isinstance(source, JpegImagePlugin.JpegImageFile):
        raise ValueError(f"{stem} is not a JPEG frame")
    qtables = source.quantization
    sampling = JpegImagePlugin.get_sampling(source)
    frame = ImageOps.exif_transpose(source).convert("RGB")
    width, height = frame.size
    rx, ry, rw, rh = region or (0, 0, width, height)
    if rx < 0 or ry < 0 or rw <= 0 or rh <= 0 or rx + rw > width or ry + rh > height:
        raise ValueError(f"Region {region} of {stem} lies outside the frame {width}x{height}")

    def generate() -> Iterator[Tile]:
        for dx, dy, w, h in tiles.tile_boxes(rw, rh, size, overlap):
            x, y = rx + dx, ry + dy
            buffer = io.BytesIO()
            frame.crop((x, y, x + w, y + h)).save(
                buffer, "JPEG", qtables=qtables, subsampling=sampling
            )
            yield Tile(tiles.tile_name(stem, x, y), x, y, w, h, buffer.getvalue())

    return width, height, generate()


def cut_frames(
    store: ObjectStore,
    frames: Sequence[FrameSpec],
    *,
    bucket: str = DEFAULT_BUCKET,
    source_prefix: str = DEFAULT_SOURCE_PREFIX,
    dest_prefix: str = DEFAULT_DEST_PREFIX,
    uri_prefix: str = DEFAULT_URI_PREFIX,
    size: int = tiles.TILE,
    overlap: int = tiles.OVERLAP,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Cut each frame into tiles under the destination prefix and return the manifest.

    A tile lands at ``dest_prefix`` plus the frame's folder below ``source_prefix``. An
    existing tile key is kept and marked ``existed`` in the manifest.

    Raises:
        ValueError: A frame lies outside the source prefix, is not a JPEG, or its region lies
            outside the frame.
    """
    for spec in frames:
        if not spec.key.startswith(source_prefix):
            raise ValueError(f"{spec.key} lies outside the source prefix {source_prefix}")
    manifest_frames: list[dict[str, Any]] = []
    written = skipped = 0
    for spec in frames:
        folder, _, file_name = spec.key[len(source_prefix) :].rpartition("/")
        relative = f"{folder}/" if folder else ""
        raw = store.get_object(Bucket=bucket, Key=spec.key)["Body"].read()
        width, height, frame_tiles = encode_tiles(
            raw, file_name.rsplit(".", 1)[0], size=size, overlap=overlap, region=spec.region
        )
        entries = []
        for tile in frame_tiles:
            key = f"{dest_prefix}{relative}{tile.name}"
            existed = not dry_run and key_exists(store, bucket, key)
            if existed:
                skipped += 1
            elif not dry_run:
                store.put_object(
                    Bucket=bucket, Key=key, Body=tile.body, ContentType="image/jpeg"
                )
                written += 1
            entries.append(
                {
                    "key": key,
                    "uri": f"{uri_prefix}{relative}{tile.name}",
                    "x": tile.x,
                    "y": tile.y,
                    "width": tile.width,
                    "height": tile.height,
                    "bytes": len(tile.body),
                    "sha256": hashlib.sha256(tile.body).hexdigest(),
                    "existed": existed,
                }
            )
        record: dict[str, Any] = {
            "frame": spec.key,
            "frame_sha256": hashlib.sha256(raw).hexdigest(),
            "width": width,
            "height": height,
            "tiles": entries,
        }
        if spec.region is not None:
            record["region"] = list(spec.region)
        manifest_frames.append(record)
        print(
            "FRAME "
            + json.dumps(
                {
                    "frame": spec.key.rsplit("/", 1)[-1],
                    "tiles": len(entries),
                    "bytes": sum(entry["bytes"] for entry in entries),
                }
            ),
            flush=True,
        )
    return {
        "tile": size,
        "overlap": overlap,
        "source_prefix": source_prefix,
        "dest_prefix": dest_prefix,
        "frames": manifest_frames,
        "written": written,
        "skipped": skipped,
    }


def read_frame_specs(path: Path | None, keys: Sequence[str]) -> list[FrameSpec]:
    """Return the frames of a JSON list file, then the frame keys given on the command line.

    Raises:
        ValueError: A file entry is neither a key nor an object with a key, or its region is
            not four integers.
    """
    specs: list[FrameSpec] = []
    if path is not None:
        for item in json.loads(path.read_text(encoding="utf-8")):
            if isinstance(item, str):
                specs.append(FrameSpec(item))
            elif isinstance(item, dict) and isinstance(item.get("key"), str):
                region = item.get("region")
                if region is None:
                    specs.append(FrameSpec(item["key"]))
                elif (
                    isinstance(region, list)
                    and len(region) == 4
                    and all(isinstance(value, int) for value in region)
                ):
                    x, y, width, height = region
                    specs.append(FrameSpec(item["key"], (x, y, width, height)))
                else:
                    raise ValueError(
                        f"Region {region!r} of {item['key']} is not four integers"
                    )
            else:
                raise ValueError(f"Frame entry {item!r} has no key")
    specs.extend(FrameSpec(key) for key in keys)
    return specs


def _parser() -> argparse.ArgumentParser:
    """Return the command-line parser of the stage."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("frames", nargs="*", help="Frame keys below the source prefix.")
    parser.add_argument("--frames-file", type=Path, help="JSON list of frame keys or objects.")
    parser.add_argument("--manifest", required=True, help="New S3 key of the manifest.")
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--source-prefix", default=DEFAULT_SOURCE_PREFIX)
    parser.add_argument("--dest-prefix", default=DEFAULT_DEST_PREFIX)
    parser.add_argument("--uri-prefix", default=DEFAULT_URI_PREFIX)
    parser.add_argument("--size", type=int, default=tiles.TILE)
    parser.add_argument("--overlap", type=int, default=tiles.OVERLAP)
    parser.add_argument("--dry-run", action="store_true", help="Write nothing.")
    return parser


def main(argv: Sequence[str] | None = None, *, store: ObjectStore | None = None) -> int:
    """Run the stage from the command line and return the exit code.

    Raises:
        SystemExit: No frame was given, or the manifest key already exists.
    """
    args = _parser().parse_args(argv)
    frames = read_frame_specs(args.frames_file, args.frames)
    if not frames:
        raise SystemExit("No frame to cut")
    if store is None:
        import boto3

        store = boto3.client("s3", endpoint_url=os.environ.get("S3_ENDPOINT_URL"))
    if not args.dry_run and key_exists(store, args.bucket, args.manifest):
        raise SystemExit(f"Manifest {args.manifest} already exists")
    manifest = cut_frames(
        store,
        frames,
        bucket=args.bucket,
        source_prefix=args.source_prefix,
        dest_prefix=args.dest_prefix,
        uri_prefix=args.uri_prefix,
        size=args.size,
        overlap=args.overlap,
        dry_run=args.dry_run,
    )
    body = json.dumps(manifest, indent=1)
    if args.dry_run:
        print("MANIFEST " + body, flush=True)
    else:
        if key_exists(store, args.bucket, args.manifest):
            raise SystemExit(f"Manifest {args.manifest} already exists")
        store.put_object(
            Bucket=args.bucket,
            Key=args.manifest,
            Body=body.encode(),
            ContentType="application/json",
        )
    summary = {k: manifest[k] for k in ("written", "skipped")} | {
        "frames": len(manifest["frames"]),
        "manifest": None if args.dry_run else args.manifest,
    }
    print("DONE " + json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
