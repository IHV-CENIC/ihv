"""Root pytest configuration for repo-local package imports.

Pytest loads this module before collecting tests so the repository packages
are importable without requiring an editable install. Each test runs without the variables of
a GitLab CI job. The optional launcher fixture scopes its synthetic image and disables local or
in-cluster configuration discovery before module loading.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

pytest_plugins = ["dev.checks.pytest_timeout_policy", "dev.checks.pytest_network_guard"]

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))


@pytest.fixture(autouse=True)
def _without_gitlab_job_variables(monkeypatch):
    """Remove the variables that a GitLab CI job sets, so a test sees our local environment.

    Code such as ``NativeBuild.from_environment`` reads ``CI_JOB_ID``. A test that needs a CI
    variable sets it itself.
    """
    for name in [
        name for name in os.environ if name == "CI" or name.startswith(("CI_", "GITLAB_"))
    ]:
        monkeypatch.delenv(name)


@pytest.fixture
def launcher(monkeypatch):
    """Load the launcher with local configuration discovery disabled."""
    import importlib

    from kubernetes import config

    monkeypatch.setenv("SEMANTIC_LAUNCHER_IMAGE", "test-launcher")
    monkeypatch.setattr(config, "load_kube_config", lambda: None)
    monkeypatch.setattr(config, "load_incluster_config", lambda: None)
    return importlib.import_module("vision.cvat.semantic_launcher.controller")
