"""Regression coverage for macOS installer ownership boundaries."""

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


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
