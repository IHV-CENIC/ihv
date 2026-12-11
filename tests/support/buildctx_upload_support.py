"""Stage the build-context uploader and the checkout files it reads into a test repository."""

from __future__ import annotations

from pathlib import Path
import shutil


REPO_ROOT = Path(__file__).resolve().parents[2]
UPLOADER = "k8s/images/upload_buildctx_from_archive.sh"
UPLOADER_FILES = (
    UPLOADER,
    "k8s/runtime/kubectl_runtime.sh",
    "k8s/runtime/k8s_secret_values.sh",
    "k8s/jobs/manifest_rendering.sh",
    "k8s/jobs/kubernetes_manifest_jobs.sh",
    "k8s/jobs/upload-buildctx.job.yaml",
    "splat/scripts/load_yaml_env.sh",
    "splat/configs/build_context.yaml",
    "splat/configs/build_context_archive.yaml",
)


def stage_uploader(repo: Path) -> Path:
    """Copy the uploader and every checkout file it reads into ``repo`` at the same paths.

    Args:
        repo: Root of the test repository. Missing parent folders are created.

    Returns:
        The staged uploader path, ready to run with ``bash``.
    """

    for relative_path in UPLOADER_FILES:
        target = repo / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / relative_path, target)
    return repo / UPLOADER
