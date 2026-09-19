"""Capture projection and incremental publication behavior."""

from contextlib import contextmanager
import io
import json
from pathlib import Path
from types import SimpleNamespace
import threading
from concurrent.futures import ThreadPoolExecutor

from botocore.exceptions import ClientError
import pytest

from ingestion import capture_gallery
from ingestion.capture_gallery_records import gallery_records, merge_gallery_entries


def _row(path="IHV_UPLOAD/_unsorted/2026-07-08/m3m/scan"):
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


def test_tracks_stay_separate_and_missing_gps_is_explicit():
    """Never connect photos or fabricate a route from the report summary."""
    record = gallery_records({"sets": [_row()]}, "unsorted")[0]
    assert len(record["tracks"]) == 2
    assert len(record["tracks"][1]["points"]) == 1
    row = _row()
    row["files"] = []
    assert (
        gallery_records({"sets": [row]}, "unsorted")[0]["gps_status"]
        == "not_available_in_reports"
    )


def test_sorted_groups_split_physical_folders_and_exclude_backups():
    """Each physical source remains distinct even when one report groups captures."""
    prefixes = [
        "IHV/SORTED/BLOCKS/H4/2026-07-08/m3m/scan-a",
        "IHV/SORTED/BLOCKS/H4/2026-07-08/m3m/scan-b",
        "IHV/SORTED/_correction_backups/BLOCKS/H4/2026-07-08/m3m/scan-c",
    ]
    records = gallery_records(
        {"files": [{"key": f"{path}/a.jpg"} for path in prefixes]}, "sorted"
    )
    assert {row["path"] for row in records} == set(prefixes[:2])


def test_inventory_replacement_retains_other_states():
    """Full refresh drops moved inputs while partial updates retain companions."""
    old = [
        {"id": name, "state": state, "date": "2026-07-08", "path": name}
        for name, state in [("a", "sorted"), ("b", "unsorted"), ("c", "NO_GPS")]
    ]
    assert len(merge_gallery_entries(old, [])) == 3
    assert {r["id"] for r in merge_gallery_entries(old, [], replace_state="unsorted")} == {
        "a",
        "c",
    }


class _S3:
    """Keep public objects in memory, with the transport's missing-object semantics."""

    exceptions = SimpleNamespace(ClientError=ClientError)

    def __init__(self):
        self.objects = {}
        self.fail_images = False

    def head_object(self, *, Bucket, Key):
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {}

    def get_object(self, *, Bucket, Key):
        self.head_object(Bucket=Bucket, Key=Key)
        return {"Body": io.BytesIO(self.objects[Key])}

    def put_object(self, *, Bucket, Key, Body, **kwargs):
        if self.fail_images and Key.endswith(".png"):
            raise RuntimeError("Upload failed")
        self.objects[Key] = Body


@pytest.fixture
def publisher(monkeypatch):
    """Run the public publisher against controlled storage and a shared database lock."""
    client = _S3()
    lock = threading.Lock()

    class Connection:
        def __enter__(self):
            lock.acquire()
            return self

        def __exit__(self, *args):
            lock.release()

        @contextmanager
        def cursor(self):
            yield SimpleNamespace(execute=lambda *args: None)

    store = SimpleNamespace(connection=Connection(), close=lambda: None)
    monkeypatch.setattr(capture_gallery, "review_action_s3_client", lambda _: client)
    monkeypatch.setattr(capture_gallery.LiveCatalogStore, "from_env", lambda: store)
    return client


def test_parallel_publication_retry_and_failed_upload(publisher):
    """Concurrent sets survive, retries reuse plots, and upload failure keeps the manifest."""
    bounds = {"revision": "one", "blocks": [], "routes": []}
    records = [
        gallery_records(
            {"sets": [_row(f"IHV_UPLOAD/_unsorted/2026-07-08/m3m/{n}")]}, "unsorted"
        )[0]
        for n in range(2)
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(
            pool.map(
                lambda row: capture_gallery.publish_gallery_records(
                    [row], bounds, "s3://test/gallery"
                ),
                records,
            )
        )
    manifest_key = "gallery/manifest.json"
    assert len(json.loads(publisher.objects[manifest_key])["sets"]) == 2
    images = {key for key in publisher.objects if key.endswith(".png")}
    capture_gallery.publish_gallery_records(records, bounds, "s3://test/gallery")
    assert {key for key in publisher.objects if key.endswith(".png")} == images
    before = publisher.objects[manifest_key]
    publisher.fail_images = True
    with pytest.raises(RuntimeError, match="Upload failed"):
        capture_gallery.publish_gallery_records(
            records, {**bounds, "revision": "two"}, "s3://test/gallery"
        )
    assert publisher.objects[manifest_key] == before
    assert all(publisher.objects[key].startswith(b"\x89PNG") for key in images)


def test_sources_link_and_same_origin_proxy():
    """Expose Sources beside the status and keep the S3 proxy read-only."""
    root = Path(__file__).parents[1] / "map/frontend"
    component = (root / "src/components/ImageryControls.tsx").read_text()
    assert 'className="imagery-status-row"' in component
    assert 'href="/sources/"' in component
    nginx = (root / "nginx.conf").read_text()
    assert "location ^~ /sources/data/" in nginx
    assert "limit_except GET { deny all; }" in nginx
    assert "IHV/PUBLISHED/SOURCES/" in nginx


def test_deferred_inventory_has_no_inferred_track():
    """Keep new NO_GPS captures visible and exclude support files."""
    from ingestion.capture_gallery_records import deferred_gallery_records

    prefix = "IHV_UPLOAD/_unsorted/NO_GPS/2026-07-08/i360/set"
    rows = deferred_gallery_records(
        [{"Key": f"{prefix}/{name}"} for name in ["a.insv", ".DS_Store", "._a.insv"]]
    )
    assert len(rows) == 1
    assert rows[0]["files"] == 1
    assert rows[0]["tracks"] == []
    assert rows[0]["gps_status"] == "deferred_no_gps"


@pytest.mark.parametrize(
    "state,prefix",
    [("sorted", "IHV/SORTED/BLOCKS/H4"), ("unsorted", "IHV_UPLOAD/_unsorted/2026-07-08")],
)
def test_scoped_reports_cannot_replace_full_inventory(monkeypatch, state, prefix):
    """A full scan of one folder cannot prune cards outside that folder."""
    monkeypatch.setenv("MAP_CAPTURE_GALLERY_URI", "s3://test/gallery")
    snapshot = SimpleNamespace(
        revision="one", polygons=SimpleNamespace(vineyard_blocks={}, ugcs_route_boundaries={})
    )
    monkeypatch.setattr(capture_gallery, "load_spatial_boundary_snapshot", lambda _: snapshot)
    calls = []
    monkeypatch.setattr(
        capture_gallery,
        "publish_gallery_records",
        lambda *args, **kwargs: calls.append(kwargs),
    )
    capture_gallery.publish_report_gallery(
        {"source": {"bucket": "test", "prefix": prefix}},
        state,
        complete=True,
        observed_at="2026-07-08T00:00:00+00:00",
    )
    assert calls[0]["replace_state"] is None


def test_older_inventory_cannot_erase_newer_or_resurrect_deleted():
    """Keep newer results even when an old full render finishes last."""
    old = "2026-07-08T00:00:00+00:00"
    new = "2026-07-09T00:00:00+00:00"
    newer = {
        "id": "new",
        "date": "2026-07-08",
        "path": "new",
        "state": "sorted",
        "observed_at": new,
    }
    stale = {**newer, "observed_at": old}
    assert merge_gallery_entries(
        [newer], [stale], replace_state="sorted", observed_at=old
    ) == [newer]
    assert merge_gallery_entries([newer], [], replace_state="sorted", observed_at=old) == [
        newer
    ]
    assert (
        merge_gallery_entries([], [stale], observed_at=old, watermarks={"sorted": new}) == []
    )
