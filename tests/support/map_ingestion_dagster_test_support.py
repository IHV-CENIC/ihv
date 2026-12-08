"""Shared helpers for optional map-ingestion Dagster tests.

The helpers in this module keep Dagster-focused tests concise while preserving the repo's
documented local-development behavior: map-ingestion modules can be imported without Dagster,
and tests skip Dagster-only assertions when the optional dependency is absent.

The manifest helpers read the deployed Kubernetes manifest of the Dagster services. Each call
parses the file again, so a test that changes a returned value does not change other tests.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from ingestion.dagster.dagster_defs import load_definitions

DAGSTER_MANIFEST = Path(__file__).resolve().parents[2] / "ingestion/dagster/k8s/dagster.yaml"


def dagster_manifest_resources(kind: str) -> list[dict[str, Any]]:
    """Return each resource of one kind from the Dagster manifest, in file order.

    Args:
        kind: Kubernetes kind, for example ``Deployment``.

    Returns:
        The resources of that kind. The list is empty when the manifest has none.
    """

    documents = yaml.safe_load_all(DAGSTER_MANIFEST.read_text(encoding="utf-8"))
    return [document for document in documents if document and document["kind"] == kind]


def dagster_manifest_resource(kind: str, name: str) -> dict[str, Any]:
    """Return the one resource of the Dagster manifest with this kind and name.

    Args:
        kind: Kubernetes kind, for example ``Role``.
        name: The resource name in ``metadata.name``.

    Returns:
        The resource.

    Raises:
        AssertionError: If the manifest has no resource or more than one with this name.
    """

    matches = [
        resource
        for resource in dagster_manifest_resources(kind)
        if resource["metadata"]["name"] == name
    ]
    assert len(matches) == 1, f"{len(matches)} {kind} resources are named {name}"
    return matches[0]


def dagster_instance_config() -> dict[str, Any]:
    """Return the Dagster instance settings of the deployed instance ConfigMap.

    The ConfigMap holds the settings as YAML text in its ``dagster.yaml`` key. The webserver,
    the daemon, and each run Pod read that file.

    Returns:
        The parsed settings, for example ``run_launcher`` and ``compute_logs``.
    """

    configmap = dagster_manifest_resource("ConfigMap", "map-dagster-instance-west-v2")
    return yaml.safe_load(configmap["data"]["dagster.yaml"])


def load_optional_dagster_definitions() -> Any | None:
    """Return Dagster definitions or ``None`` when Dagster is intentionally absent.

    The map-ingestion Dagster entrypoint raises a documented ``RuntimeError`` when Dagster is
    not installed. This helper centralizes that optional-dependency assertion so tests can
    focus on definitions behavior when Dagster is available.

    Returns:
        Loaded Dagster ``Definitions`` when the optional dependency is installed, otherwise
        ``None`` after asserting the expected optional-import error.

    Raises:
        AssertionError: If ``load_definitions()`` fails for a reason other than the documented
            missing-Dagster message.
    """

    try:
        return load_definitions()
    except RuntimeError as exc:
        assert "Dagster is not installed" in str(exc)
        return None


def dagster_op_config(
    run_config: Mapping[str, Any],
    op_name: str,
) -> dict[str, Any]:
    """Return one op's nested config from a Dagster run-config mapping.

    Args:
        run_config: Dagster run config containing an ``ops`` mapping.
        op_name: Op or asset key inside ``run_config["ops"]``.

    Returns:
        Copy of the selected op's ``config`` mapping.
    """

    return dict(run_config["ops"][op_name]["config"])


def dagster_op_names(run_config: Mapping[str, Any]) -> set[str]:
    """Return op names from a Dagster run-config mapping.

    Args:
        run_config: Dagster run config containing an ``ops`` mapping.

    Returns:
        Set of configured op names.
    """

    return set(run_config["ops"])
