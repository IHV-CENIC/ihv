"""Check shared Kubernetes identity, Job manifests, and rclone lifecycle owners."""

from __future__ import annotations

from pathlib import Path
from ingestion.odm.direct import batch_process_job
from ingestion.odm.direct import batch_transfer_jobs
from ingestion.odm.direct import fullres_cog_jobs
import ingestion.media.i360_stitch_process_job as i360_stitch_process_job
import ingestion.media.i360_stitch_transfer_jobs as i360_stitch_transfer_jobs
import ingestion.kubernetes.kubernetes_job_identity as kubernetes_job_identity
import ingestion.kubernetes.kubernetes_job_manifest as kubernetes_job_manifest
import ingestion.kubernetes.kubernetes_rclone_container as kubernetes_rclone_container
from tests.support.k8s_manifest_support import pod_spec_of


def test_batch_job_renderers_use_direct_kubernetes_support_owners() -> None:
    """Keep identity, generic Job fragments, and rclone transfers on direct owners."""

    direct_odm_process_source = Path(batch_process_job.__file__).read_text(encoding="utf-8")
    direct_odm_transfer_source = Path(batch_transfer_jobs.__file__).read_text(encoding="utf-8")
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
        "RCLONE_PROGRESS_OPTIONS",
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
    pod_spec = pod_spec_of(manifest)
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


def test_gpu_resource_name_uses_the_requested_product_on_both_sides() -> None:
    """A product GPU request must not silently reserve the generic GPU resource."""
    requirements = kubernetes_job_manifest.kubernetes_job_resources(
        cpu="4",
        memory="16Gi",
        ephemeral_request="6Gi",
        ephemeral_limit="6Gi",
        gpu="1",
        gpu_resource="nvidia.com/rtx8000",
    )
    assert requirements == {
        "requests": {
            "cpu": "4",
            "memory": "16Gi",
            "ephemeral-storage": "6Gi",
            "nvidia.com/rtx8000": "1",
        },
        "limits": {
            "cpu": "4",
            "memory": "16Gi",
            "ephemeral-storage": "6Gi",
            "nvidia.com/rtx8000": "1",
        },
    }


def test_gpu_resource_name_preserves_the_existing_default_and_cpu_jobs() -> None:
    """Existing callers retain their exact resource values and CPU-only behavior."""
    values = {
        "cpu": "1",
        "memory": "2Gi",
        "ephemeral_request": "1Gi",
        "ephemeral_limit": "2Gi",
    }
    assert kubernetes_job_manifest.kubernetes_job_resources(**values, gpu="1") == (
        kubernetes_job_manifest.kubernetes_job_resources(
            **values, gpu="1", gpu_resource="nvidia.com/gpu"
        )
    )
    cpu = kubernetes_job_manifest.kubernetes_job_resources(
        **values, gpu_resource="nvidia.com/h100"
    )
    assert all(not any(k.startswith("nvidia.com/") for k in v) for v in cpu.values())


def test_job_manifest_separates_the_scheduling_wait_from_the_run() -> None:
    """Bound the run from Pod start, and cap the Job at the wait plus the run."""

    common = {
        "name": "stage",
        "namespace": "ihv-cenic",
        "labels": {"app": "stage"},
        "active_deadline_seconds": 600,
        "containers": [{"name": "main", "image": "example"}],
        "volumes": [],
    }
    build = kubernetes_job_manifest.build_kubernetes_job_manifest
    plain = build(**common)
    assert plain["spec"]["activeDeadlineSeconds"] == 600
    assert "activeDeadlineSeconds" not in pod_spec_of(plain)
    split = build(**common, scheduling_wait_seconds=1800)
    assert split["spec"]["activeDeadlineSeconds"] == 2400
    assert pod_spec_of(split)["activeDeadlineSeconds"] == 600
    assert build(**common, scheduling_wait_seconds=0)["spec"]["activeDeadlineSeconds"] == 600
    for invalid in (-1, True, 1.5):
        try:
            build(**common, scheduling_wait_seconds=invalid)
        except ValueError:
            continue
        raise AssertionError(f"accepted scheduling wait {invalid!r}")
