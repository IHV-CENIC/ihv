"""Direct ODM metadata Job resources and processor admission contracts."""

from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from types import SimpleNamespace

from ingestion.odm.direct.batch_job_support import DIRECT_ODM_SCRATCH_CLAIM
from ingestion.odm.direct.batch_transitions import advance_execution_state
from ingestion.odm.direct.local_job import build_local_odm_job
from ingestion.odm.direct.metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    build_odm_metadata_job,
    odm_metadata_job_name,
)
from dev.tools.image_pins import OUR_REGISTRY
from tests.support.image_pin_support import assert_pinned
from tests.support.k8s_manifest_support import pod_spec_of


def _entry() -> dict:
    """Return a fresh RGB source entry for metadata admission tests."""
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
    """Keep metadata work on the pinned ihv-odm dataset stage, and small, before large work."""
    job = build_odm_metadata_job(_entry(), batch_id="test")
    pod = pod_spec_of(job)
    container = pod["containers"][0]
    assert_pinned(container["image"], OUR_REGISTRY + "ihv-odm")
    assert container["resources"]["requests"]["cpu"] == "1"
    assert container["resources"]["requests"]["memory"] == "2Gi"
    assert container["resources"]["requests"]["ephemeral-storage"] == "512Mi"
    assert container["resources"]["limits"] == container["resources"]["requests"]
    assert "--end-with dataset" in container["args"][0]
    assert "odm-metadata-source-sha256.json" in container["args"][0]
    assert "odm-input-family-review.json" in container["args"][0]
    assert "odm-orientation-review.json" in container["args"][0]
    assert job["metadata"]["name"] == odm_metadata_job_name("rgb-example")
    assert "family" in job["metadata"]["name"]
    assert "rm -rf -- /workspace/odm-rgb-example/images" in container["args"][0]
    assert pod["volumes"][0]["persistentVolumeClaim"]["claimName"] == (
        "map-direct-odm-scratch-west-v1"
    )
    assert (
        "--end-with dataset"
        not in pod_spec_of(
            build_local_odm_job(_entry(), batch_id="test", require_metadata=True)
        )["initContainers"][1]["args"][0]
    )


def test_large_metadata_job_keeps_every_argument_below_linux_limit(monkeypatch) -> None:
    """Deliver large survey selections without exceeding Linux's single-argument bound."""
    selection_script = "# " + "selected family " * 12000 + "\n"
    monkeypatch.setattr(
        "ingestion.odm.direct.metadata_job.selection_preflight_script",
        lambda _entry, _workdir: selection_script,
    )
    job = build_odm_metadata_job(_entry(), batch_id="large-survey")
    container = pod_spec_of(job)["containers"][0]
    assert (
        max(len(arg.encode()) + 1 for arg in container["command"] + container["args"])
        <= 131072
    )


def test_local_processor_waits_for_metadata_and_verifies_download(monkeypatch) -> None:
    """Require metadata completion and source verification before local processing."""
    monkeypatch.setattr(
        "ingestion.odm.direct.batch_transitions._public_asset_is_available",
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
    assert execution["odm_metadata_orientation_version"] == ORIENTATION_PREFLIGHT_VERSION
    assert api.created[-1]["metadata"]["name"].startswith("map-odm-metadata-")
    api.states[("ihv-cenic", execution["odm_metadata_job_name"])] = "succeeded"
    advance_execution_state(entry, execution, {}, product, context=context)
    assert execution["state"] == "local_odm_submitted"
    pod = pod_spec_of(api.created[-1])
    assert {
        "name": "diagnostics",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    } in pod["volumes"]
    download, process = pod["initContainers"]
    assert {"name": "diagnostics", "mountPath": "/odm-metadata", "readOnly": True} in process[
        "volumeMounts"
    ]
    assert "verify" not in download["args"][0]  # check is inline Python, not a helper binary
    assert "ODM source bytes changed" in process["args"][0]
    assert "odm-source-rtk-summary.json" in process["args"][0]
    assert "ODM orientation ineligible" in process["args"][0]
    assert "ODM input families ineligible" in process["args"][0]


def test_old_metadata_job_cannot_admit_a_large_processor() -> None:
    """Reject a completed metadata Job without the current orientation contract."""
    api = BatchApiDouble()
    old_job = "map-odm-metadata-rgb-example"
    api.states[("ihv-cenic", old_job)] = "succeeded"
    execution = {"state": "odm_metadata_submitted", "odm_metadata_job_name": old_job}
    context = SimpleNamespace(batch_api=api, batch_id="test", submit=True)

    advance_execution_state(_entry(), execution, {}, {}, context=context)

    assert execution["state"] == "failed"
    assert execution["reason"] == "odm_metadata_orientation_preflight_missing"
    assert api.created == []


def test_version_marker_cannot_admit_an_old_metadata_job() -> None:
    """Reject an old Job identity even when its execution carries the current version."""
    api = BatchApiDouble()
    old_job = "map-odm-metadata-rgb-example"
    api.states[("ihv-cenic", old_job)] = "succeeded"
    execution = {
        "state": "odm_metadata_submitted",
        "odm_metadata_job_name": old_job,
        "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
    }
    context = SimpleNamespace(batch_api=api, batch_id="test", submit=True)

    advance_execution_state(_entry(), execution, {}, {}, context=context)

    assert execution["state"] == "failed"
    assert execution["reason"] == "odm_metadata_orientation_preflight_missing"
    assert api.created == []
