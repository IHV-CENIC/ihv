"""Regression coverage for the direct-ODM batch cross-namespace RBAC."""

from __future__ import annotations

from pathlib import Path

import yaml


def test_direct_odm_batch_rbac_is_minimal_and_separate_from_scaleodm_helm() -> None:
    """Dagster gets only direct Job lifecycle access in the processing namespace."""

    documents = list(
        yaml.safe_load_all(
            Path("map/k8s/direct-odm-batch-rbac.yaml").read_text(encoding="utf-8")
        )
    )
    role, binding = documents

    assert role["metadata"] == {"name": "map-direct-odm-batch", "namespace": "scaleodm"}
    assert role["rules"] == [
        {
            "apiGroups": ["batch"],
            "resources": ["jobs"],
            "verbs": ["create", "get", "list", "watch"],
        },
        {
            "apiGroups": ["batch"],
            "resources": ["jobs/status"],
            "verbs": ["get", "list", "watch"],
        },
    ]
    assert binding["subjects"] == [
        {"kind": "ServiceAccount", "name": "map-dagster", "namespace": "ihv-cenic"}
    ]
    assert binding["roleRef"]["name"] == "map-direct-odm-batch"
