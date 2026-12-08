"""Bind extra camera JPEG views to already complete native survey families."""

from copy import deepcopy
import hashlib
from pathlib import Path

import pytest

from ingestion.workflows.survey_source_qualification import qualify_survey_source
from tests.support.survey_source_support import native_source


def source_with_auxiliary_images():
    """Provide two complete captures, each with an additional same-capture MS camera view."""
    inventory, rows, mrk = native_source()
    second = deepcopy(rows)
    for row in second:
        row["key"] = row["key"].replace("111751_0001", "111754_0002")
        row["tags"]["DateTimeOriginal"] = "2026:07:15 11:17:54"
        row["tags"]["CaptureUuid"] = "d" * 32
        inventory["objects"].append({k: row[k] for k in ["key", "size", "etag"]})
    rows.extend(second)
    mrk += mrk.replace(b"1\t321486", b"2\t321489")
    sidecar = next(o for o in inventory["objects"] if o["key"].endswith(".MRK"))
    sidecar.update(size=len(mrk), etag='"' + hashlib.md5(mrk).hexdigest() + '"')
    for number, rgb in [(1, rows[0]), (2, rows[5])]:
        obj = dict(
            key=rgb["key"].replace("_D.JPG", "_F.JPG"),
            size=800,
            etag='"' + str(number) * 32 + '"',
        )
        inventory["objects"].append(obj)
        tags = deepcopy(rgb["tags"])
        tags.update(ImageWidth=2592, ImageHeight=1944, ImageSource="MS_CAMERA")
        rows.append(
            {**obj, "header_bytes": 800, "header_sha256": str(number) * 64, "tags": tags}
        )
    return inventory, rows, mrk


def test_camera_views_preserve_evidence_without_adding_processing_images():
    """Extra same-capture views preserve evidence without adding processing images."""
    inventory, rows, mrk = source_with_auxiliary_images()
    before = deepcopy((inventory, rows))
    report = qualify_survey_source(inventory, rows, mrk)
    assert report["status"] == "qualified"
    assert len(report["families"]) == 2
    assert all(len(f["image_keys"]) == 5 for f in report["families"])
    assert len(report["source_objects"]) == 10
    assert all(not p["key"].endswith("_F.JPG") for p in report["source_objects"])
    assert report["objects"] == inventory["objects"] and report["rows"] == rows
    assert report["summary"]["native_headers_checked"] == 12
    assert [Path(p["key"]).name for p in report["excluded_auxiliary_images"]] == [
        "DJI_20260715111751_0001_F.JPG",
        "DJI_20260715111754_0002_F.JPG",
    ]
    assert all(p["header_sha256"] for p in report["excluded_auxiliary_images"])
    assert (inventory, rows) == before


@pytest.mark.parametrize(
    "change",
    [
        "unknown_kind",
        "wrong_clock",
        "changed_object",
        "orphan_capture",
        "missing_band",
        "wrong_exposure",
        "duplicate_view",
        "nonnadir_view",
        "nonfinite_altitude",
    ],
)
def test_unmatched_or_uncertain_views_and_incomplete_families_stay_held(change):
    """Companion classification cannot hide missing bands or conflicting native evidence."""
    inventory, rows, mrk = source_with_auxiliary_images()
    auxiliary = rows[-1]
    if change == "unknown_kind":
        auxiliary["tags"].pop("ImageSource")
    elif change == "wrong_clock":
        old = auxiliary["key"]
        auxiliary["key"] = old.replace("111754", "111755")
        next(o for o in inventory["objects"] if o["key"] == old)["key"] = auxiliary["key"]
        auxiliary["tags"]["DateTimeOriginal"] = "2026:07:15 11:17:55"
    elif change == "changed_object":
        auxiliary["etag"] = '"' + "f" * 32 + '"'
    elif change == "orphan_capture":
        auxiliary["tags"]["CaptureUuid"] = "e" * 32
    elif change == "missing_band":
        inventory["objects"].pop(1)
        rows.pop(1)
    elif change == "wrong_exposure":
        old = auxiliary["key"]
        auxiliary["key"] = old.replace("_0002_F", "_0009_F")
        next(o for o in inventory["objects"] if o["key"] == old)["key"] = auxiliary["key"]
    elif change == "duplicate_view":
        extra = deepcopy(auxiliary)
        extra["key"] = extra["key"].replace("_F.JPG", "_F_point1.JPG")
        inventory["objects"].append({k: extra[k] for k in ["key", "size", "etag"]})
        rows.append(extra)
    elif change == "nonnadir_view":
        auxiliary["tags"]["GimbalPitchDegree"] = -20
    else:
        auxiliary["tags"]["RelativeAltitude"] = float("nan")
    with pytest.raises(ValueError):
        qualify_survey_source(inventory, rows, mrk)
