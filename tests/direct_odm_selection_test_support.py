"""Provide fresh reviewed family selections for direct ODM tests."""

import hashlib


def selected_entry() -> dict:
    """Provide two reviewed captures with one complete family from each."""
    members, objects, families = [], [], []
    for index in (1, 2):
        source = f"DJI_20260925120{index}_00{index}"
        prefix = f"IHV_UPLOAD/_unsorted/M3M/{source}/"
        uid = str(index) * 32
        images = []
        for band, suffix in [
            ("RGB", "D.JPG"),
            ("Green", "MS_G.TIF"),
            ("Red", "MS_R.TIF"),
            ("RedEdge", "MS_RE.TIF"),
            ("NIR", "MS_NIR.TIF"),
        ]:
            key = prefix + f"DJI_20260925120{index}00_0001_{suffix}"
            images.append(key)
            objects.append(
                {
                    "source_id": source,
                    "key": key,
                    "size": 3,
                    "etag": '"' + hashlib.md5(b"abc").hexdigest() + '"',
                    "band": band,
                    "capture_uuid": uid,
                    "header_sha256": "a" * 64,
                }
            )
        families.append({"source_id": source, "capture_uuid": uid, "image_keys": images})
        members.append(
            {
                "source_id": source,
                "source_prefix": prefix,
                "source_inventory_sha256": str(index) * 64,
            }
        )
    return {
        "asset_class": "drone_multispectral",
        "source_image_scope": "root_native_only",
        "source_image_selection": "m3m_four_band",
        "file_count": 10,
        "processing_file_count": 8,
        "path_metadata": {"capture_date": "2026-09-25"},
        "source_inputs": [
            {
                "source": m["source_id"],
                "set_prefix": m["source_prefix"],
                "capture_date": "2026-09-25",
                "source_manifest_sha256": m["source_inventory_sha256"],
                "selected_native_images": 5,
                "source_native_image_count": 5,
            }
            for m in members
        ],
        "source_family_selection": {
            "schema_version": 1,
            "capture_date": "2026-09-25",
            "members": members,
            "source_objects": objects,
            "families": families,
            "family_count": 2,
            "native_image_count": 10,
            "spectral_image_count": 8,
        },
    }
