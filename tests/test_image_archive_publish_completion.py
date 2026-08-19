"""Regression coverage for the shared in-cluster image-publisher boundary."""

from __future__ import annotations

from pathlib import Path


PUBLISH_TEMPLATES = (
    (Path("splat/k8s/jobs/build-train-image.job.yaml"), "/workspace/image.tar", "60m"),
    (Path("splat/k8s/jobs/build-colmap-image.job.yaml"), "/workspace/image.tar", "60m"),
    (
        Path("splat/k8s/jobs/push-image-from-pod.job.yaml"),
        "/workspace/image.tar",
        "30m",
    ),
    (Path("mcp/k8s/build-mcp-image.buildkit.job.yaml"), "/image-tar/image.tar", "60m"),
    (Path("notebooks/k8s/build-yolo-jupyterhub.job.yaml"), "/workspace/image.tar", "30m"),
    (Path("notebooks/k8s/build-sam3-jupyterhub.job.yaml"), "/workspace/image.tar", "60m"),
    (
        Path("notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml"),
        "/workspace/image.tar",
        "30m",
    ),
)


def test_publish_templates_delegate_to_the_shared_publisher() -> None:
    """Keep every archive push on the immutable repo-owned publisher contract."""

    for template_path, archive_path, attempt_timeout in PUBLISH_TEMPLATES:
        template = template_path.read_text(encoding="utf-8")

        if template_path.name == "build-train-image.job.yaml":
            assert "--reproducible" in template
        assert "name: image-publish" in template
        assert (
            "__IMAGE_ARCHIVE_PUBLISHER_IMAGE__" in template
            or "ihv-image-archive-publisher@sha256:" in template
        )
        assert 'command: ["/usr/local/bin/publish-image-archive"]' in template
        assert f"value: {archive_path}" in template
        assert "name: DESTINATION_IMAGE" in template
        assert "name: REGISTRY_AUTH_FILE" in template
        assert f"value: {attempt_timeout}" in template
        assert "name: IMAGE_PUBLISH_PARALLEL_COPIES" in template
        assert "skopeo copy" not in template


def test_publisher_owns_the_bounded_skopeo_completion_contract() -> None:
    """Keep retries, reusable digests, and terminal success logging in one module."""

    publisher = Path("scripts/k8s/publish_image_archive.sh").read_text(encoding="utf-8")

    assert "skopeo copy \\" in publisher
    assert '--dest-authfile="${REGISTRY_AUTH_FILE}"' in publisher
    assert "--dest-precompute-digests" in publisher
    assert '--image-parallel-copies="${IMAGE_PUBLISH_PARALLEL_COPIES}"' in publisher
    assert '--retry-times="${IMAGE_PUBLISH_RETRY_TIMES}"' in publisher
    assert '"${IMAGE_PUBLISH_ATTEMPT_TIMEOUT}"' in publisher
    assert "Retrying image publication with reusable digests" in publisher
    assert 'echo "OK: image publication complete:' in publisher
    assert publisher.index("skopeo copy") < publisher.index(
        'echo "OK: image publication complete:'
    )


def test_cuda_image_publishers_have_cpu_for_layer_recompression() -> None:
    """Keep large CUDA archive publishers off the obsolete 200m CPU profile."""

    for template_path in (
        Path("splat/k8s/jobs/build-train-image.job.yaml"),
        Path("splat/k8s/jobs/build-colmap-image.job.yaml"),
    ):
        publisher = template_path.read_text(encoding="utf-8").split(
            "- name: image-publish", maxsplit=1
        )[1]

        assert 'cpu: "2"' in publisher
        assert 'cpu: "200m"' not in publisher


def test_splat_train_builder_has_memory_for_cuda_layer_snapshots() -> None:
    """Keep Kaniko above the observed OOM boundary for the CUDA trainer base."""

    template = Path("splat/k8s/jobs/build-train-image.job.yaml").read_text(encoding="utf-8")
    builder = template.split("- name: kaniko-build", maxsplit=1)[1].split(
        "      containers:", maxsplit=1
    )[0]

    assert builder.count('memory: "48Gi"') == 2
    assert 'memory: "32Gi"' not in builder
