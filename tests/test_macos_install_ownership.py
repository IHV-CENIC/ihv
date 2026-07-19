"""Regression coverage for macOS installer ownership boundaries."""

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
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
    assert "macos_install_print_summary()" in summary
    assert "launchctl bootstrap" not in summary


def test_macos_mode_installer_facades_stay_absent() -> None:
    """Keep every macOS agent mode on the canonical install-script flags."""

    macos_dir = REPO_ROOT / "storage" / "macos"
    for filename in RETIRED_MODE_INSTALLERS:
        assert not (macos_dir / filename).exists()

    for relative_path in (
        "storage/README.md",
        "storage/local-s3-cephfs-cutover-runbook.md",
        "storage/local-s3-cephfs-migration-plan.md",
        "storage/macos/com.ihv.s3-mount.plist.tpl",
        "storage/macos/com.ihv.s3-mountpoint.plist.tpl",
        "storage/macos/install.sh",
        "storage/macos/run-s3-mount.sh",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "storage/macos/install.sh" in source
        assert "--only-" in source
        for filename in RETIRED_MODE_INSTALLERS:
            assert filename not in source
