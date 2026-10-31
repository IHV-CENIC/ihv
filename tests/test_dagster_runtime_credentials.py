"""Keep the Dagster control plane and launched runs off database admin credentials."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_dagster_uses_only_its_runtime_database_secret() -> None:
    """The webserver, daemon, and new run Pods must use the scoped database identity."""
    docs = list(yaml.safe_load_all((ROOT / "ingestion/dagster/k8s/dagster.yaml").read_text()))
    for obj in docs:
        if obj["kind"] == "Deployment":
            refs = [
                s["secretRef"]["name"]
                for c in obj["spec"]["template"]["spec"]["containers"]
                for s in c.get("envFrom", [])
                if "secretRef" in s
            ]
            assert "map-postgis-credentials" not in refs
            assert "map-dagster-runtime-credentials" in refs
        if obj["kind"] == "ConfigMap" and "dagster.yaml" in obj.get("data", {}):
            instance = yaml.safe_load(obj["data"]["dagster.yaml"])
            refs = instance["run_launcher"]["config"]["env_secrets"]
            assert "map-postgis-credentials" not in refs
            assert "map-dagster-runtime-credentials" in refs


def test_runtime_password_is_stable_and_identity_changes_are_refused() -> None:
    """A repeated initialization must preserve the existing password and intended owner."""
    import base64
    import pytest
    from ingestion.dagster.runtime_database_role import runtime_secret_data

    first = runtime_secret_data({}, "app-db")
    assert len(base64.b64decode(first["POSTGRES_PASSWORD"])) >= 48
    assert runtime_secret_data(first, "app-db") == first
    with pytest.raises(ValueError):
        runtime_secret_data(first, "other-db")
    changed = {**first, "POSTGRES_USER": base64.b64encode(b"postgres").decode()}
    with pytest.raises(ValueError):
        runtime_secret_data(changed, "app-db")
