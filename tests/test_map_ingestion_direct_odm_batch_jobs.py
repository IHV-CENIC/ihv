"""Tests for direct ODM batch Kubernetes Job rendering."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from map.ingestion.direct_odm_batch_jobs import (
    DIRECT_ODM_PROCESS_IMAGE,
    DIRECT_ODM_JOB_NAMESPACE,
    DIRECT_ODM_SCRATCH_CLAIM,
    build_direct_odm_download_job,
    build_direct_odm_job,
    build_direct_odm_workspace_upload_job,
    build_fullres_cog_job,
    direct_odm_download_job_name,
    direct_odm_job_name,
    direct_odm_workspace_upload_job_name,
    fullres_cog_job_name,
)
import map.ingestion.direct_odm_batch_jobs as direct_odm_batch_jobs
import map.ingestion.i360_stitch_jobs as i360_stitch_jobs
import map.ingestion.kubernetes_job_support as kubernetes_job_support
from map.ingestion.direct_odm_batch_process_scripts import _MESH_TILE_SCRIPT


def test_batch_jobs_preserve_full_resolution_resources_and_paths() -> None:
    """The rendered direct and COG Jobs keep the proven CPU production profile."""

    entry = _entry()
    direct = build_direct_odm_job(entry, batch_id="20260717-45-image-sets")
    download = build_direct_odm_download_job(entry, batch_id="20260717-45-image-sets")
    workspace_upload = build_direct_odm_workspace_upload_job(
        entry, batch_id="20260717-45-image-sets"
    )
    cog = build_fullres_cog_job(entry, _product(), batch_id="20260717-45-image-sets")

    process = direct["spec"]["template"]["spec"]["containers"][0]
    downloader = download["spec"]["template"]["spec"]["containers"][0]
    upload = workspace_upload["spec"]["template"]["spec"]["containers"][0]
    assert process["resources"]["requests"] == {
        "cpu": "32",
        "memory": "160Gi",
        "ephemeral-storage": "100Gi",
    }
    assert "nvidia.com/gpu" not in process["resources"]["limits"]
    assert "nvidia.com/gpu" not in process["resources"]["requests"]
    assert process["image"] == DIRECT_ODM_PROCESS_IMAGE
    pod_spec = direct["spec"]["template"]["spec"]
    assert direct["metadata"]["namespace"] == DIRECT_ODM_JOB_NAMESPACE
    assert download["metadata"]["namespace"] == DIRECT_ODM_JOB_NAMESPACE
    assert workspace_upload["metadata"]["namespace"] == DIRECT_ODM_JOB_NAMESPACE
    assert cog["metadata"]["namespace"] == DIRECT_ODM_JOB_NAMESPACE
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
    source_uri = "s3:ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/"
    download_script = downloader["args"][0]
    assert source_uri in download_script
    assert "\n+  --config" not in download_script
    assert "\n  --config /config/rclone/rclone.conf" in download_script
    assert "\n+  --orthophoto" not in process["args"][0]
    assert cog["metadata"]["name"] == fullres_cog_job_name(entry["dataset_id"])
    assert (
        "IHV/PUBLISHED/COG/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002"
        in (cog["spec"]["template"]["spec"]["containers"][0]["args"][0])
    )
    cog_pod_spec = cog["spec"]["template"]["spec"]
    assert [container["name"] for container in cog_pod_spec["initContainers"]] == [
        "download",
        "cog",
    ]
    assert [container["name"] for container in cog_pod_spec["containers"]] == ["upload"]
    cog_worker = cog_pod_spec["initContainers"][1]
    assert cog_worker["env"] == [{"name": "GDAL_CACHEMAX", "value": "8192"}]
    assert cog_worker["resources"]["requests"]["memory"] == "64Gi"
    assert "NUM_THREADS=8" in cog_worker["args"][0]
    assert ".cog-status" not in cog_worker["args"][0]
    assert ".cog-status" not in cog_pod_spec["containers"][0]["args"][0]
    for container in (
        *download["spec"]["template"]["spec"]["containers"],
        *direct["spec"]["template"]["spec"]["containers"],
        *cog["spec"]["template"]["spec"]["initContainers"],
        *cog["spec"]["template"]["spec"]["containers"],
    ):
        assert "\n+  " not in container["args"][0]


def test_batch_job_names_are_stable_kubernetes_names() -> None:
    """Dataset-derived names remain bounded and distinct across job stages."""

    dataset_id = "drone-multispectral-20260108-h4-dji-202601081557-002"
    direct = direct_odm_job_name(dataset_id)
    download = direct_odm_download_job_name(dataset_id)
    workspace_upload = direct_odm_workspace_upload_job_name(dataset_id)
    cog = fullres_cog_job_name(dataset_id)

    assert len(direct) <= 63
    assert len(download) <= 63
    assert len(workspace_upload) <= 63
    assert len(cog) <= 63
    assert direct != cog
    assert direct != download
    assert direct != workspace_upload
    assert workspace_upload != cog


def test_direct_odm_resources_scale_only_for_complete_small_source_inventories() -> None:
    """Both count and bytes must fit a tier before the processor reservation shrinks."""

    cases = (
        (512, 8 * 1024**3, "compact", "8", "48Gi", "1", "4096"),
        (1200, 16 * 1024**3, "balanced", "16", "96Gi", "2", "8192"),
        (1201, 16 * 1024**3, "full", "32", "160Gi", "2", "16384"),
        (512, 16 * 1024**3 + 1, "full", "32", "160Gi", "2", "16384"),
    )
    for file_count, total_size, profile, cpu, memory, download_cpu, cache_max_mib in cases:
        entry = _entry() | {"file_count": file_count, "total_size": total_size}
        direct = build_direct_odm_job(entry, batch_id="capacity-test")
        download = build_direct_odm_download_job(entry, batch_id="capacity-test")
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


def test_direct_odm_sequential_band_recovery_avoids_four_band_renderer_memory() -> None:
    """Measured aligned mesh bounds can preserve resolution without a four-band renderer."""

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

    assert script.count("/code/SuperBuild/install/bin/odm_orthophoto") == 1
    assert "render_band Red" in script
    assert "render_band Green" in script
    assert "render_band NIR" in script
    assert "render_band RedEdge" in script
    assert "gdalbuildvrt -separate" in script
    assert "for tool in gdalbuildvrt gdal_translate gdalinfo" in script
    assert "gdal_translate -of GTiff" in script
    assert "python3 run.py" not in script


def test_direct_odm_spatially_tiled_band_recovery_preserves_odm_mesh_layout(tmp_path) -> None:
    """A tile retains the source face sequence but collapses nonlocal faces to its anchor."""

    source = tmp_path / "source.obj"
    source.write_text(
        "\n".join(
            (
                "mtllib source.mtl",
                "v 0 0 0",
                "v 1 0 0",
                "v 0 1 0",
                "v 3 0 0",
                "v 4 0 0",
                "v 3 1 0",
                "v 0 3 0",
                "v 1 3 0",
                "v 0 4 0",
                "v 3 3 0",
                "v 4 3 0",
                "v 3 4 0",
                "usemtl material0000",
                "f 1 2 3",
                "f 4 5 6",
                "f 7 8 9",
                "f 10 11 12",
            )
        )
        + "\n"
    )
    (tmp_path / "source.mtl").write_text("newmtl material0000\n")
    tiles = tmp_path / "tiles"

    subprocess.run(
        [sys.executable, "-c", _MESH_TILE_SCRIPT, str(source), str(tiles), "2", "2"],
        check=True,
    )

    rendered_tiles = sorted(tiles.glob("*.obj"))
    assert len(rendered_tiles) == 4
    material_reference = "mtllib " + str((tmp_path / "source.mtl").resolve())
    assert all(material_reference in path.read_text() for path in rendered_tiles)
    for path in rendered_tiles:
        lines = path.read_text().splitlines()
        faces = [line.split()[1:] for line in lines if line.startswith("f ")]
        assert len(faces) == 4
        assert sum(len(set(face)) == 3 for face in faces) == 1


def test_direct_odm_spatially_tiled_recovery_renders_tiles_before_bands() -> None:
    """The renderer bounds each band before streaming the canonical four-band TIFF."""

    entry = _entry() | {
        "odm_resource_profile": "maximum-memory",
        "odm_orthophoto_strategy": "spatially-tiled-bands",
        "odm_orthophoto_settings": {
            "pixels_per_meter": 439.7740374032467,
            "utm_north_offset": 4256337,
            "utm_east_offset": 508934,
            "a_srs": "+proj=utm +zone=10 +datum=WGS84 +units=m +no_defs +type=crs",
            "tile_columns": 2,
            "tile_rows": 2,
        },
    }
    script = build_direct_odm_job(entry, batch_id="spatial-tile-recovery")["spec"]["template"][
        "spec"
    ]["containers"][0]["args"][0]

    assert "odm_mesh_tiles.py" in script
    assert "render_band_tiles Red red" in script
    assert "render_band_tiles RedEdge rededge" in script
    assert 'ln -s "$texture"' in script
    assert 'gdalbuildvrt "$output_dir' not in script
    assert "gdalbuildvrt -separate" in script
    assert "for tool in gdalbuildvrt gdal_translate gdalinfo" in script
    assert "python3 run.py" not in script


def test_direct_odm_job_module_keeps_profiles_and_processor_scripts_on_their_owners() -> None:
    """Keep profile selection and processor-script generation out of manifest rendering."""

    source = Path(direct_odm_batch_jobs.__file__).read_text(encoding="utf-8")

    assert not hasattr(direct_odm_batch_jobs, "_MESH_TILE_SCRIPT")
    assert "def _direct_odm_resource_profile" not in source
    assert "def _standard_process_script" not in source


def test_batch_job_renderers_keep_common_kubernetes_primitives_on_their_owner() -> None:
    """Keep common Kubernetes fragments and optional profile labels on their owner."""

    direct_odm_source = Path(direct_odm_batch_jobs.__file__).read_text(encoding="utf-8")
    i360_source = Path(i360_stitch_jobs.__file__).read_text(encoding="utf-8")
    support_source = Path(kubernetes_job_support.__file__).read_text(encoding="utf-8")

    for source in (direct_odm_source, i360_source):
        assert "def _job_manifest" not in source
        assert "def _rclone_config_script" not in source
        assert '"image": "docker.io/rclone/rclone:1"' not in source
        assert "def _resources" not in source
        assert "def _mounts" not in source
        assert "def _profile_labels" not in source
        assert "def _labels" not in source
    assert "def build_kubernetes_job_manifest" in support_source
    assert "def build_rclone_container" in support_source
    assert "def rclone_config_script" in support_source
    assert "def kubernetes_job_resources" in support_source
    assert "def kubernetes_stage_labels" in support_source
    assert "def volume_mounts" in support_source
    assert "build_rclone_container" in kubernetes_job_support.__all__


def test_kubernetes_stage_labels_owns_optional_resource_profile() -> None:
    """Render stable labels with a profile only when a stage explicitly selects one."""

    unprofiled = kubernetes_job_support.kubernetes_stage_labels(
        "map-direct-odm-batch", "batch 1", "dataset 1", "workspace-upload"
    )
    profiled = kubernetes_job_support.kubernetes_stage_labels(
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


def _product() -> dict[str, str]:
    """Return the corresponding planned direct and published output locations."""

    return {
        "odm_orthophoto_uri": (
            "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/"
            "DJI_202601081557_002/derivatives/odm/odm_orthophoto/odm_orthophoto.tif"
        ),
        "storage_uri": (
            "s3://ihv-cenic/IHV/PUBLISHED/COG/BLOCKS/H4/2026-01-08/m3m/"
            "DJI_202601081557_002/odm_orthophoto.cog.tif"
        ),
    }
