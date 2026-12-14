"""Regression coverage for direct Kaniko pushes and the shared image-publisher relay."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess


BUILD_TEMPLATES = (
    Path("splat/k8s/jobs/build-train-image.job.yaml"),
    Path("splat/k8s/jobs/build-colmap-image.job.yaml"),
    Path("k8s/jobs/build-support-image.job.yaml"),
)


def test_build_templates_push_directly_from_kaniko() -> None:
    """Keep each build a single Kaniko container that pushes with the registry secret.

    A December 13 probe needed all three settings: the Docker config path for the slim
    executor, no compressed layer cache in memory, and HTTP/1.1 for the large uploads.
    Without ``--reproducible``, Kaniko pushes the base layers as the registry already
    holds them. With it, Kaniko pulled the 10 GB base again and pushed it as new blobs.
    """

    for template_path in BUILD_TEMPLATES:
        template = template_path.read_text(encoding="utf-8")
        builder = template.split("      containers:\n", maxsplit=1)[1].split(
            "      volumes:", maxsplit=1
        )[0]

        assert "- name: kaniko-build" in builder
        assert "image-publish" not in template
        assert "--no-push" not in template
        assert "--tarPath" not in template
        assert "--reproducible" not in template
        assert "- name: DOCKER_CONFIG\n              value: /kaniko/.docker" in builder
        assert "- name: GODEBUG\n              value: http2client=0" in builder
        assert "- --compressed-caching=false" in builder
        assert "- --push-retry=3" in builder
        assert "- name: docker-config\n              mountPath: /kaniko/.docker" in builder


def test_relay_template_delegates_to_the_shared_publisher() -> None:
    """Keep the pod-to-registry relay on the immutable repo-owned publisher contract."""

    template = Path("splat/k8s/jobs/push-image-from-pod.job.yaml").read_text(encoding="utf-8")

    assert "name: image-publish" in template
    assert "__IMAGE_ARCHIVE_PUBLISHER_IMAGE__" in template
    assert 'command: ["/usr/local/bin/publish-image-archive"]' in template
    assert "value: /workspace/image.tar" in template
    assert "name: DESTINATION_IMAGE" in template
    assert "name: REGISTRY_AUTH_FILE" in template
    assert "value: 30m" in template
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
    publisher_sources = Path("k8s/images/image-archive-publisher-sources.list").read_text(
        encoding="utf-8"
    )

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
    assert "k8s/images/publish_image_directory_chunks.sh" in publisher_sources.splitlines()


def _render_build_template(path: Path) -> str:
    """Resolve canonical resource defaults before checking native pressure guards."""
    root = Path(__file__).resolve().parents[3]
    return subprocess.check_output(
        [
            "bash",
            "-c",
            'source "$1/k8s/jobs/manifest_rendering.sh"\n'
            'render_kaniko_job_template "$2" guard result:tag Dockerfile',
            "render",
            str(root),
            str(root / path),
        ],
        env={k: v for k, v in os.environ.items() if not k.startswith("IMAGE_BUILD_")},
        text=True,
        timeout=10,
    )


def test_splat_train_builder_has_memory_for_cuda_layer_snapshots() -> None:
    """Keep Kaniko above the observed OOM boundary for the CUDA trainer base."""

    template = _render_build_template(Path("splat/k8s/jobs/build-train-image.job.yaml"))
    builder = template.split("- name: kaniko-build", maxsplit=1)[1].split(
        "      volumes:", maxsplit=1
    )[0]

    assert builder.count('memory: "48Gi"') == 2
    assert 'memory: "32Gi"' not in builder


def test_mcp_builder_uses_kaniko_without_rootless_user_namespaces() -> None:
    """Keep MCP builds independent of nodes' rootless-user-namespace configuration."""

    template = Path("k8s/jobs/build-support-image.job.yaml").read_text(encoding="utf-8")
    build_script = Path("k8s/images/build_support_image_in_k8s.sh").read_text(encoding="utf-8")

    assert "name: kaniko-build" in template
    assert "__KANIKO_IMAGE__" in template
    assert "--no-push" not in template
    assert "--reproducible" not in template
    assert "build" + "kit" not in template.lower()
    assert "moby/" + "build" + "kit" not in build_script
    assert 'source "${root}/k8s/images/k8s_runtime_images.sh"' in build_script
    runtime_images = Path("k8s/images/k8s_runtime_images.sh").read_text(encoding="utf-8")
    assert "gcr.io/kaniko-project/executor:v1.24.0-slim" in runtime_images
