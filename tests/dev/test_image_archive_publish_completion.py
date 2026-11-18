"""Regression coverage for the shared in-cluster image-publisher boundary."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess


PUBLISH_TEMPLATES = (
    (Path("splat/k8s/jobs/build-train-image.job.yaml"), "/workspace/image.tar", "2h"),
    (Path("splat/k8s/jobs/build-colmap-image.job.yaml"), "/workspace/image.tar", "2h"),
    (
        Path("splat/k8s/jobs/push-image-from-pod.job.yaml"),
        "/workspace/image.tar",
        "30m",
    ),
    (Path("k8s/jobs/build-support-image.job.yaml"), "/image-tar/image.tar", "2h"),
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
        timeout_template = (
            _render_build_template(template_path)
            if "__IMAGE_BUILD_PUBLISH_TIMEOUT__" in template
            else template
        )
        assert f"value: {attempt_timeout}" in timeout_template
        assert "name: IMAGE_PUBLISH_PARALLEL_COPIES" in template
        assert "skopeo copy" not in template


def test_publisher_owns_bounded_direct_and_chunked_completion() -> None:
    """Keep direct and large-archive publication behind one bounded owner."""

    publisher = Path("k8s/images/publish_image_archive.sh").read_text(encoding="utf-8")

    assert 'IMAGE_PUBLISH_CHUNK_THRESHOLD_BYTES="${' in publisher
    assert "directory_publisher=/usr/local/bin/publish-image-directory-chunks" in publisher
    assert '"dir:${image_directory}"' in publisher
    assert "Retrying chunked image publication with reusable blobs" in publisher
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


def test_chunked_publisher_uses_distribution_resumable_uploads() -> None:
    """Keep large blobs below registry request-duration ceilings."""
    chunked_publisher = Path("k8s/images/publish_image_directory_chunks.sh").read_text(
        encoding="utf-8"
    )
    publisher_dockerfile = Path("k8s/images/Dockerfile.image-archive-publisher").read_text(
        encoding="utf-8"
    )
    mcp_builder = Path("k8s/images/build_support_image_in_k8s.sh").read_text(encoding="utf-8")

    assert 'IMAGE_PUBLISH_CHUNK_SIZE_BYTES="${' in chunked_publisher
    assert 'IMAGE_PUBLISH_REQUEST_TIMEOUT="${IMAGE_PUBLISH_REQUEST_TIMEOUT:-600}"' in (
        chunked_publisher
    )
    assert "require_positive_integer IMAGE_PUBLISH_REQUEST_TIMEOUT" in chunked_publisher
    assert '-H "Content-Range: ${offset}-${end}"' in chunked_publisher
    assert "blobs/uploads/" in chunked_publisher
    assert '[ "${code}" = 200 ] || [ "${code}" = 307 ]' in chunked_publisher
    assert "Blob existence check was inconclusive" in chunked_publisher
    assert '[ -n "${code}" ] && [ "${code}" != 404 ]' in chunked_publisher
    assert 'REGISTRY_TOKEN_REFRESH_SECONDS="${' in chunked_publisher
    assert "ensure_registry_token" in chunked_publisher
    assert chunked_publisher.count("get_registry_token") == 2
    assert '--max-time "${IMAGE_PUBLISH_REQUEST_TIMEOUT}"' in chunked_publisher
    assert "--retry 5 --retry-all-errors --retry-delay 2 --get" in chunked_publisher
    assert "query_separator='&'" in chunked_publisher
    assert "jq -r '.config.digest, .layers[].digest'" in chunked_publisher
    assert "publish-image-directory-chunks" in publisher_dockerfile
    assert "dnf install --assumeyes jq-1.8.1-3.fc43" in publisher_dockerfile
    assert "publish_image_directory_chunks.sh" in mcp_builder


def _render_build_template(path: Path) -> str:
    """Resolve canonical resource defaults before checking native pressure guards."""
    root = Path(__file__).resolve().parents[2]
    return subprocess.check_output(
        [
            "bash",
            "-c",
            'source "$1/splat/scripts/manifest_rendering.sh"\n'
            'render_kaniko_job_template "$2" guard result:tag Dockerfile',
            "render",
            str(root),
            str(root / path),
        ],
        env={k: v for k, v in os.environ.items() if not k.startswith("IMAGE_BUILD_")},
        text=True,
        timeout=10,
    )


def test_cuda_image_publishers_have_cpu_for_layer_recompression() -> None:
    """Keep large CUDA archive publishers off the obsolete 200m CPU profile."""

    for template_path in (
        Path("splat/k8s/jobs/build-train-image.job.yaml"),
        Path("splat/k8s/jobs/build-colmap-image.job.yaml"),
    ):
        publisher = _render_build_template(template_path).split(
            "- name: image-publish", maxsplit=1
        )[1]

        assert 'cpu: "2"' in publisher
        assert 'cpu: "200m"' not in publisher


def test_splat_train_builder_has_memory_for_cuda_layer_snapshots() -> None:
    """Keep Kaniko above the observed OOM boundary for the CUDA trainer base."""

    template = _render_build_template(Path("splat/k8s/jobs/build-train-image.job.yaml"))
    builder = template.split("- name: kaniko-build", maxsplit=1)[1].split(
        "      containers:", maxsplit=1
    )[0]

    assert builder.count('memory: "48Gi"') == 2
    assert 'memory: "32Gi"' not in builder


def test_mcp_builder_uses_kaniko_without_rootless_user_namespaces() -> None:
    """Keep MCP builds independent of nodes' rootless-user-namespace configuration."""

    template = Path("k8s/jobs/build-support-image.job.yaml").read_text(encoding="utf-8")
    build_script = Path("k8s/images/build_support_image_in_k8s.sh").read_text(encoding="utf-8")

    assert "name: kaniko-build" in template
    assert "__KANIKO_IMAGE__" in template
    assert "--no-push" in template
    assert "--tarPath=/image-tar/image.tar" in template
    assert "--reproducible" in template
    assert "build" + "kit" not in template.lower()
    assert "moby/" + "build" + "kit" not in build_script
    assert 'source "${root}/k8s/images/k8s_runtime_images.sh"' in build_script
    runtime_images = Path("k8s/images/k8s_runtime_images.sh").read_text(encoding="utf-8")
    assert "gcr.io/kaniko-project/executor:v1.24.0-slim" in runtime_images
