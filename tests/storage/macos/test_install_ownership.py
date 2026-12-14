"""Regression coverage for macOS installer ownership boundaries."""

from pathlib import Path
import plistlib

import pytest


REPO_ROOT = Path(__file__).resolve().parents[3]
RETIRED_MODE_INSTALLERS = (
    "install_s3_mount.sh",
    "install_cephfs_mount.sh",
    "install_nightly.sh",
)


def test_macos_install_coordinator_uses_direct_support_and_summary_owners() -> None:
    """Keep option coordination separate from installation effects and operator guidance."""

    coordinator = (REPO_ROOT / "storage/macos/install.sh").read_text(encoding="utf-8")
    support = (REPO_ROOT / "storage/macos/install_macos_support.sh").read_text(
        encoding="utf-8"
    )
    summary = (REPO_ROOT / "storage/macos/install_macos_summary.sh").read_text(
        encoding="utf-8"
    )

    assert 'source "${here}/install_macos_support.sh"' in coordinator
    assert 'source "${here}/install_macos_summary.sh"' in coordinator
    assert "macos_install_nightly_payload" in coordinator
    assert "macos_install_upload_bisync_payload" in coordinator
    assert "macos_install_print_summary" in coordinator

    for former_owner in (
        "ensure_mount_point",
        "has_macfuse",
        "ensure_rclone_installed",
        "warn_missing_prerequisites",
        "copy_wrapper_script",
        "copy_s3_mount_helper",
        "install_plist",
        "install_s3_mountpoint_daemon",
        "load_agent",
        "print_summary",
    ):
        assert f"\n{former_owner}() {{" not in coordinator

    assert "macos_install_s3_mountpoint_daemon()" in support
    assert "macos_install_nightly_payload()" in support
    assert "macos_install_upload_bisync_payload()" in support
    assert "macos_install_print_summary()" in summary
    assert '"${MACOS_INSTALL_ENV_SCAFFOLD_CREATED}"' in coordinator
    assert "env_scaffold_created" in summary
    assert "launchctl bootstrap" not in summary


def test_macos_mode_installer_facades_stay_absent() -> None:
    """Keep every macOS agent mode on the canonical install-script flags."""

    macos_dir = REPO_ROOT / "storage" / "macos"
    for filename in RETIRED_MODE_INSTALLERS:
        assert not (macos_dir / filename).exists()

    for relative_path in (
        "storage/README.md",
        "storage/macos/com.ihv.s3-mount.plist.tpl",
        "storage/macos/com.ihv.s3-mountpoint.plist.tpl",
        "storage/macos/install.sh",
        "storage/macos/run-s3-mount.sh",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "storage/macos/install.sh" in source
        if not relative_path.endswith(".plist.tpl"):
            assert "--only-" in source
        for filename in RETIRED_MODE_INSTALLERS:
            assert filename not in source


def test_macos_launchagent_wrappers_require_installed_payloads() -> None:
    """Keep LaunchAgent wrappers on the installer-owned payload without checkout fallbacks."""

    s3_wrapper = (REPO_ROOT / "storage/macos/run-s3-mount.sh").read_text(encoding="utf-8")
    nightly_wrapper = (REPO_ROOT / "storage/macos/run-nightly-upload.sh").read_text(
        encoding="utf-8"
    )
    support = (REPO_ROOT / "storage/macos/install_macos_support.sh").read_text(
        encoding="utf-8"
    )

    assert 'source "${script_dir}/s3_mount_paths.sh"' in s3_wrapper
    assert 'source "${script_dir}/../scripts/s3_mount_paths.sh"' not in s3_wrapper
    assert 'upload_script="${here}/upload_ihv_data.sh"' in nightly_wrapper
    assert 'payload_root="${here}"' in nightly_wrapper
    assert 'upload_script="${here}/../scripts/upload_ihv_data.sh"' not in nightly_wrapper
    assert 'payload_root="$(cd "${here}/../.." && pwd)"' not in nightly_wrapper
    assert "macos_install_copy_s3_mount_helper()" in support
    assert "macos_install_nightly_payload()" in support
    assert support.count("macos_install_local_operation_lock_runtime") == 4
    assert '"${MACOS_INSTALL_REPO_ROOT}/common/s3/object_metadata.py"' in support
    assert '"${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/object_metadata.py"' in support
    assert '"${MACOS_INSTALL_REPO_ROOT}/common/s3/uri.py"' in support
    assert '"${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/uri.py"' in support
    assert '"${MACOS_INSTALL_REPO_ROOT}/common/s3/cli.py"' in support
    assert '"${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/cli.py"' in support
    assert '"${MACOS_INSTALL_REPO_ROOT}/common/values/time_helpers.py"' in support
    assert '"${MACOS_INSTALL_SCRIPTS_DIR}/common/values/time_helpers.py"' in support
    assert (
        '"${MACOS_INSTALL_REPO_ROOT}/storage/scripts/locks/local_operation_lock.py"' in support
    )
    assert (
        '"${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/locks/local_operation_lock.py"'
        in support
    )


def test_cephfs_mount_wrapper_preserves_password_obscuring_failures() -> None:
    """Do not let export mask an rclone password-obscuring failure under strict mode."""

    wrapper = (REPO_ROOT / "storage/macos/run-cephfs-mount.sh").read_text(encoding="utf-8")

    assert 'RCLONE_WEBDAV_PASS="$(rclone obscure "${WEBDAV_PASS}")"' in wrapper
    assert "export RCLONE_WEBDAV_PASS" in wrapper
    assert 'export RCLONE_WEBDAV_PASS="$(rclone obscure' not in wrapper


@pytest.mark.parametrize(
    "template",
    sorted((REPO_ROOT / "storage/macos").glob("*.plist.tpl")),
    ids=lambda path: path.name,
)
def test_macos_plist_templates_are_well_formed_xml(template: Path) -> None:
    """Keep installer comments valid for strict XML plist readers."""

    definition = plistlib.loads(template.read_bytes())
    assert definition["Label"] == template.name.removesuffix(".plist.tpl")
    assert definition["ProgramArguments"]
