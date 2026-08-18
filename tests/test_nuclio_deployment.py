"""Regression coverage for the standalone namespace-scoped Nuclio deployment."""

from __future__ import annotations

from pathlib import Path

import yaml


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def test_nuclio_deployer_uses_the_current_chart_and_one_access_owner() -> None:
    """Keep chart selection current and RBAC reconciliation free of duplicate bodies."""

    source = (REPOSITORY_ROOT / "yolo/scripts/deploy_nuclio_namespace.sh").read_text(
        encoding="utf-8"
    )

    assert 'CHART_VERSION="${CHART_VERSION:-0.23.5}"' in source
    assert "\napply_nuclio_access() {" in source
    assert source.count("\napply_nuclio_access\n") == 2
    assert source.count('apply -f "${YOLO_DIR}/k8s/nuclio-namespace-rbac.yaml"') == 1
    assert source.count("kubectl get crd nucliofunctions.nuclio.io") == 1


def test_nuclio_values_override_active_builder_helpers() -> None:
    """Avoid stale or floating helper images in the selected Kaniko/GitLab build path."""

    values = yaml.safe_load(
        (REPOSITORY_ROOT / "yolo/k8s/nuclio-namespace-values.yaml").read_text(encoding="utf-8")
    )

    assert values["controller"]["cronTriggerCronJobImage"] == {
        "repository": "curlimages/curl",
        "tag": (
            "8.21.0@sha256:7c12af72ceb38b7432ab85e1a265cff6ae58e06f95539d539b654f2cfa64bb13"
        ),
    }
    dashboard = values["dashboard"]
    assert dashboard["containerBuilderKind"] == "kaniko"
    assert dashboard["kaniko"]["image"] == {
        "pullPolicy": "IfNotPresent",
        "repository": "gcr.io/kaniko-project/executor",
        "tag": "v1.24.0",
    }
    assert "initContainerImage" not in dashboard
    assert dashboard["build"]["initContainerImage"] == {
        "awscli": {"repository": "amazon/aws-cli", "tag": "2.36.25"},
        "busybox": {"repository": "busybox", "tag": "1.37.0"},
    }
