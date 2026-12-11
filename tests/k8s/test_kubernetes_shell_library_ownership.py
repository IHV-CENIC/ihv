"""Guard manifest-rendering and Job-lifecycle ownership in the shared shell libraries."""

from __future__ import annotations

from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
SPLAT_SCRIPTS = REPO_ROOT / "splat" / "scripts"
MANIFEST_RENDERING = REPO_ROOT / "k8s" / "jobs" / "manifest_rendering.sh"
KUBERNETES_MANIFEST_JOBS = REPO_ROOT / "k8s" / "jobs" / "kubernetes_manifest_jobs.sh"
SHARED_KUBERNETES_LIBRARIES = (
    "k8s/runtime/kubectl_runtime.sh",
    "k8s/runtime/kubernetes_secret_sync.sh",
    "k8s/jobs/manifest_rendering.sh",
    "k8s/jobs/kubernetes_manifest_jobs.sh",
)


@pytest.mark.parametrize("relative_path", SHARED_KUBERNETES_LIBRARIES)
def test_shared_kubernetes_libraries_do_not_reach_into_splat(relative_path: str) -> None:
    """Name no ``splat/`` path or ``SPLAT_`` variable, and keep no copy in splat/scripts."""

    source = REPO_ROOT.joinpath(relative_path).read_text(encoding="utf-8")
    assert "splat/" not in source
    assert "SPLAT_" not in source
    assert not (SPLAT_SCRIPTS / Path(relative_path).name).exists()


def test_manifest_helpers_have_disjoint_rendering_and_cluster_ownership() -> None:
    """Keep text rendering separate from cluster mutation and retire the mixed owner."""

    rendering_source = MANIFEST_RENDERING.read_text(encoding="utf-8")
    kubernetes_source = KUBERNETES_MANIFEST_JOBS.read_text(encoding="utf-8")
    rendering_functions = (
        "render_placeholder_template",
        "render_kaniko_job_template",
    )
    kubernetes_functions = (
        "wait_for_k8s_job_completion",
        "apply_staged_k8s_manifest",
        "apply_rendered_k8s_manifest",
        "apply_file_configmap",
        "create_rendered_k8s_manifest",
        "delete_k8s_job_if_present",
        "run_staged_k8s_job",
        "run_rendered_k8s_job",
    )

    for function_name in rendering_functions:
        assert f"\n{function_name}() {{" in rendering_source
        assert f"\n{function_name}() {{" not in kubernetes_source
    for function_name in kubernetes_functions:
        assert f"\n{function_name}() {{" in kubernetes_source
        assert f"\n{function_name}() {{" not in rendering_source
    assert not (SPLAT_SCRIPTS / "common_manifest_jobs.sh").exists()


def test_manifest_consumers_source_only_the_direct_owners_they_need() -> None:
    """Keep render-only builders off the cluster-mutation owner."""

    render_only_consumers = (
        "k8s/images/build_support_image_in_k8s.sh",
        "ingestion/sorter/scripts/sort_unsorted_common.sh",
        "ingestion/dagster/build_dagster_image_in_k8s.sh",
        "k8s/images/build_runtime_image_in_k8s.sh",
        "map/scripts/build_frontend_image_in_k8s.sh",
        "map/scripts/build_i360_media_sdk_image_in_k8s.sh",
        "splat/images/build_images_in_k8s.sh",
    )
    lifecycle_consumers = (
        "k8s/images/push_image_from_pod.sh",
        "splat/scripts/expose_nerfstudio_viewer.sh",
        "splat/scripts/submit_nerfstudio_job.sh",
        "splat/scripts/submit_nerfstudio_viewer_job.sh",
        "splat/scripts/submit_scene.sh",
        "k8s/images/upload_buildctx_from_archive.sh",
        "storage/scripts/common.sh",
    )

    for relative_path in render_only_consumers:
        source = REPO_ROOT.joinpath(relative_path).read_text(encoding="utf-8")
        assert "manifest_rendering.sh" in source
        assert "kubernetes_manifest_jobs.sh" not in source
        assert "common_manifest_jobs.sh" not in source
    for relative_path in lifecycle_consumers:
        source = REPO_ROOT.joinpath(relative_path).read_text(encoding="utf-8")
        assert "manifest_rendering.sh" in source
        assert "kubernetes_manifest_jobs.sh" in source
        assert "common_manifest_jobs.sh" not in source


def test_shared_build_template_consumers_source_the_runtime_image_owner() -> None:
    """Provide shared runtime images whenever an image-build template is rendered."""

    for relative_path in (
        "k8s/images/build_support_image_in_k8s.sh",
        "k8s/images/build_runtime_image_in_k8s.sh",
        "ingestion/dagster/build_dagster_image_in_k8s.sh",
        "map/scripts/build_frontend_image_in_k8s.sh",
        "map/scripts/build_i360_media_sdk_image_in_k8s.sh",
        "k8s/images/push_image_from_pod.sh",
        "splat/images/build_images_in_k8s.sh",
        "yolo/scripts/build_cvat_runtime_image_in_k8s.sh",
    ):
        source = REPO_ROOT.joinpath(relative_path).read_text(encoding="utf-8")
        assert "k8s_runtime_images.sh" in source


def test_archive_publisher_image_is_owned_outside_splat_rendering() -> None:
    """Keep the cross-repository publisher pin in the shared runtime-image owner."""

    runtime_images = (REPO_ROOT / "k8s/images/k8s_runtime_images.sh").read_text(
        encoding="utf-8"
    )
    rendering_source = MANIFEST_RENDERING.read_text(encoding="utf-8")

    assert "image_archive_publisher_default_image()" in runtime_images
    assert "image_archive_publisher_default_image()" not in rendering_source
