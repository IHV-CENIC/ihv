"""Metadata preflight and source-byte admission checks for direct ODM."""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

from direct_odm_batch_runner_test_support import BatchApiDouble
from ingestion.direct_odm_batch_transitions import advance_execution_state
from ingestion.direct_odm_local_job import build_local_odm_job
from ingestion.direct_odm_metadata_job import (
    build_odm_metadata_job,
    metadata_manifest_script,
    verify_metadata_script,
)


def _entry() -> dict:
    return {
        "dataset_id": "rgb-example",
        "set_prefix": "IHV/SORTED/example",
        "asset_class": "drone_rgb_image",
        "file_count": 2,
        "total_size": 2048,
        "workspace_mode": "node_local",
        "source_image_scope": "root_native_only",
    }


def test_metadata_job_uses_pinned_dataset_stage_before_large_resources() -> None:
    job = build_odm_metadata_job(_entry(), batch_id="test")
    pod = job["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert container["image"] == "docker.io/opendronemap/odm:3.6.2"
    assert container["resources"]["requests"]["cpu"] == "2"
    assert container["resources"]["requests"]["memory"] == "16Gi"
    assert "--end-with dataset" in container["args"][0]
    assert "odm-metadata-source-sha256.json" in container["args"][0]
    assert "rm -rf -- /workspace/odm-rgb-example/images" in container["args"][0]
    assert pod["volumes"][0]["persistentVolumeClaim"]["claimName"] == (
        "map-direct-odm-scratch"
    )
    assert (
        "--end-with dataset"
        not in build_local_odm_job(_entry(), batch_id="test", require_metadata=True)["spec"][
            "template"
        ]["spec"]["initContainers"][1]["args"][0]
    )


def test_hash_manifest_rejects_source_and_cache_changes(tmp_path: Path) -> None:
    images = tmp_path / "images"
    images.mkdir()
    (images / "one.JPG").write_bytes(b"source-one")
    (images / "two.JPG").write_bytes(b"source-two")
    (tmp_path / "images.json").write_text(
        json.dumps([{"filename": "one.JPG"}, {"filename": "two.JPG"}])
    )

    subprocess.run(["bash", "-ec", metadata_manifest_script(str(tmp_path))], check=True)
    check = verify_metadata_script(str(tmp_path))
    subprocess.run(["bash", "-ec", check], check=True)

    (images / "one.JPG").write_bytes(b"changed-one")
    source_failure = subprocess.run(["bash", "-ec", check], capture_output=True, text=True)
    assert source_failure.returncode != 0
    assert "source bytes changed" in source_failure.stderr

    (images / "one.JPG").write_bytes(b"source-one")
    (tmp_path / "images.json").write_text("[]")
    cache_failure = subprocess.run(["bash", "-ec", check], capture_output=True, text=True)
    assert cache_failure.returncode != 0
    assert "metadata cache changed" in cache_failure.stderr


def test_local_processor_waits_for_metadata_and_verifies_download(monkeypatch) -> None:
    monkeypatch.setattr(
        "ingestion.direct_odm_batch_transitions._public_asset_is_available",
        lambda _uri: False,
    )
    api = BatchApiDouble()
    context = SimpleNamespace(batch_api=api, batch_id="test", submit=True)
    entry = _entry()
    execution = {"state": "queued"}
    product = {"public_asset_uri": "s3://missing"}

    advance_execution_state(entry, execution, {}, product, context=context)
    assert execution["state"] == "odm_download_submitted"
    assert api.created[-1]["metadata"]["name"].startswith("map-download-")
    api.states[("ihv-cenic", execution["direct_odm_download_job_name"])] = "succeeded"
    advance_execution_state(entry, execution, {}, product, context=context)
    assert execution["state"] == "odm_metadata_submitted"
    assert api.created[-1]["metadata"]["name"].startswith("map-odm-metadata-")
    api.states[("ihv-cenic", execution["odm_metadata_job_name"])] = "succeeded"
    advance_execution_state(entry, execution, {}, product, context=context)
    assert execution["state"] == "local_odm_submitted"
    pod = api.created[-1]["spec"]["template"]["spec"]
    assert pod["volumes"][-1]["name"] == "metadata"
    download, process = pod["initContainers"]
    assert "verify" not in download["args"][0]  # check is inline Python, not a helper binary
    assert "ODM source bytes changed" in download["args"][0]
    assert "ODM source bytes changed" in process["args"][0]
