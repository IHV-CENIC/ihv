"""Read the project runner's Helm values and its runner configuration for the CI tests."""

from __future__ import annotations

from pathlib import Path
import tomllib
from typing import Any

import yaml

RUNNER_VALUES = Path(__file__).resolve().parents[2] / "k8s/ci/runner-values.yaml"


def load_runner() -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the runner's Helm values and the one ``[[runners]]`` table of its TOML.

    Raises:
        ValueError: If the values register more or fewer than one runner.
    """
    values = yaml.safe_load(RUNNER_VALUES.read_text())
    (runner,) = tomllib.loads(values["runners"]["config"])["runners"]
    return values, runner
