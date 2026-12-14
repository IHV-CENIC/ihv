"""Regression tests for canonical Makefile validation and S3 commands."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tomllib


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
TEST_MOUNT_POINT = "/tmp/ihv-makefile-s3-target-test"


def run_make(*targets: str) -> subprocess.CompletedProcess[str]:
    """Run one Makefile target as a dry run with a harmless mount point."""
    environment = os.environ | {"S3_MOUNT_POINT": TEST_MOUNT_POINT}
    return subprocess.run(
        ["make", "--no-print-directory", "--dry-run", *targets],
        cwd=REPOSITORY_ROOT,
        env=environment,
        check=False,
        text=True,
        capture_output=True,
    )


def test_canonical_s3_targets_run_the_direct_scripts() -> None:
    """Keep the mount and unmount commands routed directly to their script owners."""
    mount = run_make("s3-mount")
    unmount = run_make("s3-unmount")

    assert mount.returncode == 0, mount.stderr
    assert "./storage/scripts/s3_mount/mount_s3_local.sh" in mount.stdout
    assert f"--mount-point {TEST_MOUNT_POINT}" in mount.stdout
    assert unmount.returncode == 0, unmount.stderr
    assert "./storage/scripts/s3_mount/unmount_s3_local.sh" in unmount.stdout
    assert TEST_MOUNT_POINT in unmount.stdout


def test_removed_s3_compatibility_targets_stay_absent() -> None:
    """Prevent the retired forwarding aliases from becoming public targets again."""
    for target in ("s3", "s3 mount", "s3 unmount"):
        result = run_make(target)
        assert result.returncode != 0
        assert "No rule to make target" in result.stderr
        assert target in result.stderr


def test_validation_targets_use_repository_owned_scopes() -> None:
    """Keep formatting and linting on configured first-party paths and tracked shell files."""

    format_run = run_make("format")
    lint_run = run_make("lint")
    all_run = run_make("all")

    assert format_run.returncode == 0, format_run.stderr
    assert "npm run format" in format_run.stdout
    assert (
        "git ls-files -z -- ':(exclude,attr:ihv-lint-exclude)**' '*.md' '*.md.bak'"
        in format_run.stdout
    )
    assert "'*.md.bak'" in format_run.stdout
    assert "prettier --write --parser markdown" in format_run.stdout
    assert "markdownlint-cli2 --fix" in format_run.stdout
    assert "dev/checks/check_powershell.ps1 -Write" in format_run.stdout
    assert "-m ruff format ." in format_run.stdout
    assert lint_run.returncode == 0, lint_run.stderr
    assert "npm run format:check" in lint_run.stdout
    assert "actionlint" in lint_run.stdout
    assert (
        "git ls-files -- ':(exclude,attr:ihv-lint-exclude)**' '.github/workflows/*.yml'"
        in lint_run.stdout
    )
    assert "prettier --check --parser markdown" in lint_run.stdout
    assert "-m ruff format --check ." in lint_run.stdout
    assert "-m ruff check ." in lint_run.stdout
    for command in (
        "markdownlint-cli2",
        "actionlint",
        "node --check",
        "hadolint",
        "dev/checks/check_powershell.ps1",
        "xmllint --noout",
        "plutil -lint",
        "dev.checks.check_ini_files",
        "dev.checks.check_nginx_config",
    ):
        assert command in lint_run.stdout
    assert "':(glob)**/Dockerfile*'" in lint_run.stdout
    assert "':(exclude,glob)**/*.dockerignore'" in lint_run.stdout
    assert "git ls-files -z -- ':(exclude,attr:ihv-lint-exclude)**' '*.sh'" in lint_run.stdout
    attributes = (REPOSITORY_ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert {
        "/splat/_vendor/** ihv-lint-exclude",
        "/metadata/iOS_v1.9.2/** ihv-lint-exclude",
    } <= set(attributes)
    assert "shellcheck -x -P SCRIPTDIR --severity=warning" in lint_run.stdout
    assert "git diff --check" in lint_run.stdout
    assert all_run.returncode == 0, all_run.stderr
    ordered_commands = (
        "npm run format\n",
        "npm run format:check",
        "npm run map:typecheck",
        "npm run map:build",
        "npm --prefix map/better_auth test",
        "-m pytest -W error",
    )
    command_offsets = [all_run.stdout.index(command) for command in ordered_commands]
    assert command_offsets == sorted(command_offsets)


def test_formatter_and_linter_exclude_external_trees() -> None:
    """Prevent validation from descending into dependencies, SDKs, and vendor material."""

    prettier_ignores = set(
        (REPOSITORY_ROOT / ".prettierignore").read_text(encoding="utf-8").splitlines()
    )
    with (REPOSITORY_ROOT / "pyproject.toml").open("rb") as pyproject_file:
        ruff_excludes = set(tomllib.load(pyproject_file)["tool"]["ruff"]["exclude"])

    expected_prettier = {
        ".playwright-cli/",
        "node_modules/",
        "reference/",
        "splat/_vendor/",
        "metadata/iOS_v1.9.2/",
        "metadata/Linux_CameraSDK-2.1.1_MediaSDK-3.1.1/",
        "metadata/sdk_demo_1.9.11/",
        "sensors/influxdb/influxdb-oss-v2-api.yml",
    }
    expected_ruff = {
        path.rstrip("/")
        for path in expected_prettier
        if path != "sensors/influxdb/influxdb-oss-v2-api.yml"
    }

    assert expected_prettier <= prettier_ignores
    assert expected_ruff <= ruff_excludes
