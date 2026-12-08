"""Check native source bytes, capture identity and processor guards."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess

import pytest

from ingestion.odm.direct_odm_source_selection import (
    selected_source_inventory,
    selection_preflight_script,
)
from ingestion.odm import direct_odm_batch_process_scripts
from ingestion.odm.direct_odm_batch_profiles import direct_odm_resource_profile

from tests.support.direct_odm_selection_test_support import selected_entry


@pytest.mark.parametrize("change", [None, "bytes", "uuid", "extra"])
def test_native_preflight_checks_selected_bytes_and_capture_identity(
    tmp_path: Path, change: str | None
) -> None:
    """A generated script logs progress and rejects changed bytes, UUIDs and extra images."""
    entry = selected_entry()
    selection = selected_source_inventory(entry)
    assert selection is not None
    images = tmp_path / "images"
    images.mkdir()
    photos = []
    for obj in selection.images:
        name = Path(obj["key"]).name
        (images / name).write_bytes(b"abc")
        photos.append(
            {"filename": name, "capture_uuid": obj["capture_uuid"], "band_name": obj["band"]}
        )
    if change == "bytes":
        next(images.iterdir()).write_bytes(b"def")
    elif change == "uuid":
        photos[0]["capture_uuid"] = "c" * 32
    elif change == "extra":
        (images / "unselected.TIF").write_bytes(b"abc")
    (tmp_path / "images.json").write_text(json.dumps(photos))
    result = subprocess.run(
        ["bash", "-c", selection_preflight_script(entry, str(tmp_path))],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (result.returncode == 0) == (change is None), result.stderr
    if change is None:
        report = json.loads((tmp_path / "odm-selected-source-review.json").read_text())
        assert report["selection_sha256"] == selection.digest
        assert report["images_verified"] == 8
        label = "Selected source files checked against their ETags"
        assert f"{label}: 0 of 8" in result.stderr
        assert f"{label}: 8 of 8 after" in result.stderr


@pytest.mark.parametrize("failure", ["report", "bytes"])
def test_shared_processor_stops_before_odm_when_selection_guard_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """The ordinary bash caller must stop on either selection guard failure."""
    entry = selected_entry()
    destination = tmp_path / "processor-ran"
    if failure == "bytes":
        selection = selected_source_inventory(entry)
        assert selection is not None
        (tmp_path / "odm-selected-source-review.json").write_text(
            json.dumps(
                {
                    "selection_sha256": selection.digest,
                    "images_verified": 8,
                }
            )
        )
        (tmp_path / "images.json").write_text("[]")
    monkeypatch.setattr(
        direct_odm_batch_process_scripts,
        "_standard_process_script",
        lambda *args, **kwargs: "set -euo pipefail\nprintf ran > " + str(destination),
    )
    script = direct_odm_batch_process_scripts.build_process_script(
        entry,
        job_id="selection-guard",
        workdir=str(tmp_path),
        odm_options="",
        profile=direct_odm_resource_profile(entry),
        require_metadata=True,
    )
    result = subprocess.run(["bash", "-c", script], capture_output=True, timeout=10)
    assert result.returncode != 0
    assert not destination.exists()


@pytest.mark.parametrize("change", [None, "bytes", "part_size", "missing_size"])
def test_native_preflight_verifies_complete_multipart_etags(tmp_path, change):
    """Multipart uploads require the reviewed part layout and a complete content match."""
    entry = selected_entry()
    raw = b"a" * (8 * 1024**2) + b"tail"
    parts = [
        hashlib.md5(raw[: 8 * 1024**2]).digest(),
        hashlib.md5(raw[8 * 1024**2 :]).digest(),
    ]
    etag = '"' + hashlib.md5(b"".join(parts)).hexdigest() + '-2"'
    target = entry["source_family_selection"]["source_objects"][1]
    target.update(size=len(raw), etag=etag, etag_part_size=8 * 1024**2)
    if change == "missing_size":
        target.pop("etag_part_size")
        with pytest.raises(ValueError):
            selected_source_inventory(entry)
        return
    if change == "part_size":
        target["etag_part_size"] = 5 * 1024**2
    inventory = selected_source_inventory(entry)
    images = tmp_path / "images"
    images.mkdir()
    photos = []
    for obj in inventory.images:
        name = Path(obj["key"]).name
        data = raw if obj["key"] == target["key"] else b"abc"
        if change == "bytes" and obj["key"] == target["key"]:
            data = b"b" + data[1:]
        (images / name).write_bytes(data)
        photos.append(
            dict(filename=name, capture_uuid=obj["capture_uuid"], band_name=obj["band"])
        )
    (tmp_path / "images.json").write_text(json.dumps(photos))
    result = subprocess.run(
        ["bash", "-c", selection_preflight_script(entry, str(tmp_path))],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (result.returncode == 0) == (change is None), result.stderr
