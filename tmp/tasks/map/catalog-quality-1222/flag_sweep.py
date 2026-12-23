"""Flag sweep results that bend, turn, or hole more than their block usually does.

Usage: python3 flag_sweep.py SWEEP.jsonl MAPS.jsonl OUT.jsonl

For each block with at least 5 counted tiles in at least 4 maps, the typical row RMS is the
median RMS over those maps, and the typical spread is the median absolute offset of the block
mean direction from its median over those maps. A block of one map is bent when its RMS exceeds
twice the typical RMS and the typical RMS plus 1 degree. It is turned when its mean direction
differs from the block median by more than 2.5 times the typical spread and 2.5 degrees. A map
has a hole flag when an enclosed hole exceeds 10 square meters.
"""

import json
import statistics
import sys

MIN_TILES, MIN_MAPS, HOLE_M2 = 5, 4, 10.0


def axial_offset(value: float, center: float) -> float:
    """Return the signed difference of two row directions, folded into -90 to 90 degrees."""
    return (value - center + 90.0) % 180.0 - 90.0


def typical(rows: list[dict]) -> dict:
    """Return the typical RMS, median direction, and spread of each block."""
    per: dict[str, list[dict]] = {}
    for row in rows:
        for block, value in row.get("blocks", {}).items():
            if value["tiles"] >= MIN_TILES:
                per.setdefault(block, []).append(value)
    out = {}
    for block, values in per.items():
        if len(values) < MIN_MAPS:
            continue
        center = statistics.median(v["mean"] for v in values)
        spread = statistics.median(abs(axial_offset(v["mean"], center)) for v in values)
        out[block] = {
            "maps": len(values),
            "rms": statistics.median(v["rms"] for v in values),
            "center": center,
            "spread": spread,
        }
    return out


def flags(row: dict, typ: dict) -> list[dict]:
    """Return the bent, turned, and hole flags of one sweep result."""
    found = []
    for block, value in row.get("blocks", {}).items():
        if value["tiles"] < MIN_TILES or block not in typ:
            continue
        t = typ[block]
        if value["rms"] > max(2 * t["rms"], t["rms"] + 1.0):
            found.append(
                {
                    "kind": "bent",
                    "block": block,
                    "rms": value["rms"],
                    "typical": round(t["rms"], 2),
                    "tiles": value["tiles"],
                }
            )
        offset = axial_offset(value["mean"], t["center"])
        if abs(offset) > max(2.5 * t["spread"], 2.5):
            found.append(
                {
                    "kind": "turned",
                    "block": block,
                    "offset": round(offset, 1),
                    "spread": round(t["spread"], 2),
                    "tiles": value["tiles"],
                }
            )
    if (row.get("largest_hole_m2") or 0) > HOLE_M2:
        found.append(
            {
                "kind": "hole",
                "holes": row["holes"],
                "hole_m2": row["hole_m2"],
                "largest_m2": row["largest_hole_m2"],
            }
        )
    return found


def main() -> None:
    """Write one line per flagged map with its route, date, and flags."""
    rows = [json.loads(line) for line in open(sys.argv[1])]
    maps = {m["id"]: m for m in map(json.loads, open(sys.argv[2]))}
    typ = typical(rows)
    flagged = 0
    with open(sys.argv[3], "w") as out:
        for row in rows:
            found = flags(row, typ)
            if not found:
                continue
            flagged += 1
            m = maps.get(row["id"], {})
            out.write(
                json.dumps(
                    {
                        "id": row["id"],
                        "route": m.get("route"),
                        "datetime": m.get("datetime"),
                        "href": row["href"],
                        "flags": found,
                    }
                )
                + "\n"
            )
    print(f"{flagged} of {len(rows)} maps flagged")


if __name__ == "__main__":
    main()
