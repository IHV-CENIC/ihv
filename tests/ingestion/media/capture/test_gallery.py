"""Complete report publication, projection, and inventory reconciliation behavior."""

import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import pytest

from ingestion.media.capture import gallery as capture_gallery
from tests.support.capture_gallery_support import gallery_publisher as gallery_publisher


def _row(path="IHV_UPLOAD/_unsorted/2026-07-08/m3m/scan"):
    """Provide independent valid and absent GPS evidence for one physical capture."""
    return {
        "set_prefix": path,
        "path_metadata": {"source": "m3m"},
        "files": [
            {
                "file_name": "a.jpg",
                "embedded_gps_metadata": {"points": [[-122, 38], [-122.1, 38.1]]},
            },
            {"file_name": "b.jpg", "embedded_gps_metadata": {"points": [[-122.2, 38.2]]}},
            {
                "file_name": "c.jpg",
                "embedded_gps_metadata": {"points": [[0, 0], [float("nan"), 1]]},
            },
        ],
    }


def test_tracks_stay_separate_and_missing_gps_is_explicit(gallery_publisher):
    """Never connect photos or fabricate a route from the report summary."""
    capture_gallery.publish_report_gallery({"sets": [_row()]}, "unsorted")
    record = gallery_publisher.rendered_records[-1]
    assert len(record["tracks"]) == 2
    assert len(record["tracks"][1]["points"]) == 1
    row = _row()
    row["files"] = []
    capture_gallery.publish_report_gallery({"sets": [row]}, "unsorted")
    assert gallery_publisher.rendered_records[-1]["gps_status"] == "not_available_in_reports"


def test_sorted_groups_split_physical_folders_and_exclude_backups(gallery_publisher):
    """Each physical source remains distinct even when one report groups captures."""
    prefixes = [
        "IHV/SORTED/BLOCKS/H4/2026-07-08/m3m/scan-a",
        "IHV/SORTED/BLOCKS/H4/2026-07-08/m3m/scan-b",
        "IHV/SORTED/_correction_backups/BLOCKS/H4/2026-07-08/m3m/scan-c",
    ]
    capture_gallery.publish_report_gallery(
        {"files": [{"key": f"{path}/a.jpg"} for path in prefixes]}, "sorted"
    )
    assert {row["path"] for row in gallery_publisher.rendered_records} == set(prefixes[:2])


def test_inventory_replacement_retains_other_states(gallery_publisher):
    """Full refresh drops moved inputs while partial updates retain companions."""
    old = [
        {"id": name, "state": state, "date": "2026-07-08", "path": name}
        for name, state in [("a", "sorted"), ("b", "unsorted"), ("c", "NO_GPS")]
    ]
    key = "gallery/manifest.json"
    gallery_publisher.objects[key] = json.dumps({"sets": old}).encode()
    capture_gallery.publish_report_gallery({}, "unsorted")
    assert len(json.loads(gallery_publisher.objects[key])["sets"]) == 3
    capture_gallery.publish_report_gallery(
        {"source": {"bucket": "test", "prefix": "IHV_UPLOAD/_unsorted"}},
        "unsorted",
        complete=True,
        observed_at="2026-07-08T00:00:00+00:00",
    )
    # Complete unsorted publication also reconciles the empty current NO_GPS inventory.
    assert {row["id"] for row in json.loads(gallery_publisher.objects[key])["sets"]} == {"a"}
    assert set(json.loads(gallery_publisher.objects[key])["inventory_watermarks"]) == {
        "unsorted",
        "NO_GPS",
    }


def test_parallel_publication_retry_and_failed_upload(gallery_publisher):
    """Concurrent sets survive, retries reuse plots, and upload failure keeps the manifest."""
    gallery_publisher.render_plots = True
    reports = [{"sets": [_row(f"IHV_UPLOAD/_unsorted/2026-07-08/m3m/{n}")]} for n in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(
            pool.map(
                lambda report: capture_gallery.publish_report_gallery(report, "unsorted"),
                reports,
            )
        )
    manifest_key = "gallery/manifest.json"
    assert len(json.loads(gallery_publisher.objects[manifest_key])["sets"]) == 2
    images = {key for key in gallery_publisher.objects if key.endswith(".png")}
    for report in reports:
        capture_gallery.publish_report_gallery(report, "unsorted")
    assert {key for key in gallery_publisher.objects if key.endswith(".png")} == images
    before = gallery_publisher.objects[manifest_key]
    gallery_publisher.fail_images = True
    gallery_publisher.boundary_revision = "two"
    with pytest.raises(RuntimeError, match="Upload failed"):
        capture_gallery.publish_report_gallery(reports[0], "unsorted")
    assert gallery_publisher.objects[manifest_key] == before
    assert all(gallery_publisher.objects[key].startswith(b"\x89PNG") for key in images)


def test_sources_link_and_same_origin_proxy():
    """Expose Sources beside the status and keep the S3 proxy read-only."""
    root = Path(__file__).parents[4] / "map/frontend"
    component = (root / "src/components/ImageryControls.tsx").read_text()
    assert 'className="imagery-status-row"' in component
    assert 'href="/sources/"' in component
    nginx = (root / "nginx.conf").read_text()
    assert "location ^~ /sources/data/" in nginx
    assert "limit_except GET { deny all; }" in nginx
    assert "IHV/PUBLISHED/SOURCES/" in nginx


def test_deferred_inventory_has_no_inferred_track(gallery_publisher):
    """Keep new NO_GPS captures visible and exclude support files."""
    prefix = "IHV_UPLOAD/_unsorted/NO_GPS/2026-07-08/i360/set"
    gallery_publisher.listed_objects = [
        {"Key": f"{prefix}/{name}"} for name in ["a.insv", ".DS_Store", "._a.insv"]
    ]
    capture_gallery.publish_report_gallery(
        {"source": {"bucket": "test", "prefix": "IHV_UPLOAD/_unsorted"}},
        "unsorted",
        complete=True,
        observed_at="2026-07-08T00:00:00+00:00",
    )
    rows = gallery_publisher.rendered_records
    assert len(rows) == 1
    assert rows[0]["files"] == 1
    assert rows[0]["tracks"] == []
    assert rows[0]["gps_status"] == "deferred_no_gps"


@pytest.mark.parametrize(
    "state,prefix",
    [("sorted", "IHV/SORTED/BLOCKS/H4"), ("unsorted", "IHV_UPLOAD/_unsorted/2026-07-08")],
)
def test_scoped_reports_cannot_replace_full_inventory(gallery_publisher, state, prefix):
    """A full scan of one folder cannot prune cards outside that folder."""
    key = "gallery/manifest.json"
    retained = {"id": "outside", "state": state, "date": "2026-07-08", "path": "outside"}
    gallery_publisher.objects[key] = json.dumps({"sets": [retained]}).encode()
    capture_gallery.publish_report_gallery(
        {"source": {"bucket": "test", "prefix": prefix}},
        state,
        complete=True,
        observed_at="2026-07-08T00:00:00+00:00",
    )
    assert json.loads(gallery_publisher.objects[key])["sets"] == [retained]


def test_older_inventory_cannot_erase_newer_or_resurrect_deleted(gallery_publisher):
    """Keep newer results even when an old full render finishes last."""
    old = "2026-07-08T00:00:00+00:00"
    new = "2026-07-09T00:00:00+00:00"
    key = "gallery/manifest.json"
    report = {
        "source": {"bucket": "test", "prefix": "IHV/SORTED"},
        "files": [{"key": "IHV/SORTED/BLOCKS/H4/2026-07-08/m3m/scan/a.jpg"}],
    }
    capture_gallery.publish_report_gallery(report, "sorted", complete=True, observed_at=new)
    newer = json.loads(gallery_publisher.objects[key])["sets"]
    capture_gallery.publish_report_gallery(report, "sorted", complete=True, observed_at=old)
    assert json.loads(gallery_publisher.objects[key])["sets"] == newer
    capture_gallery.publish_report_gallery(
        {"source": report["source"]}, "sorted", complete=True, observed_at=old
    )
    assert json.loads(gallery_publisher.objects[key])["sets"] == newer
    capture_gallery.publish_report_gallery(
        {"source": report["source"]}, "sorted", complete=True, observed_at=new
    )
    capture_gallery.publish_report_gallery(report, "sorted", observed_at=old)
    manifest = json.loads(gallery_publisher.objects[key])
    assert manifest["sets"] == []
    assert manifest["inventory_watermarks"] == {"sorted": new}
