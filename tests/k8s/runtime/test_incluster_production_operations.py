"""Regression coverage for the no-workstation-production-runtime policy."""

from __future__ import annotations

from pathlib import Path
import json

import pytest

from k8s.runtime.incluster_runtime import require_incluster_runtime
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of


ROOT = Path(__file__).resolve().parents[3]


def test_incluster_guard_rejects_workstation_execution() -> None:
    """Refuse a heavy reconciliation that runs outside a Kubernetes Pod."""

    with pytest.raises(RuntimeError, match="submit its Kubernetes Job"):
        require_incluster_runtime("test operation", {})


def test_incluster_guard_accepts_pod_environment() -> None:
    """Accept the guard when the Kubernetes service environment is present."""

    require_incluster_runtime(
        "test operation",
        {"KUBERNETES_SERVICE_HOST": "10.0.0.1", "KUBERNETES_SERVICE_PORT": "443"},
    )


def test_heavy_reconciliation_modules_have_no_standalone_cli() -> None:
    """Keep every heavy reconciliation module free of a CLI entry point and localhost."""

    for relative_path in (
        "sensors/reconciliation/sensor_store/parity.py",
        "sensors/reconciliation/reconcile_sensor_store_parity.py",
        "sensors/reconciliation/reconcile_postgres_payload_fields.py",
        "sensors/reconciliation/reconcile_thingsboard_payload_fields.py",
        "sensors/reconciliation/reconcile_thingsboard_only_frames.py",
        "sensors/reconciliation/sensor_store/connections.py",
    ):
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert 'if __name__ == "__main__":' not in source
        assert "127.0.0.1" not in source


def test_reconciliation_job_uses_cluster_dns_and_fail_closed_apply() -> None:
    """Run the reconciliation Job in cluster with approval hashes and apply turned off."""

    source = (ROOT / "sensors/reconciliation/sensor_store_reconciliation_job.py").read_text(
        encoding="utf-8"
    )
    manifest = manifest_documents(
        "sensors/reconciliation/k8s/sensor-store-reconciliation.job.yaml"
    )[0]

    assert "require_incluster_runtime" in source
    assert "RECONCILIATION_APPROVED_REPORT_SHA256" in source
    assert "RECONCILIATION_APPROVED_PLAN_SHA256" in source
    assert "RECONCILIATION_APPROVED_VALUE_COUNT" in source
    assert "127.0.0.1" not in source
    assert manifest["kind"] == "Job"
    pod_spec = pod_spec_of(manifest)
    assert pod_spec["automountServiceAccountToken"] is False
    assert pod_spec["restartPolicy"] == "Never"
    container = pod_spec["containers"][0]
    env = {item["name"]: item for item in container["env"]}
    assert env["RECONCILIATION_ACTION"]["value"] == "thingsboard-payload-fields"
    assert env["RECONCILIATION_APPLY"]["value"] == "false"
    assert env["RECONCILIATION_DEVICES"]["value"] == "SDI-12-LS-US915-6"
    assert env["RECONCILIATION_PAYLOAD_KEYS"]["value"] == "data_uv_a_irradiance_w_m2"
    assert env["TB_PG_HOST"]["value"].endswith(".svc.cluster.local")
    assert env["POSTGRES_HOST"]["value"].endswith(".svc.cluster.local")
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert_pinned(container["image"], OUR_REGISTRY + "ihv-sensor-store-reconciliation")
    backfill = manifest_documents(
        "sensors/reconciliation/k8s/sensor-history-backfill.job.yaml"
    )[0]
    assert pod_spec_of(backfill)["containers"][0]["image"] == container["image"]


def test_cross_namespace_secret_sync_is_exactly_scoped() -> None:
    """Scope each secret-sync Role to one named secret, with read-only access at the source."""

    documents = manifest_documents("sensors/reconciliation/k8s/reconciliation-rbac.yaml")
    roles = [item for item in documents if item["kind"] == "Role"]
    assert len(roles) == 2
    for role in roles:
        rule = role["rules"][0]
        assert rule["resources"] == ["secrets"]
        assert len(rule["resourceNames"]) == 1
    source_role = next(
        item for item in roles if item["metadata"]["namespace"] == "nrp-thingsboard"
    )
    assert source_role["rules"][0]["verbs"] == ["get"]


def test_retired_persistent_workstation_owners_stay_absent() -> None:
    """Keep the retired persistent workstation launch agents and scripts deleted."""

    for relative_path in (
        "map/macos/com.ihv.map-port-forwards.plist.tpl",
        "map/macos/install.sh",
        "map/macos/run-map-port-forwards.sh",
        "mcp/scripts/install_launchagent.sh",
        "mcp/scripts/macos_bootstrap.sh",
        "mcp/scripts/ngrok_tunnel.sh",
        "mcp/scripts/uninstall_launchagent.sh",
    ):
        assert not (ROOT / relative_path).exists()


def test_local_runtime_audit_has_only_narrow_exceptions() -> None:
    """Retain credential-free proof that only the reviewed local runtime owners remain."""

    audit = json.loads(
        (
            ROOT
            / "tests/fixtures/operational_evidence/security/evidence/local-runtime-audit.json"
        ).read_text(encoding="utf-8")
    )
    assert audit["credentials_in_report"] is False
    assert audit["installed_cleanup"]["remaining_ihv_map_port_forward_processes"] == 0
    owners = {item["owner"] for item in audit["retained_local_exceptions"]}
    assert owners == {
        "sensors/chirpstack/local_archive/ and "
        "sensors/chirpstack/deploy_local_archive_watchdog.sh",
        "sensors/thingsboard/UPGRADE.md",
        "map/QGIS.md",
        "map/deployment/docker-compose.yml and mcp/Dockerfile.combined",
        "ingestion/sorter/",
        "splat/scripts/expose_nerfstudio_viewer.sh",
        "storage/macos/",
    }
    assert audit["final_repository_scan"]["unreviewed_persistent_workstation_owners"] == 0
    proof = audit["incluster_reconciliation_proof"]
    assert proof["apply"] is False
    assert proof["written_value_count"] == 0
    assert proof["credentials_in_report"] is False
