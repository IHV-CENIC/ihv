"""Regression coverage for explicit operator-script package imports."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OPERATOR_MODULES_WITH_RETIRED_BOOTSTRAP = (
    "k8s.dev.audit_cluster",
    "k8s.dev.check_registry_access",
    "k8s.dev.gitlab_registry_v2_probe",
    "ingestion.odm.direct.retry_batch",
    "k8s.jobs.retry_k8s_job",
)
RETIRED_NEXTCLOUD_CLIENT_PATHS = (
    "scripts/list_nextcloud_share.py",
    "scripts/nextcloud_share.py",
    "scripts/nextcloud_webdav.py",
    "scripts/nextcloud_webdav_protocol.py",
)
BUILD_DIGEST_SCRIPTS = (
    "k8s/images/build_runtime_image_in_k8s.sh",
    "map/scripts/build_frontend_image_in_k8s.sh",
)
IMAGE_BUILD_SCRIPTS = (
    "k8s/images/build_support_image_in_k8s.sh",
    "ingestion/deploy/dagster/build_dagster_image_in_k8s.sh",
    *BUILD_DIGEST_SCRIPTS,
)
ARCHIVE_BUILD_SCRIPTS = (
    "ingestion/deploy/dagster/build_dagster_image_in_k8s.sh",
    *BUILD_DIGEST_SCRIPTS,
    "map/scripts/build_i360_media_sdk_image_in_k8s.sh",
    "vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh",
)


def test_operator_modules_do_not_restore_subprocess_bootstrap() -> None:
    """Keep operator commands on direct imports from the canonical subprocess owner."""

    bootstrap_path = REPO_ROOT / "scripts" / "subprocess_bootstrap.py"
    assert not bootstrap_path.exists()

    for module_name in OPERATOR_MODULES_WITH_RETIRED_BOOTSTRAP:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "subprocess_bootstrap" not in source
        assert "load_run_text_command" not in source
        assert "sys.path" not in source


def test_retired_nextcloud_client_paths_stay_absent() -> None:
    """Keep the direct S3/CephFS storage path free of its retired share client."""
    assert all(
        not (REPO_ROOT / relative_path).exists()
        for relative_path in RETIRED_NEXTCLOUD_CLIENT_PATHS
    )
    assert "nextcloud" not in (REPO_ROOT / "k8s/README.md").read_text(encoding="utf-8").lower()


def test_builders_run_the_digest_command_from_the_checkout_package() -> None:
    """Keep image builders on the registry digest's package-owned module command."""

    expected_path = 'PYTHONPATH="${root}${PYTHONPATH:+:${PYTHONPATH}}"'
    common = (REPO_ROOT / "k8s/images/k8s_image_build_common.sh").read_text(encoding="utf-8")
    assert expected_path in common
    assert "python3 -m k8s.images.gitlab_registry" in common
    assert "gitlab_registry.py" not in common
    assert 'image_digest="$(k8s_image_registry_digest "${root}"' in common
    for relative_path in BUILD_DIGEST_SCRIPTS:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert 'k8s_image_build_publish "${root}"' in source
        assert "REGISTRY_PROBE" not in source
        assert "gitlab_registry_v2_probe.py" not in source


def test_image_build_scripts_use_checked_in_upload_and_wait_owners() -> None:
    """Keep image builds on their canonical shared helpers without executable overrides."""

    owners = (
        "k8s/images/build_support_image_in_k8s.sh",
        "k8s/images/k8s_image_build_common.sh",
    )
    for relative_path in owners:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert 'bash "${root}/k8s/images/upload_buildctx_from_archive.sh"' in source
        assert '"${root}/k8s/jobs/wait_job.sh"' in source
    for relative_path in dict.fromkeys((*IMAGE_BUILD_SCRIPTS, *ARCHIVE_BUILD_SCRIPTS)):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "UPLOAD_BUILDCTX_HELPER" not in source
        assert "WAIT_JOB_HELPER" not in source
    for relative_path in ARCHIVE_BUILD_SCRIPTS:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert 'k8s_image_build_publish "${root}"' in source
        assert 'bash "${root}/k8s/images/upload_buildctx_from_archive.sh"' not in source
        assert '"${root}/k8s/jobs/wait_job.sh" "${job_name}"' not in source
