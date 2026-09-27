"""Tests for direct-ODM shared, processor, and transfer Job owners."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import ingestion.direct_odm_batch_job_support as direct_odm_batch_job_support
import ingestion.direct_odm_batch_process_job as direct_odm_batch_process_job
import ingestion.direct_odm_batch_process_scripts as direct_odm_batch_process_scripts
import ingestion.direct_odm_batch_transfer_jobs as direct_odm_batch_transfer_jobs
import ingestion.direct_odm_gdal_preflight as direct_odm_gdal_preflight
import ingestion.direct_odm_orthophoto_recovery as direct_odm_orthophoto_recovery
import ingestion.direct_odm_orthophoto_sequential as direct_odm_orthophoto_sequential
import ingestion.direct_odm_orthophoto_tiled as direct_odm_orthophoto_tiled
import ingestion.fullres_cog_jobs as fullres_cog_jobs
import ingestion.i360_stitch_process_job as i360_stitch_process_job
import ingestion.i360_stitch_transfer_jobs as i360_stitch_transfer_jobs
import ingestion.kubernetes_job_identity as kubernetes_job_identity
import ingestion.kubernetes_job_manifest as kubernetes_job_manifest
import ingestion.kubernetes_rclone_container as kubernetes_rclone_container
import pytest
from ingestion.direct_odm_batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
    DIRECT_ODM_SCRATCH_CLAIM,
    direct_odm_job_name,
)
from ingestion.direct_odm_batch_process_job import (
    DIRECT_ODM_PROCESS_IMAGE,
    build_direct_odm_job,
)
from ingestion.direct_odm_batch_transfer_jobs import (
    build_direct_odm_transfer_job,
    direct_odm_transfer_job_name,
)


def test_batch_jobs_preserve_direct_odm_resources_and_paths() -> None:
    """The rendered direct-ODM Jobs keep the proven CPU production profile."""

    entry = _entry()
    direct = build_direct_odm_job(entry, batch_id="20260717-45-image-sets")
    download = build_direct_odm_transfer_job(
        entry,
        stage="source-download",
        batch_id="20260717-45-image-sets",
    )
    workspace_upload = build_direct_odm_transfer_job(
        entry,
        stage="workspace-upload",
        batch_id="20260717-45-image-sets",
    )
    process = direct["spec"]["template"]["spec"]["containers"][0]
    downloader = download["spec"]["template"]["spec"]["containers"][0]
    upload = workspace_upload["spec"]["template"]["spec"]["containers"][0]
    assert process["resources"]["requests"] == {
        "cpu": "32",
        "memory": "320Gi",
        "ephemeral-storage": "100Gi",
    }
    assert "nvidia.com/gpu" not in process["resources"]["limits"]
    assert "nvidia.com/gpu" not in process["resources"]["requests"]
    assert process["image"] == DIRECT_ODM_PROCESS_IMAGE
    pod_spec = direct["spec"]["template"]["spec"]
    assert direct["metadata"]["namespace"] == DIRECT_ODM_JOB_NAMESPACE
    assert download["metadata"]["namespace"] == DIRECT_ODM_JOB_NAMESPACE
    assert workspace_upload["metadata"]["namespace"] == DIRECT_ODM_JOB_NAMESPACE
    assert pod_spec["nodeSelector"] == {"kubernetes.io/os": "linux"}
    assert pod_spec.get("initContainers") is None
    assert "tolerations" not in pod_spec
    assert direct["metadata"]["labels"]["ihv.cenic/resource-profile"] == "full"
    assert process["env"] == [
        {"name": "MAP_SCALEODM_ORTHOPHOTO_RESOLUTION", "value": "0.1"},
        {"name": "MAP_ODM_GDAL_CACHE_MAX_MIB", "value": "16384"},
    ]
    assert "--radiometric-calibration camera" in process["args"][0]
    assert "--max-concurrency 32" in process["args"][0]
    assert "for tool in gdalbuildvrt gdal_translate gdalinfo" in process["args"][0]
    assert 'test -n "$(find' in process["args"][0]
    assert all(container["name"] != "upload" for container in pod_spec["containers"])
    assert pod_spec["volumes"][0] == {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }
    assert upload["resources"]["requests"] == {
        "cpu": "1",
        "memory": "2Gi",
        "ephemeral-storage": "2Gi",
    }
    assert downloader["resources"]["requests"] == {
        "cpu": "2",
        "memory": "8Gi",
        "ephemeral-storage": "20Gi",
    }
    workspace = "/workspace/odm-drone-multispectral-20260108-h4-dji-202601081557-002"
    upload_script = upload["args"][0]
    assert f"test -d '{workspace}'" in upload_script
    assert f"rm -rf '{workspace}'" in upload_script
    assert "--exclude '/images/**'" in upload_script
    source_uri = "s3:ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/"
    download_script = downloader["args"][0]
    assert source_uri in download_script
    assert "\n+  --config" not in download_script
    assert "\n  --config /config/rclone/rclone.conf" in download_script
    assert "\n+  --orthophoto" not in process["args"][0]
    for container in (
        *download["spec"]["template"]["spec"]["containers"],
        *direct["spec"]["template"]["spec"]["containers"],
    ):
        assert "\n+  " not in container["args"][0]


@pytest.mark.parametrize("scope", [None, "", "recursive", "root_native_only_typo"])
def test_download_rejects_native_exclusions_outside_root_scope(scope: str | None) -> None:
    """Do not silently retain images that the approval explicitly excludes."""
    entry = _entry() | {"excluded_native_image_names": ["preview_F.JPG"]}
    if scope is not None:
        entry["source_image_scope"] = scope
    with pytest.raises(ValueError, match="require root_native_only download scope"):
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="scope")


def test_download_without_exclusions_preserves_legacy_scope() -> None:
    """An empty exclusion list does not restrict a legacy recursive download."""
    entry = _entry()
    original = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="scope")
    entry["excluded_native_image_names"] = []
    assert (
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="scope")
        == original
    )


def test_m3m_four_band_download_selects_spectral_input_and_checks_count() -> None:
    """An approved spectral trial excludes paired RGB without changing source inventory."""

    entry = _entry() | {
        "source_image_selection": "m3m_four_band",
        "processing_file_count": 4,
        "file_count": 5,
    }
    job = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="spectral")
    script = job["spec"]["template"]["spec"]["containers"][0]["args"][0]
    assert "+ *_MS_*.TIF" in script
    assert "+ *.JPG" not in script
    assert "-eq 4" in script

    entry["path_metadata"] = {"capture_date": "2026-05-27"}
    entry["source_inputs"] = [
        {
            "set_prefix": "IHV/SORTED/UGCS/Big-2/2026-05-27/m3m/DJI_202605271338_003",
            "capture_date": "2026-05-27",
        }
    ]
    group = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="spectral")
    script = group["spec"]["template"]["spec"]["containers"][0]["args"][0]
    assert "+ *_MS_*.TIF" in script
    assert "+ *.JPG" not in script
    assert "-eq 4" in script


def test_m3m_four_band_filter_copies_only_four_spectral_files(tmp_path: Path) -> None:
    """Real rclone leaves the paired RGB source in place and excludes it from ODM."""

    import os
    import shutil
    import subprocess

    if shutil.which("rclone") is None:
        pytest.skip("rclone is required to check the production filter")
    source = tmp_path / "source"
    source.mkdir()
    for band in ("G", "NIR", "RE", "R"):
        (source / f"DJI_20260527134050_0001_MS_{band}_point0.TIF").write_text(band)
    rgb = source / "DJI_20260527134050_0001_D_point0.JPG"
    rgb.write_text("RGB")
    entry = _entry() | {
        "source_image_selection": "m3m_four_band",
        "processing_file_count": 4,
        "file_count": 5,
    }
    job = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="spectral")
    script = job["spec"]["template"]["spec"]["containers"][0]["args"][0]
    workdir = tmp_path / "work"
    script = script.replace(
        "/workspace/odm-drone-multispectral-20260108-h4-dji-202601081557-002",
        str(workdir),
    ).replace("/config/rclone", str(tmp_path / "config"))
    script = script.replace(
        "s3:ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/",
        str(source),
    )
    result = subprocess.run(
        ["sh", "-c", script],
        env={**os.environ, "AWS_S3_ENDPOINT": "https://example.invalid"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert len(list((workdir / "images").glob("*.TIF"))) == 4
    assert not list((workdir / "images").glob("*.JPG"))
    assert rgb.read_text() == "RGB"


@pytest.mark.parametrize("selection", ["m3m_four_band", "unknown"])
def test_m3m_four_band_download_requires_approved_selection_count(selection: str) -> None:
    entry = _entry() | {"source_image_selection": selection}
    with pytest.raises(ValueError, match="selection|processing_file_count"):
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="spectral")


def test_m3m_four_band_download_rejects_rgb_asset() -> None:
    entry = _entry() | {
        "asset_class": "drone_rgb_image",
        "source_image_selection": "m3m_four_band",
        "processing_file_count": 4,
    }
    with pytest.raises(ValueError, match="requires drone_multispectral"):
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="spectral")


def test_download_rejects_unknown_source_scope_without_exclusions() -> None:
    entry = _entry() | {"source_image_scope": "root_native_only_typo"}
    with pytest.raises(ValueError, match="unsupported ODM source image scope"):
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="scope")


def test_root_download_exclusions_preserve_job_identity() -> None:
    """Image basenames must not replace the transfer Job's Kubernetes name."""
    entry = _entry() | {
        "file_count": 1,
        "source_image_scope": "root_native_only",
        "excluded_native_image_names": ["preview_F.JPG", "other_F.JPG"],
    }
    job = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="scope")
    assert job["metadata"]["name"] == direct_odm_transfer_job_name(
        entry["dataset_id"], stage="source-download"
    )
    script = job["spec"]["template"]["spec"]["containers"][0]["args"][0]
    assert "--max-depth 1" in script
    for image_name in entry["excluded_native_image_names"]:
        assert f"/images/{image_name}" in script


def test_workspace_upload_does_not_apply_source_exclusion_rules() -> None:
    """Source selection must not prevent preservation of a completed workspace."""
    entry = _entry()
    original = build_direct_odm_transfer_job(entry, stage="workspace-upload", batch_id="scope")
    entry["excluded_native_image_names"] = ["preview_F.JPG"]
    assert (
        build_direct_odm_transfer_job(entry, stage="workspace-upload", batch_id="scope")
        == original
    )


def test_batch_job_names_are_stable_kubernetes_names() -> None:
    """Dataset-derived names remain bounded and distinct across job stages."""

    dataset_id = "drone-multispectral-20260108-h4-dji-202601081557-002"
    direct = direct_odm_job_name(dataset_id)
    download = direct_odm_transfer_job_name(dataset_id, stage="source-download")
    workspace_upload = direct_odm_transfer_job_name(dataset_id, stage="workspace-upload")

    assert len(direct) <= 63
    assert len(download) <= 63
    assert len(workspace_upload) <= 63
    assert direct != download
    assert direct != workspace_upload

    unsupported_stage: Any = "archive"
    with pytest.raises(ValueError, match="unsupported direct-ODM transfer stage: archive"):
        direct_odm_transfer_job_name(dataset_id, stage=unsupported_stage)


def test_direct_odm_job_renderers_expose_only_direct_stage_surfaces() -> None:
    """Keep shared contracts, processing, and transfer rendering on direct owners."""

    assert not Path("ingestion/direct_odm_batch_jobs.py").exists()
    assert set(direct_odm_batch_job_support.__all__) == {
        "DIRECT_ODM_JOB_NAMESPACE",
        "DIRECT_ODM_SCRATCH_CLAIM",
        "direct_odm_job_name",
        "direct_odm_retry_job_name",
        "direct_odm_scratch_workspace_volume",
    }
    assert direct_odm_batch_process_job.__all__ == [
        "DIRECT_ODM_PROCESS_IMAGE",
        "build_direct_odm_job",
    ]
    assert direct_odm_batch_transfer_jobs.__all__ == [
        "build_direct_odm_transfer_job",
        "direct_odm_transfer_job_name",
    ]


def test_direct_odm_resources_scale_only_for_complete_small_source_inventories() -> None:
    """Both count and bytes must fit a tier before the processor reservation shrinks."""

    cases = (
        (512, 8 * 1024**3, "compact", "8", "96Gi", "1", "4096"),
        (1200, 16 * 1024**3, "balanced", "16", "192Gi", "2", "8192"),
        (1201, 16 * 1024**3, "full", "32", "320Gi", "2", "16384"),
        (512, 16 * 1024**3 + 1, "full", "32", "320Gi", "2", "16384"),
    )
    for file_count, total_size, profile, cpu, memory, download_cpu, cache_max_mib in cases:
        entry = _entry() | {"file_count": file_count, "total_size": total_size}
        direct = build_direct_odm_job(entry, batch_id="capacity-test")
        download = build_direct_odm_transfer_job(
            entry,
            stage="source-download",
            batch_id="capacity-test",
        )
        process = direct["spec"]["template"]["spec"]["containers"][0]
        downloader = download["spec"]["template"]["spec"]["containers"][0]

        assert direct["metadata"]["labels"]["ihv.cenic/resource-profile"] == profile
        assert process["resources"]["requests"]["cpu"] == cpu
        assert process["resources"]["requests"]["memory"] == memory
        assert f"--max-concurrency {cpu}" in process["args"][0]
        assert "expected ODM memory expression not found" in process["args"][0]
        assert process["env"][1] == {
            "name": "MAP_ODM_GDAL_CACHE_MAX_MIB",
            "value": cache_max_mib,
        }
        assert downloader["resources"]["requests"]["cpu"] == download_cpu


def test_direct_odm_high_memory_recovery_profile_keeps_concurrency_and_cache_bounded() -> None:
    """A verified orthophoto OOM can opt into memory, not more workers or cache."""

    entry = _entry() | {
        "file_count": 859,
        "total_size": 8627112168,
        "odm_resource_profile": "high-memory",
    }
    direct = build_direct_odm_job(entry, batch_id="high-memory-recovery")
    process = direct["spec"]["template"]["spec"]["containers"][0]

    assert direct["metadata"]["labels"]["ihv.cenic/resource-profile"] == "high-memory"
    assert process["resources"]["requests"]["cpu"] == "16"
    assert process["resources"]["requests"]["memory"] == "192Gi"
    assert "--max-concurrency 16" in process["args"][0]
    assert process["env"][1] == {
        "name": "MAP_ODM_GDAL_CACHE_MAX_MIB",
        "value": "8192",
    }


def test_direct_odm_maximum_memory_recovery_profile_uses_the_per_pod_ceiling() -> None:
    """An explicitly measured grid can use the available per-Pod memory ceiling."""

    entry = _entry() | {
        "file_count": 859,
        "total_size": 8627112168,
        "odm_resource_profile": "maximum-memory",
    }
    direct = build_direct_odm_job(entry, batch_id="maximum-memory-recovery")
    process = direct["spec"]["template"]["spec"]["containers"][0]

    assert direct["metadata"]["labels"]["ihv.cenic/resource-profile"] == "maximum-memory"
    assert process["resources"]["requests"]["cpu"] == "16"
    assert process["resources"]["requests"]["memory"] == "1Ti"
    assert process["resources"]["requests"]["ephemeral-storage"] == "300Gi"
    assert "--max-concurrency 16" in process["args"][0]
    assert process["env"][1] == {
        "name": "MAP_ODM_GDAL_CACHE_MAX_MIB",
        "value": "8192",
    }


def test_direct_odm_job_dispatches_selected_orthophoto_recovery() -> None:
    """The processor Job embeds a selected recovery script instead of ordinary ODM."""

    entry = _entry() | {
        "odm_resource_profile": "maximum-memory",
        "odm_orthophoto_strategy": "sequential-bands",
        "odm_orthophoto_settings": {
            "pixels_per_meter": 439.7740374032467,
            "utm_north_offset": 4256337,
            "utm_east_offset": 508934,
            "a_srs": "+proj=utm +zone=10 +datum=WGS84 +units=m +no_defs +type=crs",
        },
    }
    process = build_direct_odm_job(entry, batch_id="sequential-band-recovery")["spec"][
        "template"
    ]["spec"]["containers"][0]
    script = process["args"][0]

    assert "render_band Red" in script
    assert "render_band RedEdge" in script
    assert "python3 run.py" not in script


def test_direct_odm_modules_keep_recovery_strategies_on_their_owners() -> None:
    """Keep ordinary, recovery-dispatch, strategy, and preflight ownership separate."""

    job_source = Path(direct_odm_batch_process_job.__file__).read_text(encoding="utf-8")
    process_source = Path(direct_odm_batch_process_scripts.__file__).read_text(
        encoding="utf-8"
    )
    recovery_source = Path(direct_odm_orthophoto_recovery.__file__).read_text(encoding="utf-8")
    sequential_source = Path(direct_odm_orthophoto_sequential.__file__).read_text(
        encoding="utf-8"
    )
    tiled_source = Path(direct_odm_orthophoto_tiled.__file__).read_text(encoding="utf-8")
    gdal_source = Path(direct_odm_gdal_preflight.__file__).read_text(encoding="utf-8")

    assert not hasattr(direct_odm_batch_process_job, "_MESH_TILE_SCRIPT")
    assert not hasattr(direct_odm_orthophoto_recovery, "gdal_tool_preflight")
    assert "def _direct_odm_resource_profile" not in job_source
    assert "def _standard_process_script" not in job_source
    assert "_MESH_TILE_SCRIPT" not in process_source
    assert "def build_sequential_band_recovery_script" not in process_source
    assert "def build_spatially_tiled_band_recovery_script" not in process_source
    assert "def build_recovery_process_script" in recovery_source
    assert "_MESH_TILE_SCRIPT" not in recovery_source
    assert "def build_sequential_band_recovery_script" in sequential_source
    assert "_MESH_TILE_SCRIPT" in tiled_source
    assert "def build_spatially_tiled_band_recovery_script" in tiled_source
    assert "def gdal_tool_preflight" in gdal_source


def test_batch_job_renderers_use_direct_kubernetes_support_owners() -> None:
    """Keep identity, generic Job fragments, and rclone transfers on direct owners."""

    direct_odm_process_source = Path(direct_odm_batch_process_job.__file__).read_text(
        encoding="utf-8"
    )
    direct_odm_transfer_source = Path(direct_odm_batch_transfer_jobs.__file__).read_text(
        encoding="utf-8"
    )
    fullres_cog_source = Path(fullres_cog_jobs.__file__).read_text(encoding="utf-8")
    i360_process_source = Path(i360_stitch_process_job.__file__).read_text(encoding="utf-8")
    i360_transfer_source = Path(i360_stitch_transfer_jobs.__file__).read_text(encoding="utf-8")
    identity_source = Path(kubernetes_job_identity.__file__).read_text(encoding="utf-8")
    manifest_source = Path(kubernetes_job_manifest.__file__).read_text(encoding="utf-8")
    rclone_source = Path(kubernetes_rclone_container.__file__).read_text(encoding="utf-8")

    for source in (
        direct_odm_process_source,
        direct_odm_transfer_source,
        fullres_cog_source,
        i360_process_source,
        i360_transfer_source,
    ):
        assert "def _job_manifest" not in source
        assert "def _rclone_config_script" not in source
        assert '"image": "docker.io/rclone/rclone:1.75.0"' not in source
        assert "def _resources" not in source
        assert "def _mounts" not in source
        assert "def _profile_labels" not in source
        assert "def _labels" not in source
        assert "kubernetes_job_support" not in source
    for source in (direct_odm_transfer_source, fullres_cog_source, i360_transfer_source):
        assert '"name": "rclone-config"' not in source
        assert 'volume_mounts("rclone-config"' not in source
    assert direct_odm_transfer_source.count("build_rclone_transfer_job(") == 1
    assert i360_transfer_source.count("build_rclone_transfer_job(") == 1
    for source in (direct_odm_transfer_source, i360_transfer_source):
        assert source.count("build_rclone_source_download_script(") == (
            2 if source == direct_odm_transfer_source else 1
        )
        assert "build_kubernetes_job_manifest(" not in source
        assert "--filter '- derivatives/**'" not in source
    assert "build_rclone_transfer_job(" not in fullres_cog_source
    assert "def kubernetes_stage_labels" in identity_source
    assert "def build_kubernetes_job_manifest" in manifest_source
    assert "def kubernetes_job_resources" in manifest_source
    assert "def volume_mounts" in manifest_source
    assert "def build_rclone_container" in rclone_source
    assert "def build_rclone_source_download_script" in rclone_source
    assert "def build_rclone_transfer_job" in rclone_source
    assert "def rclone_config_script" in rclone_source
    assert "def rclone_config_volume" in rclone_source
    assert kubernetes_job_identity.__all__ == [
        "bounded_kubernetes_job_name",
        "kubernetes_slug",
        "kubernetes_stage_labels",
    ]
    assert kubernetes_job_manifest.__all__ == [
        "build_kubernetes_job_manifest",
        "kubernetes_job_resources",
        "volume_mounts",
    ]
    assert kubernetes_rclone_container.__all__ == [
        "build_rclone_container",
        "build_rclone_source_download_script",
        "build_rclone_transfer_job",
        "rclone_config_script",
        "rclone_config_volume",
    ]
    assert not Path("ingestion/kubernetes_job_support.py").exists()


def test_rclone_container_owns_its_generated_configuration_storage() -> None:
    """Append canonical config storage and apply the low-resource transfer default."""

    assert kubernetes_rclone_container.rclone_config_volume() == {
        "name": "rclone-config",
        "emptyDir": {},
    }
    container = kubernetes_rclone_container.build_rclone_container(
        name="transfer",
        script="true\n",
        volume_mounts=[{"name": "workspace", "mountPath": "/workspace"}],
    )

    assert container["resources"] == {
        "requests": {
            "cpu": "1",
            "memory": "2Gi",
            "ephemeral-storage": "2Gi",
        },
        "limits": {
            "cpu": "1",
            "memory": "2Gi",
            "ephemeral-storage": "10Gi",
        },
    }
    assert container["volumeMounts"] == [
        {"name": "workspace", "mountPath": "/workspace"},
        {"name": "rclone-config", "mountPath": "/config/rclone"},
    ]


def test_rclone_source_download_script_owns_common_lifecycle_and_filters() -> None:
    """Reset, filter, and verify a source workspace through the shared shell owner."""

    script = kubernetes_rclone_container.build_rclone_source_download_script(
        source_prefix="IHV/SORTED/set one",
        workdir="/workspace/run one",
        destination_name="source files",
        include_patterns=("*.insv", "/selected source.insv"),
        required_file_pattern="*.insv",
    )

    assert script.startswith(
        "rm -rf '/workspace/run one'\nmkdir -p '/workspace/run one/source files'\n"
    )
    assert "'s3:ihv-cenic/IHV/SORTED/set one/'" in script
    assert script.count("--filter") == 6
    assert "--filter '- derivatives/**'" in script
    assert "--filter '- output/**'" in script
    assert "--filter '- **/output/**'" in script
    assert "--filter '+ *.insv'" in script
    assert "--filter '+ /selected source.insv'" in script
    assert "--filter '- *'" in script
    assert "find '/workspace/run one/source files' -type f -iname '*.insv'" in script


def test_rclone_transfer_job_owns_common_manifest_and_configuration_volume() -> None:
    """Wrap pipeline content in the shared bounded single-container transfer Job."""

    container = {"name": "transfer", "image": "example.invalid/rclone"}
    workspace_volume = {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": "transfer-workspace"},
    }
    labels = {"ihv.cenic/stage": "source-download"}
    manifest = kubernetes_rclone_container.build_rclone_transfer_job(
        name="map-transfer",
        namespace="ihv-cenic",
        labels=labels,
        container=container,
        workspace_volume=workspace_volume,
        node_selector={"kubernetes.io/hostname": "transfer-node"},
    )

    assert manifest["metadata"] == {
        "name": "map-transfer",
        "namespace": "ihv-cenic",
        "labels": labels,
    }
    assert manifest["spec"]["activeDeadlineSeconds"] == 43200
    pod_spec = manifest["spec"]["template"]["spec"]
    assert pod_spec["containers"] == [container]
    assert pod_spec["volumes"] == [
        workspace_volume,
        {"name": "rclone-config", "emptyDir": {}},
    ]
    assert pod_spec["nodeSelector"] == {"kubernetes.io/hostname": "transfer-node"}


def test_kubernetes_stage_labels_owns_optional_resource_profile() -> None:
    """Render stable labels with a profile only when a stage explicitly selects one."""

    unprofiled = kubernetes_job_identity.kubernetes_stage_labels(
        "map-direct-odm-batch", "batch 1", "dataset 1", "workspace-upload"
    )
    profiled = kubernetes_job_identity.kubernetes_stage_labels(
        "map-i360-stitch-batch",
        "batch 1",
        "dataset 1",
        "media-sdk-stitch",
        resource_profile="media-sdk",
    )

    assert unprofiled == {
        "app.kubernetes.io/name": "map-direct-odm-batch",
        "ihv.cenic/batch": "batch-1",
        "ihv.cenic/dataset": "dataset-1",
        "ihv.cenic/stage": "workspace-upload",
    }
    assert profiled == unprofiled | {
        "app.kubernetes.io/name": "map-i360-stitch-batch",
        "ihv.cenic/stage": "media-sdk-stitch",
        "ihv.cenic/resource-profile": "media-sdk",
    }


def _entry() -> dict[str, str]:
    """Return a representative approved multispectral entry."""

    return {
        "asset_class": "drone_multispectral",
        "dataset_id": "drone-multispectral-20260108-h4-dji-202601081557-002",
        "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002",
    }


def test_group_download_rejects_cross_day_sources() -> None:
    """A declared capture date cannot admit a different day's folder."""
    entry = _entry()
    entry["path_metadata"] = {"capture_date": "2026-05-27"}
    entry["source_inputs"] = [
        {
            "set_prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202605281323_002",
            "capture_date": "2026-05-27",
        }
    ]
    with pytest.raises(ValueError, match="same-day"):
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="group")


def test_odm_and_cog_preflight_activate_image_gdal() -> None:
    """Overridden container entrypoints must expose the image's native GDAL tools."""
    script = direct_odm_gdal_preflight.gdal_tool_preflight()
    assert 'export PATH="/code/SuperBuild/install/bin:$PATH"' in script
    assert (
        'export LD_LIBRARY_PATH="/code/SuperBuild/install/lib:${LD_LIBRARY_PATH:-}"' in script
    )
    assert script.index("export PATH=") < script.index("command -v")


def test_group_download_preserves_unique_names_and_rejects_collision(tmp_path: Path) -> None:
    """Two source folders cannot silently overwrite a same-named image."""
    import os
    import subprocess

    executable = tmp_path / "rclone"
    executable.write_text('#!/bin/sh\nmkdir -p "$3"\nprintf image > "$3/same.jpg"\n')
    executable.chmod(0o755)
    entry = _entry()
    entry["path_metadata"] = {"capture_date": "2026-05-27"}
    entry["source_inputs"] = [
        {
            "set_prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202605271323_002",
            "capture_date": "2026-05-27",
        },
        {
            "set_prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202605271338_003",
            "capture_date": "2026-05-27",
        },
    ]
    script = direct_odm_transfer_jobs_script = (
        direct_odm_batch_transfer_jobs._group_download_script(entry, str(tmp_path / "work"))
    )
    script = script.replace("/config/rclone", str(tmp_path / "config"))
    result = subprocess.run(
        ["sh", "-c", script],
        env={
            **os.environ,
            "PATH": str(tmp_path) + ":" + os.environ["PATH"],
            "AWS_S3_ENDPOINT": "https://example.invalid",
        },
        capture_output=True,
    )
    assert result.returncode != 0, direct_odm_transfer_jobs_script
    assert (tmp_path / "work/images/same.jpg").read_text() == "image"


def test_group_download_restarts_after_later_member_failure(tmp_path: Path) -> None:
    """A partial staging attempt cannot poison a later successful retry."""
    import os
    import subprocess

    executable = tmp_path / "rclone"
    marker = tmp_path / "failed-once"
    executable.write_text(
        "#!/bin/sh\n"
        'case "$2" in *1338*) if [ ! -e "$FAIL_MARKER" ]; then '
        'touch "$FAIL_MARKER"; exit 1; fi;; esac\n'
        'mkdir -p "$3"\nprintf image > "$3/$(basename "$2").jpg"\n'
    )
    executable.chmod(0o755)
    entry = _entry()
    entry["path_metadata"] = {"capture_date": "2026-05-27"}
    entry["source_inputs"] = [
        {
            "set_prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202605271323_002",
            "capture_date": "2026-05-27",
        },
        {
            "set_prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202605271338_003",
            "capture_date": "2026-05-27",
        },
    ]
    script = direct_odm_batch_transfer_jobs._group_download_script(
        entry, str(tmp_path / "work")
    )
    script = script.replace("/config/rclone", str(tmp_path / "config"))
    env = {
        **os.environ,
        "PATH": str(tmp_path) + ":" + os.environ["PATH"],
        "AWS_S3_ENDPOINT": "https://example.invalid",
        "FAIL_MARKER": str(marker),
    }
    first = subprocess.run(["sh", "-c", script], env=env, capture_output=True)
    assert first.returncode != 0
    assert len(list((tmp_path / "work/images").glob("*.jpg"))) == 1
    second = subprocess.run(["sh", "-c", script], env=env, capture_output=True)
    assert second.returncode == 0, second.stderr
    assert len(list((tmp_path / "work/images").glob("*.jpg"))) == 2
    assert not list((tmp_path / "work").glob("member-*"))


def test_root_group_download_excludes_nested_other_date_without_deleting_source(
    tmp_path: Path,
) -> None:
    """Real rclone stages native roots and leaves nested source files intact."""

    import os
    import shutil
    import subprocess

    if shutil.which("rclone") is None:
        pytest.skip("rclone is required to check the production depth option")
    members = [
        ("DJI_202605271323_002", "first.jpg", "2026-05-28/foreign.jpg"),
        ("DJI_202605271338_003", "second.TIF", "2026-05-28/foreign.TIF"),
    ]
    entry = _entry() | {
        "file_count": 2,
        "source_image_scope": "root_native_only",
        "path_metadata": {"capture_date": "2026-05-27"},
        "source_inputs": [
            {
                "set_prefix": f"IHV_UPLOAD/_unsorted/M3M/{name}",
                "capture_date": "2026-05-27",
            }
            for name, _, _ in members
        ],
    }
    job = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="root")
    script = job["spec"]["template"]["spec"]["containers"][0]["args"][0]
    assert script.count("rclone copy --max-depth 1") == 2
    workdir = tmp_path / "work"
    script = script.replace(
        "/workspace/odm-drone-multispectral-20260108-h4-dji-202601081557-002",
        str(workdir),
    ).replace("/config/rclone", str(tmp_path / "config"))
    for name, native, nested in members:
        source = tmp_path / name
        (source / nested).parent.mkdir(parents=True, exist_ok=True)
        (source / native).write_text("native")
        (source / nested).write_text("other date")
        script = script.replace(f"s3:ihv-cenic/IHV_UPLOAD/_unsorted/M3M/{name}/", str(source))
    result = subprocess.run(
        ["sh", "-c", script],
        env={**os.environ, "AWS_S3_ENDPOINT": "https://example.invalid"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert sorted(path.name for path in (workdir / "images").iterdir()) == [
        "first.jpg",
        "second.TIF",
    ]
    for name, _, nested in members:
        assert (tmp_path / name / nested).read_text() == "other date"


@pytest.mark.parametrize("asset_class", ["drone_rgb_image", "drone_multispectral"])
@pytest.mark.parametrize("local_workspace", [False, True])
def test_quality_processing_preserves_dense_geometry_and_sensor_options(
    asset_class: str,
    local_workspace: bool,
) -> None:
    """Production mosaics retain dense geometry and sensor-specific calibration."""
    import shlex
    from ingestion.direct_odm_local_job import build_local_odm_job

    entry = _entry() | {"asset_class": asset_class}
    builder = build_local_odm_job if local_workspace else build_direct_odm_job
    job = builder(entry, batch_id="quality-policy")
    pod = job["spec"]["template"]["spec"]
    process = pod["initContainers"][1] if local_workspace else pod["containers"][0]
    script = process["args"][0]
    if local_workspace:
        wrapper_args = shlex.split(script)
        script = wrapper_args[wrapper_args.index("/bin/bash") + 2]
    command = script[script.index("python3 run.py ") :]
    args = shlex.split(command.replace("\\\n", " "))
    assert args[args.index("--feature-quality") + 1] == "high"
    assert args[args.index("--pc-quality") + 1] == "high"
    assert args[args.index("--orthophoto-compression") + 1] == "DEFLATE"
    assert "--fast-orthophoto" not in args
    assert "--skip-3dmodel" in args
    assert "--use-3dmesh" not in args
    assert "--ignore-gsd" not in args
    assert "--skip-report" not in args
    assert job["spec"]["activeDeadlineSeconds"] == (216000 if local_workspace else 172800)
    if asset_class == "drone_multispectral":
        assert args[args.index("--radiometric-calibration") + 1] == "camera"
        assert args[args.index("--primary-band") + 1] == "auto"
    else:
        assert "--radiometric-calibration" not in args
        assert "--primary-band" not in args
