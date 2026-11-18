"""Regression tests for the shared YAML-backed shell config loader."""

from __future__ import annotations

import os
from pathlib import Path

from tests.support.shell_script_test_support import run_shell


REPO_ROOT = Path(__file__).resolve().parents[2]
LOAD_YAML_ENV_SH = REPO_ROOT / "splat" / "scripts" / "load_yaml_env.sh"


def test_load_yaml_env_serializes_structured_values_and_preserves_exports(
    tmp_path: Path,
) -> None:
    """Import YAML values safely while leaving existing shell overrides in place."""
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "env:\n"
        "  KEEP: yaml-value\n"
        "  FLAG: true\n"
        "  DATA:\n"
        "    answer: 42\n"
        "  ITEMS:\n"
        "    - one\n"
        "    - two\n",
        encoding="utf-8",
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{LOAD_YAML_ENV_SH}'\n"
        "export KEEP=shell-value\n"
        f"load_yaml_env '{config_path}' 0\n"
        "printf 'KEEP=%s\\nFLAG=%s\\nDATA=%s\\nITEMS=%s\\n' "
        '"$KEEP" "$FLAG" "$DATA" "$ITEMS"\n',
        os.environ.copy(),
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "KEEP=shell-value",
        "FLAG=1",
        'DATA={"answer": 42}',
        'ITEMS=["one", "two"]',
    ]


def test_load_yaml_env_if_present_warns_without_failing_for_missing_files(
    tmp_path: Path,
) -> None:
    """Warn when an optional config file is absent but keep the caller running."""
    missing_path = tmp_path / "missing.yaml"

    proc = run_shell(
        f"set -euo pipefail\nsource '{LOAD_YAML_ENV_SH}'\n"
        f"load_yaml_env_if_present '{missing_path}' 0 scene\n"
        "printf 'after=ok\n'\n",
        os.environ.copy(),
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "after=ok\n"
    assert f"WARN: scene config not found at {missing_path}" in proc.stderr
