"""Regression coverage for unambiguous in-cluster image-push completion logs."""

from __future__ import annotations

from pathlib import Path


PUSH_TEMPLATES = (
    (Path("splat/k8s/jobs/build-train-image.job.yaml"), "__DESTINATION_IMAGE__"),
    (Path("splat/k8s/jobs/build-colmap-image.job.yaml"), "__DESTINATION_IMAGE__"),
    (Path("splat/k8s/jobs/push-image-from-pod.job.yaml"), "__SOURCE_IMAGE_REFERENCE__"),
    (Path("mcp/k8s/build-mcp-image.buildkit.job.yaml"), "__DESTINATION_IMAGE__"),
    (Path("notebooks/k8s/build-yolo-jupyterhub.job.yaml"), ""),
    (Path("notebooks/k8s/build-sam3-jupyterhub.job.yaml"), ""),
    (Path("notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml"), ""),
)


def test_skopeo_push_templates_log_success_only_after_copy_completes() -> None:
    """Keep every Skopeo push stage observable at its terminal success boundary."""

    for template_path, archive_reference in PUSH_TEMPLATES:
        template = template_path.read_text(encoding="utf-8")

        assert 'command: ["/bin/sh", "-ceu"]' in template
        if template_path.name == "build-train-image.job.yaml":
            assert "--reproducible" in template
        assert "skopeo copy \\" in template
        assert "--retry-times=20" in template
        if template_path.name == "build-train-image.job.yaml":
            assert "--image-parallel-copies=__SKOPEO_IMAGE_PARALLEL_COPIES__" in template
            assert "--dest-precompute-digests" in template
            assert "timeout --signal=TERM --kill-after=30s 30m skopeo copy" in template
            assert "Retrying Skopeo push with reusable digests" in template
        if template_path.name == "build-mcp-image.buildkit.job.yaml":
            assert "--image-parallel-copies=1" in template
            assert "--dest-precompute-digests" in template
            assert "timeout --signal=TERM --kill-after=30s 60m skopeo copy" in template
            assert "Retrying Skopeo push with reusable digests" in template
        archive = "docker-archive:/workspace/image.tar"
        if template_path.name == "build-mcp-image.buildkit.job.yaml":
            archive = "docker-archive:/image-tar/image.tar"
        archive_source = archive if not archive_reference else f"{archive}:{archive_reference}"
        assert archive_source in template
        assert 'echo "OK: image push complete:' in template
        assert template.index("skopeo copy") < template.index('echo "OK: image push complete:')
