"""Root pytest configuration for repo-local package imports.

Pytest loads this module before collecting tests so the repository packages
are importable without requiring an editable install. Each test runs without the variables and
the service account of a GitLab CI job. Each test process writes each content of
``write_executable`` once, and hard-links it to each double. The optional launcher fixture
scopes its synthetic image and disables local or in-cluster configuration discovery before
module loading.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

pytest_plugins = ["dev.checks.pytest_timeout_policy", "dev.checks.pytest_network_guard"]

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))


@pytest.fixture(autouse=True, scope="session")
def _shared_test_executables(tmp_path_factory):
    """Write each content of ``write_executable`` once in each test process, then hard-link it.

    The folder lies below the pytest base folder, which each xdist worker has for itself.
    """
    from tests.support.shell_script_test_support import use_executable_cache

    use_executable_cache(tmp_path_factory.mktemp("executables"))
    yield
    use_executable_cache(None)


@pytest.fixture(autouse=True)
def _without_gitlab_job_identity(monkeypatch):
    """Remove the variables and the service account of a GitLab CI job, as on our Mac.

    Code such as ``NativeBuild.from_environment`` reads ``CI_JOB_ID``. The check job Pod also
    mounts a service-account token, and ``KubernetesServiceAccountClient.from_environment``
    reads it, so a test that did not stub that client asked the cluster API. The directory
    below does not exist, as the default one does not on our Mac. A test that needs a CI
    variable or a service account sets it itself.
    """
    for name in [
        name for name in os.environ if name == "CI" or name.startswith(("CI_", "GITLAB_"))
    ]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("KUBERNETES_SERVICEACCOUNT_DIR", f"{os.devnull}/serviceaccount")


@pytest.fixture
def launcher(monkeypatch):
    """Load the launcher with local configuration discovery disabled."""
    import importlib

    from kubernetes import config

    monkeypatch.setenv("SEMANTIC_LAUNCHER_IMAGE", "test-launcher")
    monkeypatch.setattr(config, "load_kube_config", lambda: None)
    monkeypatch.setattr(config, "load_incluster_config", lambda: None)
    return importlib.import_module("vision.cvat.semantic_launcher.controller")
