"""Provide the planner inputs of the survey-area planning and pipeline tests."""

from __future__ import annotations

import hashlib


def planning_inputs(count: int = 2) -> dict:
    """Provide qualified whole families from consecutive physical captures."""
    sources, members, objects, families, quality = [], [], [], [], {}
    for n in range(1, count + 1):
        name = f"DJI_20260925120{n}_00{n}"
        prefix = f"IHV_UPLOAD/_unsorted/M3M/{name}/"
        uid, digest = str(n) * 32, str(n) * 64
        keys = []
        for band, suffix in [
            ("RGB", "D.JPG"),
            ("Green", "MS_G.TIF"),
            ("Red", "MS_R.TIF"),
            ("RedEdge", "MS_RE.TIF"),
            ("NIR", "MS_NIR.TIF"),
        ]:
            key = prefix + f"DJI_20260925120{n}00_0001_{suffix}"
            keys.append(key)
            objects.append(
                dict(
                    source_id=name,
                    key=key,
                    size=3,
                    etag='"' + hashlib.md5(b"abc").hexdigest() + '"',
                    band=band,
                    capture_uuid=uid,
                    header_sha256="a" * 64,
                )
            )
        sources.append(
            dict(
                source=name,
                set_prefix=prefix,
                capture_date="2026-09-25",
                source_manifest_sha256=digest,
                selected_native_images=5,
                source_native_image_count=5,
                dataset_id=f"physical-{n}",
            )
        )
        members.append(
            dict(source_id=name, source_prefix=prefix, source_inventory_sha256=digest)
        )
        families.append(dict(source_id=name, capture_uuid=uid, image_keys=keys))
        quality[name] = dict(
            source_manifest_sha256=digest,
            native_headers_checked=5,
            rgb_headers=1,
            missing_pitch=0,
            incomplete_families=0,
            non_nadir=[],
            models=["M3M"],
            dimensions=[[5280, 3956]],
            all_photo_clocks_match_names=True,
            capture_uuid_present=True,
            capture_uuids_unique=True,
            mrk_registration_samples=1,
            mrk_match_method="capture_id_timestamp",
            mrk_max_delta_m=0.01,
        )
    return dict(
        selection=dict(
            schema_version=1,
            capture_date="2026-09-25",
            area_name="Big 2/Still boundary",
            members=members,
            source_objects=objects,
            families=families,
            family_count=count,
            native_image_count=5 * count,
            spectral_image_count=4 * count,
            route_estimate={"union": {"ratio": 0.97}},
            eligible_block_estimates=[
                dict(boundary_type="vineyard_block", boundary_name="L", union={"ratio": 0.96})
            ],
        ),
        source_inputs=sources,
        header_sources=quality,
        boundary_revision="b" * 64,
        bucket="ihv-cenic",
        approved_by="Joseph Ording",
        header_review_uri="s3://ihv-cenic/reviews/native.json",
    )


__all__ = ["planning_inputs"]
