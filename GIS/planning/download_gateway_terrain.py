"""Download a projected terrain raster for a supplied block GeoJSON extent."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import urllib.parse
import urllib.request


def flatten(x):
    """Yield coordinate positions from nested GeoJSON coordinate arrays."""
    if len(x) >= 2 and isinstance(x[0], (int, float)):
        yield x
    else:
        for y in x:
            yield from flatten(y)


def main() -> int:
    """Validate raster options before requesting elevation data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blocks", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--crs", type=int, default=32610)
    parser.add_argument("--padding", type=float, default=150)
    parser.add_argument("--resolution", type=float, default=3)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument(
        "--url",
        default=(
            "https://elevation.nationalmap.gov/arcgis/rest/services/"
            "3DEPElevation/ImageServer/exportImage"
        ),
    )
    args = parser.parse_args()
    if args.resolution <= 0 or args.padding < 0 or args.timeout <= 0:
        parser.error("Resolution and timeout must be positive; padding must be nonnegative")
    r = args.output_dir
    r.mkdir(parents=True, exist_ok=True)
    b = json.loads(args.blocks.read_text())

    p = list(flatten([x["geometry"]["coordinates"] for x in b["features"] if x["geometry"]]))
    bbox = [
        min(v[0] for v in p) - args.padding,
        min(v[1] for v in p) - args.padding,
        max(v[0] for v in p) + args.padding,
        max(v[1] for v in p) + args.padding,
    ]
    size = [
        round((bbox[2] - bbox[0]) / args.resolution),
        round((bbox[3] - bbox[1]) / args.resolution),
    ]
    params = {
        "f": "json",
        "bbox": ",".join(map(str, bbox)),
        "bboxSR": args.crs,
        "imageSR": args.crs,
        "size": ",".join(map(str, size)),
        "format": "tiff",
        "pixelType": "F32",
        "interpolation": "RSP_BilinearInterpolation",
        "renderingRule": json.dumps({"rasterFunction": "None"}),
    }
    url = args.url + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=args.timeout) as f:
        meta = json.load(f)
    (r / "dem-source.json").write_text(
        json.dumps({"request": params, "response": meta}, indent=2) + "\n"
    )
    if "href" not in meta:
        raise ValueError("Elevation service did not return an image URL")
    with urllib.request.urlopen(meta["href"], timeout=args.timeout) as response:
        (r / "terrain.tif").write_bytes(response.read())
    print("DEM", size, meta["extent"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
