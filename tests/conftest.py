"""Root pytest configuration for repo-local package imports.

Pytest loads this module before collecting tests so the repository packages
are importable without requiring an editable install. The optional launcher fixture scopes its
synthetic image and disables local or in-cluster configuration discovery before module loading.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest_plugins = ["dev.checks.pytest_timeout_policy"]

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))


@pytest.fixture
def launcher(monkeypatch):
    """Load the launcher with local configuration discovery disabled."""
    import importlib
    from kubernetes import config

    monkeypatch.setenv("SEMANTIC_LAUNCHER_IMAGE", "test-launcher")
    monkeypatch.setattr(config, "load_kube_config", lambda: None)
    monkeypatch.setattr(config, "load_incluster_config", lambda: None)
    return importlib.import_module("vision.semantic_launcher.controller")
