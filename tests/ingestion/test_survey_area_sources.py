"""Check native survey qualification against complete source identities and MRK time."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import subprocess

import pytest

from ingestion.workflows.survey_area_sources import advance_survey_source_review
from ingestion.workflows.survey_source_qualification import qualify_survey_source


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


def test_complete_source_retains_families_native_coordinates_and_clock() -> None:
    """A qualified report binds all five images to the actual MRK exposure."""
    inv, rows, mrk = native_source()
    result = qualify_survey_source(inv, rows, mrk)
    assert result["status"] == "qualified"
    assert result["capture_date"] == "2026-07-15"
    assert result["families"][0]["position"] == [-122.89776342, 38.46169437]
    assert result["families"][0]["captured_at"] == "2026-07-15T17:17:48.079603+00:00"
    assert len(result["families"][0]["image_keys"]) == 5
    assert result["summary"]["mrk_max_delta_m"] < 0.01
    assert result["summary"]["native_headers_checked"] == 5


@pytest.mark.parametrize(
    "change", ["band", "uuid", "pitch", "gps", "clock", "date", "object", "mrk", "height"]
)
def test_uncertain_native_capture_stays_held(change: str) -> None:
    """Incomplete, changed or incompatible native evidence never becomes a Big source."""
    inv, rows, mrk = native_source()
    if change == "band":
        rows[1]["tags"]["BandName"] = "Red"
    elif change == "uuid":
        rows[1]["tags"]["CaptureUuid"] = "d" * 32
    elif change == "pitch":
        rows[1]["tags"]["GimbalPitchDegree"] = -20
    elif change == "gps":
        rows[0]["tags"]["GPSLongitude"] = -122.8
    elif change == "clock":
        rows[0]["key"] = rows[0]["key"].replace("111751", "112051")
    elif change == "date":
        inv["capture"] = "DJI_202607161110_001"
    elif change == "object":
        rows[0]["etag"] = '"' + "d" * 32 + '"'
    elif change == "mrk":
        mrk += mrk
    else:
        rows[0]["tags"]["RelativeAltitude"] = 30
    with pytest.raises(ValueError):
        qualify_survey_source(inv, rows, mrk)


def test_source_reports_do_not_mutate_input_inventory_or_headers() -> None:
    """Qualification leaves original physical-source evidence intact."""
    inv, rows, mrk = native_source()
    before = deepcopy((inv, rows))
    qualify_survey_source(inv, rows, mrk)
    assert (inv, rows) == before


def test_native_collection_resumes_only_unfinished_headers(
    tmp_path: Path, monkeypatch
) -> None:
    """A bounded tick resumes actual source reads and retains completed work."""
    inv, rows, mrk = native_source()
    inv.update(
        bucket="ihv-cenic",
        inventory_sha256=hashlib.sha256(
            json.dumps(inv["objects"], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    )
    calls = []

    class Client:
        """Serve pinned source bytes and retain all conditional requests."""

        def get_object(self, **kwargs):
            """Return one exact source range or the native MRK body."""
            calls.append(kwargs)
            obj = next(o for o in inv["objects"] if o["key"] == kwargs["Key"])
            header = "Range" in kwargs
            return {
                "Body": io.BytesIO(b"x" * obj["size"] if header else mrk),
                "ETag": obj["etag"],
                "ContentRange": f"bytes 0-{obj['size'] - 1}/{obj['size']}",
                "ResponseMetadata": {"HTTPStatusCode": 206 if header else 200},
            }

    def parse(command, **kwargs):
        """Supply camera tags while the real reader owns staging and pin checks."""
        files = [Path(p) for p in command if Path(p).is_file()]
        tags = [
            {
                "SourceFile": str(p),
                **next(r["tags"] for r in rows if Path(r["key"]).name == p.name),
            }
            for p in files
        ]
        return subprocess.CompletedProcess(command, 0, json.dumps(tags), "")

    monkeypatch.setattr("ingestion.workflows.survey_area_sources.subprocess.run", parse)
    first = advance_survey_source_review(Client(), inv, tmp_path, max_headers=2)
    assert first["status"] == "pending" and len(calls) == 2
    second = advance_survey_source_review(Client(), inv, tmp_path, max_headers=3)
    assert second["status"] == "qualified" and len(calls) == 6
    assert len({c["Key"] for c in calls}) == 6
    assert all(
        c["IfMatch"] == next(o["etag"] for o in inv["objects"] if o["key"] == c["Key"])
        for c in calls
    )
    advance_survey_source_review(Client(), inv, tmp_path)
    assert len(calls) == 6
    other = {**inv, "bucket": "second-approved-bucket"}
    assert (
        advance_survey_source_review(Client(), other, tmp_path, max_headers=2)["status"]
        == "pending"
    )
    assert len(calls) == 8


@pytest.mark.parametrize("tag", ["GimbalPitchDegree", "GPSLatitude", "GPSLongitude"])
def test_nonfinite_native_geometry_is_rejected(tag: str) -> None:
    """NaN metadata cannot satisfy pose or position checks."""
    inv, rows, mrk = native_source()
    rows[0]["tags"][tag] = float("nan")
    with pytest.raises(ValueError):
        qualify_survey_source(inv, rows, mrk)


@pytest.mark.parametrize("bad_metadata", [False, True])
def test_cached_native_source_binds_conditional_multipart_layout(tmp_path, bad_metadata):
    """Historical multipart files retain a pinned layout for strict full-byte preflight."""
    from types import SimpleNamespace
    from ingestion.workflows.survey_area_sources import persist_qualified_survey_source

    inv, rows, mrk = native_source()
    inv["bucket"] = "ihv-cenic"
    for obj, row in zip(inv["objects"][:5], rows):
        if row["tags"]["BandName"]:
            obj.update(size=8 * 1024**2 + 3, etag='"' + "d" * 32 + '-2"')
            row.update(obj)
    inv["inventory_sha256"] = hashlib.sha256(
        json.dumps(inv["objects"], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    persist_qualified_survey_source(inv, rows, mrk, tmp_path)
    calls = []

    def head(**kw):
        calls.append(kw)
        assert kw["IfMatch"] == '"' + "d" * 32 + '-2"' and kw["PartNumber"] == 1
        return dict(
            ContentLength=8 * 1024**2,
            PartsCount=3 if bad_metadata else 2,
            ETag='"' + "e" * 32 + '"',
            ResponseMetadata={"HTTPStatusCode": 200},
        )

    client = SimpleNamespace(head_object=head)
    if bad_metadata:
        with pytest.raises(ValueError, match="multipart layout"):
            advance_survey_source_review(client, inv, tmp_path)
    else:
        report = advance_survey_source_review(client, inv, tmp_path)
        assert len(calls) == 4
        assert [
            o["etag_part_size"] for o in report["source_objects"] if o["band"] != "RGB"
        ] == [8 * 1024**2] * 4
        advance_survey_source_review(client, inv, tmp_path)
        assert len(calls) == 4


def test_multipart_metadata_budget_resumes_only_unfinished_layouts(tmp_path):
    """A bounded tick checkpoints part metadata rather than repeating completed requests."""
    from types import SimpleNamespace
    from ingestion.workflows.survey_area_sources import persist_qualified_survey_source

    inv, rows, mrk = native_source()
    inv["bucket"] = "ihv-cenic"
    for number, (obj, row) in enumerate(zip(inv["objects"][:5], rows)):
        obj.update(size=8 * 1024**2 + number + 10, etag='"' + "d" * 32 + '-2"')
        row.update(obj)
    inv["inventory_sha256"] = hashlib.sha256(
        json.dumps(inv["objects"], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    persist_qualified_survey_source(inv, rows, mrk, tmp_path)
    seen = []

    def head(**kw):
        seen.append(kw["Key"])
        return dict(
            ContentLength=8 * 1024**2,
            PartsCount=2,
            ETag='"' + "e" * 32 + '"',
            ResponseMetadata={"HTTPStatusCode": 200},
        )

    client = SimpleNamespace(head_object=head)
    assert (
        advance_survey_source_review(client, inv, tmp_path, max_headers=2)["status"]
        == "pending_layout"
    )
    assert len(seen) == 2
    assert (
        advance_survey_source_review(client, inv, tmp_path, max_headers=2)["status"]
        == "pending_layout"
    )
    assert len(seen) == 4
    assert (
        advance_survey_source_review(client, inv, tmp_path, max_headers=2)["status"]
        == "qualified"
    )
    assert len(seen) == len(set(seen)) == 5


def test_equal_size_objects_keep_their_individual_upload_layouts(tmp_path):
    """Equal byte counts and part counts cannot replace each object's part metadata."""
    from types import SimpleNamespace
    from ingestion.workflows.survey_area_sources import persist_qualified_survey_source

    inv, rows, mrk = native_source()
    inv["bucket"] = "ihv-cenic"
    for obj, row in zip(inv["objects"][:5], rows):
        if row["tags"]["BandName"]:
            obj.update(size=10_087_424, etag='"' + "d" * 32 + '-2"')
            row.update(obj)
    inv["inventory_sha256"] = hashlib.sha256(
        json.dumps(inv["objects"], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    persist_qualified_survey_source(inv, rows, mrk, tmp_path)

    def head(**kw):
        size = 5 * 1024**2 if kw["Key"].endswith("MS_G.TIF") else 8 * 1024**2
        return dict(
            ContentLength=size,
            PartsCount=2,
            ETag='"' + "e" * 32 + '"',
            ResponseMetadata={"HTTPStatusCode": 200},
        )

    result = advance_survey_source_review(SimpleNamespace(head_object=head), inv, tmp_path)
    sizes = {o["band"]: o.get("etag_part_size") for o in result["source_objects"]}
    assert sizes["Green"] == 5 * 1024**2
    assert sizes["Red"] == 8 * 1024**2
    assert len(result["multipart_layout_evidence"]) == 4


def test_larger_multipart_layout_stays_for_review_before_submission(tmp_path):
    """Unsupported multi-boundary layouts cannot enter processing with guessed part sizes."""
    from types import SimpleNamespace
    from ingestion.workflows.survey_area_sources import persist_qualified_survey_source

    inv, rows, mrk = native_source()
    inv["bucket"] = "ihv-cenic"
    inv["objects"][1].update(size=11 * 1024**2, etag='"' + "d" * 32 + '-3"')
    rows[1].update(inv["objects"][1])
    inv["inventory_sha256"] = hashlib.sha256(
        json.dumps(inv["objects"], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    persist_qualified_survey_source(inv, rows, mrk, tmp_path)
    client = SimpleNamespace(head_object=lambda **_: pytest.fail("unsupported metadata read"))
    with pytest.raises(ValueError, match="above two parts require review"):
        advance_survey_source_review(client, inv, tmp_path)
