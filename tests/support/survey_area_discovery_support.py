"""Provide native captures, Big routes, and reviewed choices for survey discovery tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256


def box(x: float) -> dict:
    """Provide distinct small WGS-84 survey areas."""
    return {
        "type": "Polygon",
        "coordinates": [
            [[x, 38.45], [x + 0.002, 38.45], [x + 0.002, 38.452], [x, 38.452], [x, 38.45]]
        ],
    }


def capture(index: int, areas=(1,), *, day="2026-07-15", status="qualified") -> dict:
    """Provide native families in each declared survey area."""
    name = f"DJI_{day.replace('-', '')}11{index:02}_00{index}"
    prefix = f"IHV_UPLOAD/_unsorted/M3M/{name}/"
    objects, families = [], []
    start = datetime.fromisoformat(day).replace(hour=18, tzinfo=timezone.utc) + timedelta(
        minutes=index
    )
    for area in areas:
        x = -122.91 + 0.01 * area
        for point in [
            (x + 0.0002, 38.4502),
            (x + 0.0018, 38.4502),
            (x + 0.0018, 38.4518),
            (x + 0.0002, 38.4518),
        ]:
            n = len(families) + 1
            uid = sha256(f"{name}:{n}".encode()).hexdigest()[:32]
            keys = []
            for band in ["RGB", "Green", "Red", "RedEdge", "NIR"]:
                key = prefix + f"{n}-{band}"
                keys.append(key)
                objects.append(
                    dict(
                        key=key,
                        source_id=name,
                        size=3,
                        etag='"' + "a" * 32 + '"',
                        band=band,
                        capture_uuid=uid,
                        header_sha256="b" * 64,
                    )
                )
            families.append(
                dict(
                    source_id=name,
                    exposure_id=n,
                    capture_uuid=uid,
                    image_keys=keys,
                    position=point,
                    captured_at=(start + timedelta(seconds=n)).isoformat(),
                )
            )
    return dict(
        capture=name,
        prefix=prefix,
        capture_date=day,
        status=status,
        families=families,
        source_objects=objects,
        objects=objects,
        inventory_sha256=str(index) * 64,
        dataset_id=f"physical-{index}",
        summary={},
        camera_serials=["same-camera"],
    )


def boundaries(routes: tuple[int, ...] = (1, 2)) -> list[dict]:
    """Provide Big routes and their whole physical fields."""
    return [
        dict(
            boundary_id=f"{kind}-{n}",
            boundary_name=f"Big {n}/Still boundary"
            if kind == "ugcs_route_boundary"
            else f"field-{n}",
            boundary_type=kind,
            geometry=box(-122.91 + 0.01 * n),
        )
        for n in routes
        for kind in ["ugcs_route_boundary", "vineyard_block"]
    ]


def measurement(union: float):
    """Separate union truth from individual percentages without replacing native SQL."""

    def measure(footprints, targets):
        """Return a fixed independently supplied area result for this planning test."""
        ratio = union if len(footprints) > 1 else 0.5
        return dict(ratio=ratio, boundary_area_m2=100, covered_area_m2=100 * ratio)

    return measure


def passing_measure(footprints, targets) -> dict:
    """Pass every coverage gate, so only the visit rules decide."""
    return dict(ratio=0.99, boundary_area_m2=100, covered_area_m2=99)


def reviewed_choice(day_sources: list[dict], area: str, use: list[dict]) -> dict:
    """Bind one reviewed source choice to every qualified capture of its day."""
    day = day_sources[0]["capture_date"]
    return {
        (day, area): dict(
            capture_date=day,
            area_name=area,
            sources=[
                dict(prefix=s["prefix"], inventory_sha256=s["inventory_sha256"])
                for s in day_sources
            ],
            use=[s["capture"] for s in use],
        )
    }


__all__ = [
    "boundaries",
    "box",
    "capture",
    "measurement",
    "passing_measure",
    "reviewed_choice",
]
