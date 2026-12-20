"""Leave out only a last capture that has its RGB image and no band images."""

from copy import deepcopy
import hashlib
from pathlib import Path

import pytest

from ingestion.odm.survey.area_discovery import discover_survey_area_candidates
from ingestion.odm.survey.source_qualification import qualify_survey_source
from tests.support.survey_area_discovery_support import boundaries, capture
from tests.support.survey_source_support import native_source


def _with_second_capture(bands: tuple[str, ...]):
    """Add exposure 2 with only the named bands, after the complete exposure 1."""
    inventory, rows, mrk = native_source()
    for row in deepcopy(rows[:5]):
        band = row["tags"]["BandName"] or "RGB"
        if band not in bands:
            continue
        row["key"] = row["key"].replace("111751_0001", "111754_0002")
        row["tags"].update(DateTimeOriginal="2026:07:15 11:17:54", CaptureUuid="e" * 32)
        inventory["objects"].append({k: row[k] for k in ["key", "size", "etag"]})
        rows.append(row)
    mrk += mrk.replace(b"1\t321486", b"2\t321489")
    sidecar = next(o for o in inventory["objects"] if o["key"].endswith(".MRK"))
    sidecar.update(size=len(mrk), etag='"' + hashlib.md5(mrk).hexdigest() + '"')
    return inventory, rows, mrk


def test_last_rgb_only_capture_is_named_and_left_out():
    """A flight that stops after the RGB shutter keeps its families and names the RGB image."""
    inventory, rows, mrk = _with_second_capture(("RGB",))
    before = deepcopy((inventory, rows))
    report = qualify_survey_source(inventory, rows, mrk)

    assert report["status"] == "qualified"
    assert [family["exposure_id"] for family in report["families"]] == [1]
    assert len(report["source_objects"]) == 5
    assert report["summary"]["native_headers_checked"] == 6
    assert report["summary"]["rgb_headers"] == 1
    (excluded,) = report["excluded_trailing_rgb_images"]
    assert Path(excluded["key"]).name == "DJI_20260715111754_0002_D.JPG"
    assert excluded["exposure_id"] == 2 and excluded["capture_uuid"] == "e" * 32
    assert excluded["exclusion_reason"] == "rgb_only_last_capture_without_band_images"
    assert report["objects"] == inventory["objects"] and report["rows"] == rows
    assert (inventory, rows) == before


def test_rgb_only_capture_before_the_last_stays_held():
    """Only the last capture may lack its band images."""
    inventory, rows, mrk = _with_second_capture(("RGB", "Green", "Red", "RedEdge", "NIR"))
    first_bands = {row["key"] for row in rows[1:5]}
    inventory["objects"] = [o for o in inventory["objects"] if o["key"] not in first_bands]
    rows = [row for row in rows if row["key"] not in first_bands]
    with pytest.raises(ValueError, match="family counts differ"):
        qualify_survey_source(inventory, rows, mrk)


def test_last_capture_with_some_band_images_stays_held():
    """A last capture with some band images is incomplete, not RGB-only."""
    inventory, rows, mrk = _with_second_capture(("RGB", "Green"))
    with pytest.raises(ValueError):
        qualify_survey_source(inventory, rows, mrk)


@pytest.mark.parametrize("count_matches", [True, False])
def test_family_review_counts_the_excluded_trailing_image(count_matches):
    """Count the five-image families for approval and keep the excluded RGB image named."""
    source = capture(1)
    last = max(family["exposure_id"] for family in source["families"])
    trailing = {
        "key": source["prefix"] + f"DJI_20260715110200_{last + 1:04d}_D.JPG",
        "capture_uuid": "e" * 32,
        "exposure_id": last + 1,
        "header_sha256": "e" * 64,
        "exclusion_reason": "rgb_only_last_capture_without_band_images",
    }
    source["excluded_trailing_rgb_images"] = [trailing]
    source["objects"] = [*source["source_objects"], trailing]
    source["summary"] = {"native_headers_checked": 21 if count_matches else 20}
    before = deepcopy(source)
    result = discover_survey_area_candidates(
        [source], boundaries(), measure=lambda *_: {"ratio": 0.99}
    )

    assert source == before
    if count_matches:
        (candidate,) = result["candidates"]
        assert candidate["header_sources"][source["capture"]] == {
            "native_headers_checked": 20,
            "total_native_headers_checked": 21,
            "excluded_trailing_rgb_images": [trailing],
        }
        assert candidate["source_inputs"][0]["source_native_image_count"] == 20
    else:
        assert result["candidates"] == []
        assert any("header count differs" in hold.get("detail", "") for hold in result["held"])


def _held_checkpoint(tmp_path, **extra):
    """Store a held review of the RGB-only fixture, as a review under older rules left it."""
    import io
    import json

    from ingestion.odm.survey import area_sources

    inventory, rows, mrk = _with_second_capture(("RGB",))
    inventory.update(
        bucket="ihv-cenic",
        inventory_sha256=hashlib.sha256(
            json.dumps(inventory["objects"], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    )
    state = dict(
        status="held",
        reason="Native inventory family counts differ",
        rows=rows,
        inventory_sha256=inventory["inventory_sha256"],
        **extra,
    )
    path = area_sources._checkpoint_path(tmp_path, inventory)
    path.write_text(json.dumps(state))
    calls = []

    class Client:
        """Serve only the MRK body, and record each read."""

        def get_object(self, **kwargs):
            """Return the native MRK object."""
            calls.append(kwargs["Key"])
            sidecar = next(o for o in inventory["objects"] if o["key"] == kwargs["Key"])
            return {
                "Body": io.BytesIO(mrk),
                "ETag": sidecar["etag"],
                "ResponseMetadata": {"HTTPStatusCode": 200},
            }

    return inventory, Client(), calls, path


def test_review_held_under_older_rules_is_checked_once_more(tmp_path):
    """A rule change reaches a held report with complete headers without new header reads."""
    from ingestion.odm.survey.area_sources import advance_survey_source_review

    inventory, client, calls, path = _held_checkpoint(tmp_path)
    report = advance_survey_source_review(client, inventory, tmp_path)

    assert report["status"] == "qualified"
    assert [Path(key).suffix for key in calls] == [".MRK"]
    assert len(report["excluded_trailing_rgb_images"]) == 1
    assert advance_survey_source_review(client, inventory, tmp_path)["status"] == "qualified"
    assert len(calls) == 1


def test_review_held_under_current_rules_stays_held(tmp_path):
    """A held report under the current rules reads nothing and keeps its reason."""
    from ingestion.odm.survey.area_sources import (
        QUALIFICATION_RULES_VERSION,
        advance_survey_source_review,
    )

    inventory, client, calls, path = _held_checkpoint(
        tmp_path, rules_version=QUALIFICATION_RULES_VERSION
    )
    report = advance_survey_source_review(client, inventory, tmp_path)

    assert report["status"] == "held"
    assert report["reason"] == "Native inventory family counts differ"
    assert calls == []
