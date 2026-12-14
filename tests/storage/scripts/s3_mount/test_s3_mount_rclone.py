"""Regression coverage for direct local rclone runtime and mount-mode owners."""

from __future__ import annotations

import os
from pathlib import Path

from tests.support.shell_script_test_support import read_lines, run_shell, write_executable


REPO_ROOT = Path(__file__).resolve().parents[4]
RCLONE_RUNTIME_HELPER = (
    REPO_ROOT / "storage" / "scripts" / "s3_mount" / "mount_s3_rclone_runtime.sh"
)
RCLONE_MODE_HELPER = (
    REPO_ROOT / "storage" / "scripts" / "s3_mount" / "mount_s3_rclone_modes.sh"
)
MOUNT_CLI = REPO_ROOT / "storage" / "scripts" / "s3_mount" / "mount_s3_local.sh"
MACOS_RUN_S3_MOUNT = REPO_ROOT / "storage" / "macos" / "run-s3-mount.sh"


def test_local_mount_scripts_do_not_restore_binary_override_fallbacks() -> None:
    """Keep local S3 mounts on the canonical PATH-resolved rclone command."""

    runtime_source = RCLONE_RUNTIME_HELPER.read_text(encoding="utf-8")
    mode_source = RCLONE_MODE_HELPER.read_text(encoding="utf-8")
    cli_source = MOUNT_CLI.read_text(encoding="utf-8")

    for retired_surface in (
        "resolve_rclone_bin",
        "RCLONE_BIN",
        "rclone-official",
        "/usr/local/bin/rclone",
        "/opt/homebrew/bin/rclone",
    ):
        assert all(
            retired_surface not in source
            for source in (runtime_source, mode_source, cli_source)
        )

    assert "command -v rclone" in runtime_source
    assert 'rclone mount "${remote_path}" "${mount_path}"' in runtime_source
    assert "run_rclone_s3_mount" in runtime_source
    assert "prepare_rclone_config" in runtime_source
    assert 'rclone mount "${src}"' not in runtime_source
    assert 'rclone mount "${src}"' not in mode_source


def test_rclone_helpers_have_disjoint_runtime_and_mode_ownership() -> None:
    """Keep command plumbing and mount-mode policy out of an aggregate helper surface."""

    runtime_source = RCLONE_RUNTIME_HELPER.read_text(encoding="utf-8")
    mode_source = RCLONE_MODE_HELPER.read_text(encoding="utf-8")
    cli_source = MOUNT_CLI.read_text(encoding="utf-8")

    for function_name in (
        "write_rclone_config",
        "ensure_mount_point_exists",
        "resolve_rclone_config_path",
        "prepare_rclone_config",
        "require_rclone_command",
        "run_rclone_mount_command",
        "print_macos_mount_note",
        "run_rclone_s3_mount",
    ):
        assert f"{function_name}()" in runtime_source
        assert f"{function_name}()" not in mode_source
    for function_name in (
        "mount_import_export_with_rclone",
        "mount_root_with_rclone",
        "mount_with_rclone",
    ):
        assert f"{function_name}()" in mode_source
        assert f"{function_name}()" not in runtime_source

    assert "mount_s3_rclone_runtime.sh" in mode_source
    assert "mount_s3_rclone_modes.sh" in cli_source
    assert "mount_s3_rclone_runtime.sh" not in cli_source
    assert "mount_s3_rclone.sh" not in cli_source
    assert not (REPO_ROOT / "storage" / "scripts" / "mount_s3_rclone.sh").exists()


def test_root_mount_uses_rclone_from_path(tmp_path: Path) -> None:
    """Run the root mount through a PATH-provided rclone without private-path probing."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    mount_point = tmp_path / "mount"
    rclone_log = tmp_path / "rclone.log"
    write_executable(
        fake_bin / "rclone",
        '#!/usr/bin/env bash\nset -euo pipefail\nprintf "%s\\n" "$*" >>"${RCLONE_LOG}"\n',
    )
    env = os.environ.copy()
    env.update(
        {
            "HOME": str(tmp_path / "home"),
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "RCLONE_LOG": str(rclone_log),
        }
    )
    script = f"""
        set -euo pipefail
        source "{RCLONE_MODE_HELPER}"
        export OSTYPE=linux-gnu
        export S3_BUCKET=demo-bucket
        export AWS_ACCESS_KEY_ID=demo-key
        export AWS_SECRET_ACCESS_KEY=demo-secret
        export S3_ENDPOINT_URL=https://s3.example.test
        export RCLONE_DAEMON=0
        export RCLONE_DIR_CACHE_TIME=15m
        export RCLONE_ATTR_TIMEOUT=1m
        export RCLONE_LOG_LEVEL=INFO
        export MOUNT_POINT="{mount_point}"
        mount_with_rclone root
    """

    proc = run_shell(script, env)

    assert proc.returncode == 0, proc.stderr
    assert read_lines(rclone_log)[0].startswith(
        f"mount nautilus:demo-bucket {mount_point} --config "
    )


def test_import_export_mount_uses_rclone_from_path_without_macos_array_fallbacks(
    tmp_path: Path,
) -> None:
    """Run both prefix mounts on Linux without expanding empty macOS-only flag arrays."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    rclone_log = tmp_path / "rclone.log"
    write_executable(
        fake_bin / "rclone",
        '#!/usr/bin/env bash\nset -euo pipefail\nprintf "%s\\n" "$*" >>"${RCLONE_LOG}"\n',
    )
    env = os.environ.copy()
    env.update(
        {
            "HOME": str(tmp_path / "home"),
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "RCLONE_LOG": str(rclone_log),
        }
    )
    mount_root = tmp_path / "mount-root"
    script = f"""
        set -euo pipefail
        source "{RCLONE_MODE_HELPER}"
        require() {{
            [[ -n "${{!1:-}}" ]]
        }}
        export OSTYPE=linux-gnu
        export S3_BUCKET=demo-bucket
        export AWS_ACCESS_KEY_ID=demo-key
        export AWS_SECRET_ACCESS_KEY=demo-secret
        export S3_ENDPOINT_URL=https://s3.example.test
        export RCLONE_DAEMON=0
        export RCLONE_DIR_CACHE_TIME=15m
        export RCLONE_ATTR_TIMEOUT=1m
        export RCLONE_LOG_LEVEL=INFO
        export S3_PREFIX_IN=IHV_UPLOAD/incoming
        export S3_PREFIX_OUT=IHV_UPLOAD/outgoing
        export MOUNT_ROOT="{mount_root}"
        mount_with_rclone import-export
    """

    proc = run_shell(script, env)

    assert proc.returncode == 0, proc.stderr
    logged_commands = read_lines(rclone_log)
    assert len(logged_commands) == 2
    assert logged_commands[0].startswith("mount nautilus:demo-bucket/IHV_UPLOAD/incoming ")
    assert logged_commands[1].startswith("mount nautilus:demo-bucket/IHV_UPLOAD/outgoing ")
    assert "--vfs-cache-mode full" in logged_commands[0]
    assert "--read-only" in logged_commands[0]
    assert "--vfs-cache-mode writes" in logged_commands[1]
    assert "--read-only" not in logged_commands[1]


def test_canonical_mount_builder_keeps_macos_and_daemon_flags(tmp_path: Path) -> None:
    """Keep every mount mode on one macOS metadata and daemon flag implementation."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    rclone_log = tmp_path / "rclone.log"
    write_executable(
        fake_bin / "rclone",
        '#!/usr/bin/env bash\nset -euo pipefail\nprintf "%s\\n" "$*" >>"${RCLONE_LOG}"\n',
    )
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "RCLONE_LOG": str(rclone_log),
        }
    )
    mount_path = tmp_path / "mount"
    script = f"""
        set -euo pipefail
        source "{RCLONE_RUNTIME_HELPER}"
        export OSTYPE=darwin23
        export RCLONE_DAEMON=1
        export RCLONE_DIR_CACHE_TIME=15m
        export RCLONE_ATTR_TIMEOUT=1m
        export RCLONE_LOG_LEVEL=INFO
        run_rclone_s3_mount \\
          nautilus:demo-bucket "{mount_path}" /tmp/rclone.conf full 1 demo-volume
    """

    proc = run_shell(script, env)

    assert proc.returncode == 0, proc.stderr
    command = read_lines(rclone_log)[0]
    assert "--vfs-cache-mode full" in command
    assert "--read-only" in command
    assert "--noapplexattr=false" in command
    assert "--noappledouble=false" in command
    assert "--volname demo-volume" in command
    assert "--daemon" in command


def test_macos_launchagent_mount_defaults_to_full_vfs_cache() -> None:
    """Keep the Finder-visible S3 mount safe for macOS/cloud-provider file copies."""

    source = MACOS_RUN_S3_MOUNT.read_text(encoding="utf-8")

    assert 'RCLONE_VFS_CACHE_MODE="${RCLONE_VFS_CACHE_MODE:-full}"' in source
    assert 'RCLONE_VFS_CACHE_MAX_SIZE="${RCLONE_VFS_CACHE_MAX_SIZE:-20G}"' in source
    assert '--vfs-cache-mode "${RCLONE_VFS_CACHE_MODE}"' in source
    assert '--vfs-cache-max-size "${RCLONE_VFS_CACHE_MAX_SIZE}"' in source
