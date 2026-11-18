"""Protect local ODM Job layout, resource reservations and source guards."""

import subprocess

import pytest

from ingestion.odm.direct_odm_batch_job_support import DIRECT_ODM_SCRATCH_CLAIM
from ingestion.odm.direct_odm_local_job import (
    build_local_odm_metadata_job,
    build_local_odm_job,
)
from tests.support.direct_odm_job_test_support import local_rgb_entry


def test_local_processor_retains_the_standard_48_hour_deadline():
    """A local workspace must retain the documented processor time gate."""
    job = build_local_odm_job(local_rgb_entry(), batch_id="deadline")
    assert job["spec"]["activeDeadlineSeconds"] == 48 * 60 * 60


def test_local_job_rejects_exclusions_without_root_scope():
    """Local processing uses the same source-selection guard as shared scratch."""
    record = local_rgb_entry()
    del record["source_image_scope"]
    record["excluded_native_image_names"] = ["preview_F.JPG"]
    with pytest.raises(ValueError, match="require root_native_only download scope"):
        build_local_odm_job(record, batch_id="test")


def test_local_job_keeps_all_stages_on_one_disk():
    """Keep large source and output files local while persisting processor logs."""
    job = build_local_odm_job(local_rgb_entry(), batch_id="test")
    pod = job["spec"]["template"]["spec"]
    assert pod["volumes"][0] == {"name": "workspace", "emptyDir": {"sizeLimit": "80Gi"}}
    assert next(volume for volume in pod["volumes"] if volume["name"] == "diagnostics") == {
        "name": "diagnostics",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }
    download, process = pod["initContainers"]
    assert [download["name"], process["name"], pod["containers"][0]["name"]] == [
        "download",
        "process",
        "upload",
    ]
    assert "--max-depth 1" in download["args"][0]
    assert "-eq 141" in download["args"][0]
    assert "--feature-quality high" in process["args"][0]
    assert "--pc-quality high" in process["args"][0]
    assert {"name": "diagnostics", "mountPath": "/odm-diagnostics"} in process["volumeMounts"]
    assert "/odm-diagnostics/local-process-logs/" in process["args"][0]
    for container in [download, process, *pod["containers"]]:
        assert container["resources"]["requests"]["ephemeral-storage"] == "80Gi"
        assert {"name": "workspace", "mountPath": "/workspace"} in container["volumeMounts"]


def test_local_metadata_preflight_uses_small_disk_and_shared_evidence():
    """Metadata parsing downloads fresh images and writes proof to the scratch claim."""

    job = build_local_odm_metadata_job(
        {**local_rgb_entry(), "workspace_mode": "node_local"},
        batch_id="orientation-retry-preflight",
        job_name="map-odm-metadata-rgb-example-retry-one",
    )
    pod = job["spec"]["template"]["spec"]
    assert pod["volumes"][0] == {"name": "workspace", "emptyDir": {"sizeLimit": "64Gi"}}
    assert pod["volumes"][-1]["persistentVolumeClaim"]["claimName"] == (
        DIRECT_ODM_SCRATCH_CLAIM
    )
    assert pod["initContainers"][0]["name"] == "download"
    metadata = pod["containers"][0]
    assert metadata["resources"]["requests"]["cpu"] == "1"
    assert metadata["resources"]["requests"]["ephemeral-storage"] == "64Gi"
    assert {"name": "metadata", "mountPath": "/odm-metadata"} in metadata["volumeMounts"]
    assert "odm-orientation-review.json" in metadata["args"][0]
    assert "odm-input-family-review.json" in metadata["args"][0]
    assert "odm-source-rtk-summary.json" in metadata["args"][0]


def test_local_workspace_override_reserves_each_stage_without_changing_processing():
    """An audited larger budget changes storage only, including the volume limit."""
    baseline = build_local_odm_job(local_rgb_entry(), batch_id="test")
    larger = build_local_odm_job(
        {**local_rgb_entry(), "local_workspace_gib": 656}, batch_id="test"
    )
    pod = larger["spec"]["template"]["spec"]
    assert pod["volumes"][0]["emptyDir"]["sizeLimit"] == "656Gi"
    pod["volumes"][0]["emptyDir"]["sizeLimit"] = "80Gi"
    for container in [*pod["initContainers"], *pod["containers"]]:
        for role in ("requests", "limits"):
            assert container["resources"][role]["ephemeral-storage"] == "656Gi"
            container["resources"][role]["ephemeral-storage"] = "80Gi"
    assert larger == baseline


def test_local_memory_override_changes_only_processor_reservation():
    """A targeted OOM retry retains its source and processing settings."""
    record = {**local_rgb_entry(), "file_count": 3485, "total_size": 35130097664}
    baseline = build_local_odm_job(record, batch_id="test")
    larger = build_local_odm_job({**record, "local_process_memory_gib": 512}, batch_id="test")
    baseline_pod = baseline["spec"]["template"]["spec"]
    pod = larger["spec"]["template"]["spec"]
    assert baseline_pod["initContainers"][1]["resources"]["limits"]["memory"] == "320Gi"
    for role in ("requests", "limits"):
        assert pod["initContainers"][1]["resources"][role]["memory"] == "512Gi"
        pod["initContainers"][1]["resources"][role]["memory"] = "320Gi"
    assert larger == baseline


@pytest.mark.parametrize("budget", [None, True, False, "512", 512.0, 0, -1, 319])
def test_local_memory_override_rejects_invalid_or_reduced_budgets(budget):
    """Explicit memory must be whole GiB and at least the selected profile."""
    record = {**local_rgb_entry(), "file_count": 3485, "total_size": 35130097664}
    with pytest.raises(ValueError, match="integer at least as large as the profile"):
        build_local_odm_job({**record, "local_process_memory_gib": budget}, batch_id="test")


def test_local_memory_override_respects_maximum_memory_profile():
    """A TiB profile cannot be reduced through the local memory override."""
    record = {**local_rgb_entry(), "odm_resource_profile": "maximum-memory"}
    with pytest.raises(ValueError, match="integer at least as large as the profile"):
        build_local_odm_job({**record, "local_process_memory_gib": 512}, batch_id="test")


@pytest.mark.parametrize("budget", [None, True, False, "656", 656.0, 0, -1, 79])
def test_local_workspace_override_rejects_invalid_or_reduced_budgets(budget):
    """Explicit budgets must be whole GiB and cannot reduce the source-based default."""
    with pytest.raises(ValueError, match="integer at least as large as the default"):
        build_local_odm_job(
            {**local_rgb_entry(), "local_workspace_gib": budget}, batch_id="test"
        )


def test_native_exclusions_remove_only_named_downloaded_previews(tmp_path):
    """Exact reviewed exclusions preserve native images and cannot escape the workspace."""
    record = local_rgb_entry()
    record["file_count"] = 1
    record["excluded_native_image_names"] = ["preview_F.JPG"]
    job = build_local_odm_job(record, batch_id="test")
    script = job["spec"]["template"]["spec"]["initContainers"][0]["args"][0]
    start = script.index("test -f ")
    script = script[start:].replace("/workspace/odm-rgb-example", str(tmp_path))
    images = tmp_path / "images"
    images.mkdir()
    (images / "preview_F.JPG").write_text("preview")
    (images / "native_D.JPG").write_text("native")
    subprocess.run(["sh", "-ec", script], check=True)
    assert sorted(p.name for p in images.iterdir()) == ["native_D.JPG"]
    record["excluded_native_image_names"] = ["../outside.JPG"]
    with pytest.raises(ValueError, match="basenames"):
        build_local_odm_job(record, batch_id="test")
