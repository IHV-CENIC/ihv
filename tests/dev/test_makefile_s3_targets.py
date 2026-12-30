"""Regression tests for canonical Makefile validation and S3 commands."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess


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
    assert (
        "--parallel-workers 4 --write --ignore-unknown --ignore-path .prettierignore"
        in format_run.stdout
    )
    assert (
        "git ls-files -z -- ':(exclude,attr:ihv-lint-exclude)**' '*.md' '*.md.bak'"
        in format_run.stdout
    )
    assert "'*.md.bak'" in format_run.stdout
    assert "prettier --write --parser markdown" in format_run.stdout
    assert "markdownlint-cli2 --fix" in format_run.stdout
    assert "dev/checks/check_powershell.ps1 -Write" in format_run.stdout
    assert "-m dev.tools.lint_scope write" in format_run.stdout
    assert "'*.py' '*.pyi' '*.ipynb' | xargs -0" in format_run.stdout
    assert "-m ruff format\n" in format_run.stdout
    assert lint_run.returncode == 0, lint_run.stderr
    assert (
        "prettier --experimental-cli --no-cache --parallel-workers 4 --check --ignore-unknown"
        in lint_run.stdout
    )
    assert "actionlint" in lint_run.stdout
    assert (
        "git ls-files -- ':(exclude,attr:ihv-lint-exclude)**' '.github/workflows/*.yml'"
        in lint_run.stdout
    )
    assert "prettier --check --parser markdown" in lint_run.stdout
    assert "-m dev.tools.lint_scope check" in lint_run.stdout
    # A plain commit-tree commit skips the pre-commit hook, so lint checks every manifest.
    assert "-m k8s.dev.check_k8s_resource_ratio\n" in lint_run.stdout
    assert "-m ruff format --check\n" in lint_run.stdout
    assert "-m ruff check\n" in lint_run.stdout
    for command in (
        "markdownlint-cli2",
        "actionlint",
        "node --check",
        "hadolint",
        "dev/checks/check_powershell.ps1",
        "xmllint --noout",
        "dev.checks.check_plist_files",
        "dev.checks.check_ini_files",
        "dev.checks.check_nginx_config",
    ):
        assert command in lint_run.stdout
    assert "':(glob)**/Dockerfile*'" in lint_run.stdout
    assert "':(exclude,glob)**/*.dockerignore'" in lint_run.stdout
    assert "git ls-files -z -- ':(exclude,attr:ihv-lint-exclude)**' '*.sh'" in lint_run.stdout
    # Node modules and the pre-commit hook have their own names, so lint lists them by name.
    assert "'*.js' '*.mjs' '*.cjs' | xargs -0 -n1 -P 4 node --check" in lint_run.stdout
    assert "':(glob)**/.envrc' '.githooks/pre-commit' |" in lint_run.stdout
    assert (
        "xargs -0 -n 8 -P 4 shellcheck -x -P SCRIPTDIR --severity=warning" in lint_run.stdout
    )
    assert "git diff --check" in lint_run.stdout
    assert all_run.returncode == 0, all_run.stderr
    ordered_commands = (
        "--parallel-workers 4 --write --ignore-unknown",
        "--parallel-workers 4 --check --ignore-unknown",
        "npm run map:typecheck",
        "npm run map:build",
        "xargs -0 -n1 bash",
        "-m pytest -W error",
        "-m tests.map.tiler.run_titiler_cases",
    )
    command_offsets = [all_run.stdout.index(command) for command in ordered_commands]
    assert command_offsets == sorted(command_offsets)


def test_lint_repos_checks_each_repository_with_one_rule() -> None:
    """One IHV target checks the generated lint lists of IHV and both sibling checkouts."""

    result = run_make("lint-repos", "MCP_DIR=/work/mcp", "CODER_DIR=/work/coder")

    assert result.returncode == 0, result.stderr
    assert (
        "-m dev.tools.lint_scope check --repo . --repo /work/mcp --repo /work/coder"
        in result.stdout
    )
