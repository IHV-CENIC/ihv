"""Check exact family downloads and retained cache retry evidence."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess

import pytest

from ingestion.odm.direct.source_selection import (
    selected_source_inventory,
)
from ingestion.odm.direct.batch_transfer_jobs import _group_download_script

from tests.support.direct_odm_selection_test_support import selected_entry
from tests.support.k8s_manifest_support import pod_spec_of


def test_real_download_stages_only_selected_native_families(tmp_path: Path) -> None:
    """Real rclone preserves raw folders while staging only exact spectral names."""
    import shutil

    if shutil.which("rclone") is None:
        pytest.skip("rclone is required to qualify exact source staging")
    entry = selected_entry()
    workdir = tmp_path / "work"
    script = _group_download_script(entry, str(workdir), max_depth=1).replace(
        "/config/rclone", str(tmp_path / "config")
    )
    original_keys = []
    for source in entry["source_inputs"]:
        root = tmp_path / source["source"]
        root.mkdir()
        for row in entry["source_family_selection"]["source_objects"]:
            if row["source_id"] == source["source"]:
                file = root / Path(row["key"]).name
                file.write_bytes(b"abc")
                original_keys.append(file)
        (root / "unselected.TIF").write_bytes(b"other")
        (root / "nested").mkdir()
        (root / "nested/foreign.TIF").write_bytes(b"foreign")
        script = script.replace("s3:ihv-cenic/" + source["set_prefix"], str(root) + "/")
    result = subprocess.run(
        ["sh", "-c", script],
        env={**os.environ, "AWS_S3_ENDPOINT": "https://example.invalid"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    selection = selected_source_inventory(entry)
    assert selection is not None
    assert {p.name for p in (workdir / "images").iterdir()} == {
        Path(r["key"]).name for r in selection.images
    }
    assert all(p.read_bytes() == b"abc" for p in original_keys)
    assert not list(workdir.glob("member-*"))


def test_selected_download_retries_reuse_complete_cache_and_retain_fragments(
    tmp_path: Path,
) -> None:
    """Run the generated init and main with real rclone through two interrupted layouts."""
    import shutil
    import sys

    if shutil.which("rclone") is None:
        pytest.skip("rclone is required to qualify exact source staging")
    from ingestion.odm.direct.batch_transfer_jobs import build_direct_odm_transfer_job

    entry = selected_entry() | {
        "dataset_id": "cache-retry",
        "set_prefix": "IHV/SORTED/MISSIONS/Big-1/2026-09-25/m3m/cache-retry",
        "total_size": 30,
    }
    job = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="retry")
    pod = pod_spec_of(job)
    assert pod.get("initContainers"), "Selected caches must normalize before the copy"
    init = pod["initContainers"][0]
    assert init["volumeMounts"] == [{"name": "workspace", "mountPath": "/cache"}]
    assert not init.get("envFrom")
    assert not any("secretKeyRef" in e.get("valueFrom", {}) for e in init.get("env", []))
    work = tmp_path / "work"
    retained = tmp_path / "retained"
    script = (
        pod["containers"][0]["args"][0]
        .replace("/workspace/odm-cache-retry", str(work))
        .replace("/config/rclone", str(tmp_path / "config"))
    )
    mapping = {}
    originals = {}
    for index, member in enumerate(entry["source_inputs"]):
        source = tmp_path / "sources" / str(index)
        source.mkdir(parents=True)
        for row in entry["source_family_selection"]["source_objects"]:
            if row["source_id"] == member["source"]:
                path = source / Path(row["key"]).name
                path.write_bytes(b"abc")
                originals[path] = (path.stat().st_ino, path.stat().st_mtime_ns)
                if row["band"] != "RGB":
                    mapping[path.name] = (index, path)
        script = script.replace("s3:ihv-cenic/" + member["set_prefix"], str(source) + "/")
    for name, (index, source) in mapping.items():
        if index == 0:
            target = work / "images" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    second = next(name for name, (index, _) in mapping.items() if index == 1)
    target = work / "member-1" / "images" / second
    target.parent.mkdir(parents=True)
    shutil.copy2(mapping[second][1], target)
    fragment_name = second + ".dead.partial"
    (target.parent / fragment_name).write_bytes(b"fragment-one")

    for attempt in ("first", "second"):
        cached = {
            p.name: (p.stat().st_ino, p.stat().st_mtime_ns)
            for p in work.rglob("*")
            if p.is_file() and p.name in mapping
        }
        anchors = tmp_path / ("identities-" + attempt)
        anchors.mkdir()
        for path in work.rglob("*"):
            if path.is_file() and path.name in cached:
                os.link(path, anchors / path.name)
        args = list(init["args"])
        args[:2] = [str(work), str(retained)]
        env = {**os.environ, "POD_UID": attempt, "AWS_S3_ENDPOINT": "https://example.invalid"}
        result = subprocess.run(
            [sys.executable, *init["command"][1:], *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
        result = subprocess.run(
            ["sh", "-c", script], env=env, capture_output=True, text=True, timeout=30
        )
        assert result.returncode == 0, result.stderr
        assert {p.name for p in (work / "images").iterdir()} == set(mapping)
        assert {
            name: (
                (work / "images" / name).stat().st_ino,
                (work / "images" / name).stat().st_mtime_ns,
            )
            for name in cached
        } == cached
        assert all((work / "images" / name).read_bytes() == b"abc" for name in mapping)
        assert (retained / "first/fragments/member-1/images" / fragment_name).read_bytes() == (
            b"fragment-one"
        )
        if attempt == "first":
            partial = work / "member-1/images" / fragment_name
            partial.parent.mkdir(parents=True)
            partial.write_bytes(b"fragment-two")
    assert (retained / "second/fragments/member-1/images" / fragment_name).read_bytes() == (
        b"fragment-two"
    )
    assert all(
        (p.stat().st_ino, p.stat().st_mtime_ns) == identity
        for p, identity in originals.items()
    )


_ROUTE = "IHV/SORTED/UGCS/{route}/2026-09-25/m3m/DJI_202609251201_001"


def _split_first_member(entry: dict) -> dict[str, str]:
    """Place the first member's images in two route folders, as a verified split does."""
    keys = [
        row["key"]
        for row in entry["source_family_selection"]["source_objects"]
        if row["source_id"] == entry["source_inputs"][0]["source"]
    ]
    return {
        key: _ROUTE.format(route="Big-1" if i % 2 else "Big-2") + "/" + Path(key).name
        for i, key in enumerate(keys)
    }


def test_real_download_reads_relocated_images_from_their_current_folders(
    tmp_path: Path,
) -> None:
    """A split member downloads each image from its current folder into one member folder."""
    import shutil

    if shutil.which("rclone") is None:
        pytest.skip("rclone is required to qualify exact source staging")
    entry = selected_entry()
    entry["source_locations"] = _split_first_member(entry)
    workdir = tmp_path / "work"
    script = _group_download_script(entry, str(workdir), max_depth=1).replace(
        "/config/rclone", str(tmp_path / "config")
    )
    for row in entry["source_family_selection"]["source_objects"]:
        key = entry["source_locations"].get(row["key"], row["key"])
        folder, _, name = key.rpartition("/")
        local = tmp_path / "s3" / folder
        local.mkdir(parents=True, exist_ok=True)
        (local / name).write_bytes(b"abc")
        script = script.replace(f"s3:ihv-cenic/{folder}/", str(local) + "/")
    assert "s3:ihv-cenic/" + entry["source_inputs"][0]["set_prefix"] not in script
    result = subprocess.run(
        ["sh", "-c", script],
        env={**os.environ, "AWS_S3_ENDPOINT": "https://example.invalid"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    selection = selected_source_inventory(entry)
    assert selection is not None
    assert {p.name for p in (workdir / "images").iterdir()} == {
        Path(r["key"]).name for r in selection.images
    }


@pytest.mark.parametrize(
    "change",
    [
        lambda key: key.replace("_MS_G.TIF", "_MS_X.TIF"),
        lambda key: key.replace("DJI_202609251201_001/", "DJI_202609251202_002/"),
        lambda key: key.replace("2026-09-25", "2026-09-26"),
        lambda key: key.replace("IHV/SORTED/", "IHV/SORTED/../"),
    ],
    ids=["renamed", "other-capture", "other-day", "parent-segment"],
)
def test_a_relocated_image_must_keep_its_name_in_a_same_day_folder_of_its_capture(
    change,
) -> None:
    """Refuse a current location that could stage a different file."""
    entry = selected_entry()
    locations = _split_first_member(entry)
    first = next(k for k in locations if k.endswith("_MS_G.TIF"))
    entry["source_locations"] = locations | {first: change(locations[first])}

    with pytest.raises(ValueError, match="relocated"):
        _group_download_script(entry, "/workspace/job", max_depth=1)
