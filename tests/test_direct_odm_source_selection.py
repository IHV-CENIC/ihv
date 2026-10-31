"""Check exact whole-family selections at approval, transfer and native preflight."""

from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess

import pytest

from ingestion.direct_odm_source_selection import (
    selected_source_inventory,
    selection_preflight_script,
    native_selection_command,
)
from ingestion.direct_odm_batch_approval import build_direct_odm_batch_approval_manifest
from ingestion.direct_odm_batch_transfer_jobs import _group_download_script
from ingestion import direct_odm_batch_process_scripts
from ingestion.direct_odm_batch_profiles import direct_odm_resource_profile
from ingestion.direct_odm_local_job import (
    _local_process_script,
    _persist_local_metadata_script,
)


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


def test_exact_selection_keeps_spectral_families_and_binds_all_reviewed_images() -> None:
    """RGB evidence remains bound while only the four spectral bands enter ODM."""
    entry = selected_entry()
    selection = selected_source_inventory(entry)
    assert selection is not None
    assert len(selection.images) == 8
    assert {r["band"] for r in selection.images} == {"Green", "Red", "RedEdge", "NIR"}
    changed = copy.deepcopy(entry)
    changed["source_family_selection"]["source_objects"][0]["header_sha256"] = "b" * 64
    assert selected_source_inventory(changed).digest != selection.digest
    assert selected_source_inventory({}) is None


@pytest.mark.parametrize(
    "change",
    ["band_gap", "uuid", "date", "inventory", "key", "duplicate", "count", "exclusion"],
)
def test_unqualified_family_selection_is_rejected(change: str) -> None:
    """Incomplete or changed source identity cannot become a processing selection."""
    entry = selected_entry()
    selection = entry["source_family_selection"]
    if change == "band_gap":
        selection["source_objects"][1]["band"] = "Red"
    elif change == "uuid":
        selection["source_objects"][1]["capture_uuid"] = "c" * 32
    elif change == "date":
        entry["source_inputs"][1]["capture_date"] = "2026-09-26"
    elif change == "inventory":
        entry["source_inputs"][0]["source_manifest_sha256"] = "f" * 64
    elif change == "key":
        selection["source_objects"][1]["key"] += "/../bad.TIF"
    elif change == "duplicate":
        selection["source_objects"].append(selection["source_objects"][0])
    elif change == "count":
        entry["processing_file_count"] = 7
    else:
        entry["excluded_native_image_names"] = ["unreviewed.TIF"]
    with pytest.raises(ValueError):
        selected_source_inventory(entry)


@pytest.mark.parametrize("change", [None, "bytes", "uuid", "extra"])
def test_native_preflight_checks_selected_bytes_and_capture_identity(
    tmp_path: Path, change: str | None
) -> None:
    """A real generated script rejects changed bytes, UUIDs and unselected images."""
    entry = selected_entry()
    selection = selected_source_inventory(entry)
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


@pytest.mark.parametrize(
    "change", [None, "missing_digest", "changed_selection", "partial_source", "mixed_source"]
)
def test_approval_binds_exact_families_to_loaded_header_review(change: str | None) -> None:
    """Native aggregate counts alone cannot approve a different exact selection."""
    entry = selected_entry()
    entry.update(
        status="ready",
        modality="multispectral",
        relative_set_path="MISSIONS/Big-1/2026-09-25/m3m/mission-big-1",
        set_prefix="IHV/SORTED/MISSIONS/Big-1/2026-09-25/m3m/mission-big-1",
        total_size=30,
    )
    entry["path_metadata"].update(source="m3m", set_name="mission-big-1")
    evidence = {
        "source_family_selection_sha256": selected_source_inventory(entry).digest,
        "sources": {
            member["source"]: {
                "source_manifest_sha256": member["source_manifest_sha256"],
                "native_headers_checked": 5,
                "rgb_headers": 1,
                "missing_pitch": 0,
                "incomplete_families": 0,
                "non_nadir": [],
                "models": ["M3M"],
                "dimensions": [[5280, 3956]],
                "all_photo_clocks_match_names": True,
                "capture_uuid_present": True,
                "capture_uuids_unique": True,
                "mrk_registration_samples": 1,
                "mrk_match_method": "capture_id_timestamp",
                "mrk_max_delta_m": 0.01,
            }
            for member in entry["source_inputs"]
        },
    }
    if change in {"partial_source", "mixed_source"}:
        entry["source_inputs"][0]["source_native_image_count"] = 10
        if change == "mixed_source":
            quality = evidence["sources"][entry["source_inputs"][0]["source"]]
            quality.update(
                native_headers_checked=10,
                rgb_headers=2,
                mrk_registration_samples=2,
                non_nadir=[["unselected-oblique.JPG", -23]],
            )
    if change == "missing_digest":
        del evidence["source_family_selection_sha256"]
    raw = json.dumps(evidence).encode()
    entry["native_header_review"] = {
        "evidence_uri": "review.json",
        "evidence_sha256": hashlib.sha256(raw).hexdigest(),
    }
    if change == "changed_selection":
        entry["source_family_selection"]["source_objects"][0]["header_sha256"] = "b" * 64
    result = build_direct_odm_batch_approval_manifest(
        {"set_validation": {"sets": [entry]}},
        approved_by="operator",
        native_header_evidence_loader=lambda _: raw,
    )
    assert len(result["candidates"]) == (1 if change is None else 0)
    if change is None:
        approved = result["candidates"][0]
        assert approved["source_family_selection"] == entry["source_family_selection"]
        assert approved["processing_file_count"] == 8
        entry["source_family_selection"]["families"].clear()
        assert len(approved["source_family_selection"]["families"]) == 2
    else:
        reason = {
            "partial_source": "joint_native_header_count_mismatch",
            "mixed_source": "joint_native_header_quality_failed",
        }.get(change, "joint_source_family_selection_evidence_mismatch")
        assert result["skipped_sets"][0]["reason"] == reason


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
    assert {p.name for p in (workdir / "images").iterdir()} == {
        Path(r["key"]).name for r in selected_source_inventory(entry).images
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
    from ingestion.direct_odm_batch_transfer_jobs import build_direct_odm_transfer_job

    entry = selected_entry() | {
        "dataset_id": "cache-retry",
        "set_prefix": "IHV/SORTED/MISSIONS/Big-1/2026-09-25/m3m/cache-retry",
        "total_size": 30,
    }
    job = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="retry")
    pod = job["spec"]["template"]["spec"]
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


def test_large_native_selection_script_runs_below_argument_limits(tmp_path: Path) -> None:
    """Execute the exact encoded transport with a script larger than Linux permits per arg."""
    destination = tmp_path / "result.txt"
    script = "# " + "selected family " * 12000 + "\nprintf verified > " + str(destination)
    command, args = native_selection_command(script)
    assert max(len(arg.encode()) for arg in command + args) < 120000
    result = subprocess.run(command + args, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert destination.read_text() == "verified"


def test_large_local_metadata_retains_dataset_and_selection_program(monkeypatch) -> None:
    """Inspect the script delivered through both real metadata transport wrappers."""
    import base64
    import zlib
    from ingestion.direct_odm_local_job import build_local_odm_metadata_job

    comment = "# selected-family-control " + "complete family " * 12000 + "\n"
    monkeypatch.setattr(
        "ingestion.direct_odm_metadata_job.selection_preflight_script",
        lambda _entry, _workdir: comment,
    )
    entry = selected_entry() | {
        "dataset_id": "large-local-metadata",
        "set_prefix": "IHV/SORTED/MISSIONS/Big-1/2026-09-25/m3m/large-local-metadata",
        "total_size": 30,
        "workspace_mode": "node_local",
    }
    job = build_local_odm_metadata_job(
        entry, batch_id="transport", job_name="metadata-control"
    )
    container = job["spec"]["template"]["spec"]["containers"][0]
    outer = (
        container["args"][0]
        if container["command"][0] == "/bin/bash"
        else zlib.decompress(base64.b64decode("".join(container["args"]))).decode()
    )
    program = shlex.split(outer.splitlines()[1])
    delivered = (
        program[2]
        if program[0] == "/bin/bash"
        else zlib.decompress(base64.b64decode("".join(program[3:]))).decode()
    )
    assert "--end-with dataset" in delivered
    assert "odm-metadata-source-sha256.json" in delivered
    assert comment in delivered


@pytest.mark.parametrize("wrapper", ["process", "metadata"])
def test_large_native_selection_survives_nested_wrappers(tmp_path: Path, wrapper: str) -> None:
    """Bound the inner execution too and retain normal evidence and exit handling."""
    destination = tmp_path / "result.txt"
    script = "# " + "selected family " * 12000 + "\nprintf verified > " + str(destination)
    if wrapper == "process":
        wrapped = _local_process_script(script, str(tmp_path), "", str(tmp_path / "logs"))
    else:
        for name in (
            "images.json",
            "odm-metadata-source-sha256.json",
            "odm-input-family-review.json",
            "odm-orientation-review.json",
            "odm-source-rtk-summary.json",
        ):
            (tmp_path / name).write_text("verified")
        wrapped = _persist_local_metadata_script(
            script, str(tmp_path), str(tmp_path / "cache")
        )
    assert max(len(arg.encode()) for arg in shlex.split(wrapped)) < 120000
    command, args = native_selection_command(wrapped)
    assert max(len(arg.encode()) for arg in command + args) < 120000
    result = subprocess.run(command + args, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert destination.read_text() == "verified"
    if wrapper == "process":
        assert (tmp_path / "local-process.exit").read_text().strip() == "0"
    else:
        assert (tmp_path / "cache/images.json").read_text() == "verified"


@pytest.mark.parametrize("failure", ["report", "bytes"])
def test_shared_processor_stops_before_odm_when_selection_guard_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """The ordinary bash caller must stop on either selection guard failure."""
    entry = selected_entry()
    destination = tmp_path / "processor-ran"
    if failure == "bytes":
        (tmp_path / "odm-selected-source-review.json").write_text(
            json.dumps(
                {
                    "selection_sha256": selected_source_inventory(entry).digest,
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
