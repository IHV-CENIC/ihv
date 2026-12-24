"""Render the home-shot step of a direct-ODM processor and keep its boundary snapshot.

:mod:`ingestion.odm.direct.home_shots` owns the rule and runs inside the ODM container. This
module gives it the polygons of the home blocks and of the mapped area of one approved entry,
and renders two steps of the processor script: a restore before the source checks, and the
exclusion after them.

The polygons come from ``ingestion/config/home_area_boundaries.json``. It holds each boundary
of ``map/frontend/public/boundaries.geojson``, our export of the PostGIS boundaries, that lies
within 30 m of I, H2, or H4. Only such a boundary can hold a capture near home, so a mapped
area far from home needs no polygon. To refresh the snapshot after a new export, run
``python3 -m ingestion.odm.direct.home_shot_step`` and then Prettier on the file.
"""

from __future__ import annotations

import argparse
import json
import shlex
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ingestion.odm.direct import home_shots
from ingestion.spatial.spatial_boundary_labels import (
    canonical_block_id,
    canonical_route_boundary_id,
)
from ingestion.storage.sorted_paths import parse_sorted_set_path

_REPO = Path(__file__).resolve().parents[3]
HOME_AREA_BOUNDARIES = _REPO / "ingestion/config/home_area_boundaries.json"
BOUNDARY_EXPORT = _REPO / "map/frontend/public/boundaries.geojson"


def home_area_boundaries(export: Mapping[str, Any]) -> dict[str, Any]:
    """Select the boundaries of an export that lie within 30 m of a home block.

    Args:
        export: GeoJSON feature collection of typed vineyard blocks and route boundaries.

    Returns:
        The snapshot record, with each selected boundary by name and type.

    Raises:
        ValueError: If the export lacks a home block.
    """

    features = {
        str(feature["properties"]["boundary_name"]): feature for feature in export["features"]
    }
    missing = [name for name in home_shots.HOME_BLOCKS if name not in features]
    if missing:
        raise ValueError(f"The boundary export lacks home blocks: {missing}")
    homes = [features[name]["geometry"]["coordinates"] for name in home_shots.HOME_BLOCKS]
    selected = [
        {
            "boundary_name": name,
            "boundary_type": feature["properties"]["boundary_type"],
            "coordinates": feature["geometry"]["coordinates"],
        }
        for name, feature in sorted(features.items())
        if min(_polygon_distance_m(feature["geometry"]["coordinates"], h) for h in homes)
        <= home_shots.NEAR_HOME_M
    ]
    return {
        "source": "map/frontend/public/boundaries.geojson",
        "selection": "Each boundary within 30 m of block I, H2, or H4",
        "boundaries": selected,
    }


def _polygon_distance_m(a: home_shots.Polygons, b: home_shots.Polygons) -> float:
    """Return the distance between two polygon sets, 0 where they touch or overlap.

    The nearest points of two polygons include a vertex of one of them.
    """

    return min(
        home_shots.distance_m(point[0], point[1], other)
        for first, other in ((a, b), (b, a))
        for polygon in first
        for ring in polygon
        for point in ring
    )


def mapped_area_names(entry: Mapping[str, Any]) -> list[str]:
    """Return the blocks and routes that an approved entry maps, from its sorted prefix.

    A set under ``IHV/SORTED/BLOCKS/P+Q/`` maps P and Q. A set under
    ``IHV/SORTED/UGCS/Big-2+Big-3/`` maps the Big 2 and Big 3 routes. A set outside the
    sorted tree has no known mapped area, so the step leaves out every capture near home.
    """

    prefix = str(entry.get("set_prefix") or "").strip("/")
    if not prefix.startswith("IHV/SORTED/"):
        return []
    parts = parse_sorted_set_path(prefix.removeprefix("IHV/SORTED/"))
    names = [canonical_block_id(name) for name in (parts.block_id or "").split("+") if name]
    names += [
        canonical_route_boundary_id(name)
        for name in (parts.route_boundary_id or "").split("+")
        if name
    ]
    return list(dict.fromkeys(names))


def home_shot_payload(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Return the polygons that the rule needs for one approved entry."""

    record = json.loads(HOME_AREA_BOUNDARIES.read_text(encoding="utf-8"))
    polygons = {
        str(item["boundary_name"]): item["coordinates"] for item in record["boundaries"]
    }
    missing = [name for name in home_shots.HOME_BLOCKS if name not in polygons]
    if missing:
        raise ValueError(f"The home-area boundary snapshot lacks home blocks: {missing}")
    names = mapped_area_names(entry)
    return {
        "home_blocks": {name: polygons[name] for name in home_shots.HOME_BLOCKS},
        "mapped_area": {
            "names": names,
            "polygons": [polygons[name] for name in names if name in polygons],
        },
    }


def restore_script(workdir: str) -> str:
    """Return bash that undoes the step of an earlier attempt on the same workspace.

    The source checks then see the verified ``images.json`` and every source image again.
    """

    images = shlex.quote(f"{workdir}/images")
    held = shlex.quote(f"{workdir}/{home_shots.HELD_DIR}")
    saved = shlex.quote(f"{workdir}/{home_shots.SAVED_CACHE_NAME}")
    cache = shlex.quote(f"{workdir}/images.json")
    return (
        "set -euo pipefail\n"
        f"if [ -f {saved} ]; then\n"
        f"  if [ -d {held} ]; then\n"
        f"    find {held} -maxdepth 1 -type f -exec sh -c '"
        'for source do target="$1/$(basename "$source")"; '
        'if [ "$source" = "$1" ]; then continue; fi; '
        'test ! -e "$target" || exit 1; mv -- "$source" "$target" || exit 1; '
        f"done' sh {images} {{}} +\n"
        f"    rmdir -- {held}\n"
        "  fi\n"
        f"  mv -- {saved} {cache}\n"
        "fi\n"
    )


def exclusion_script(entry: Mapping[str, Any], workdir: str) -> str:
    """Return bash that leaves the home shots of one entry out of its ODM photo list."""

    payload = json.dumps(home_shot_payload(entry), separators=(",", ":"))
    source = Path(home_shots.__file__).read_text(encoding="utf-8")
    return (
        f"python3 - {shlex.quote(workdir)} {shlex.quote(payload)} <<'PY_ODM_HOME_SHOTS'\n"
        + source
        + "PY_ODM_HOME_SHOTS\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Write the home-area boundary snapshot from the tracked boundary export."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, default=BOUNDARY_EXPORT)
    parser.add_argument("--output", type=Path, default=HOME_AREA_BOUNDARIES)
    args = parser.parse_args(argv)
    record = home_area_boundaries(json.loads(args.export.read_text(encoding="utf-8")))
    args.output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    names = ", ".join(item["boundary_name"] for item in record["boundaries"])
    print(f"wrote {len(record['boundaries'])} boundaries to {args.output}: {names}")
    return 0


__all__ = [
    "HOME_AREA_BOUNDARIES",
    "exclusion_script",
    "home_area_boundaries",
    "home_shot_payload",
    "mapped_area_names",
    "restore_script",
]


if __name__ == "__main__":
    raise SystemExit(main())
