"""Provide a complete native survey source for the source qualification tests."""

from __future__ import annotations

import hashlib


def native_source() -> tuple[dict, list[dict], bytes]:
    """Provide a complete native family at one independently known GPS exposure."""
    name = "DJI_202607151110_001"
    prefix = f"IHV_UPLOAD/_unsorted/M3M/{name}/"
    mrk = b"1\t321486.079603\t[2427]\t38.46169437,Lat\t-122.89776342,Lon\n"
    objects, rows = [], []
    for band, suffix in [
        ("RGB", "D.JPG"),
        ("Green", "MS_G.TIF"),
        ("Red", "MS_R.TIF"),
        ("RedEdge", "MS_RE.TIF"),
        ("NIR", "MS_NIR.TIF"),
    ]:
        key = prefix + "DJI_20260715111751_0001_" + suffix
        obj = dict(key=key, size=1000, etag='"' + "a" * 32 + '"')
        objects.append(obj)
        rows.append(
            {
                **obj,
                "header_sha256": "b" * 64,
                "header_bytes": 1000,
                "tags": {
                    "Model": "M3M",
                    "ImageWidth": 5280 if band == "RGB" else 2592,
                    "ImageHeight": 3956 if band == "RGB" else 1944,
                    "GimbalPitchDegree": -90,
                    "CaptureUuid": "c" * 32,
                    "BandName": None if band == "RGB" else band,
                    "DateTimeOriginal": "2026:07:15 11:17:51",
                    "GPSLatitude": 38.46169437,
                    "GPSLongitude": -122.89776342,
                    "GPSLatitudeRef": "N",
                    "GPSLongitudeRef": "W",
                    "RelativeAltitude": 80,
                },
            }
        )
    objects.append(
        dict(
            key=prefix + name + "_Timestamp.MRK",
            size=len(mrk),
            etag='"' + hashlib.md5(mrk).hexdigest() + '"',
        )
    )
    return dict(capture=name, prefix=prefix, objects=objects), rows, mrk


__all__ = ["native_source"]
