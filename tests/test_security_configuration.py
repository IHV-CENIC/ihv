"""Regression tests for checked-in portal security configuration."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read_repo_file(relative_path: str) -> str:
    """Read one repository file as UTF-8 text."""
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_public_mcp_manifest_requires_a_secret_backed_api_key() -> None:
    """Keep the canonical MCP deployment protected behind the public ingress."""
    contents = read_repo_file("mcp/k8s/mcp-gpu.yaml")
    assert "name: MCP_API_KEY" in contents
    assert "name: ihv-mcp-api-key" in contents
    assert "secretKeyRef:" in contents
    assert "tcpSocket:" in contents


def test_retired_mutable_cpu_mcp_manifest_stays_absent() -> None:
    """Do not restore the duplicate Docker Hub ``latest`` deployment."""
    assert not (ROOT / "mcp/k8s/mcp.yaml").exists()


def test_sensitive_manifests_do_not_restore_checked_in_credentials() -> None:
    """Reject the known insecure credential patterns removed by the security audit."""
    assert 'POSTGRES_PASSWORD: "@' not in read_repo_file("map/docker-compose.yml")
    assert 'POSTGRES_PASSWORD: "@' not in read_repo_file("map/k8s/postgis-pgstac.yaml")
    assert "client_secret" + ": " not in read_repo_file("notebooks/config.yaml")
    assert 'secretToken: ""' in read_repo_file("notebooks/config.yaml")
    assert "httpHeaders:" not in read_repo_file("storage/k8s/cephfs-webdav.yaml")


def test_jupyterhub_uses_current_cilogon_idp_configuration() -> None:
    """Reject the CILogon allowlist key deprecated by OAuthenticator 17.4."""

    contents = read_repo_file("notebooks/config.yaml")
    assert "      idps:" in contents
    assert "allowed_idps" not in contents
    assert "      any_allow_config: true" in contents


def test_local_map_compose_ports_bind_to_loopback() -> None:
    """Keep the developer-only map stack off non-local network interfaces."""
    contents = read_repo_file("map/docker-compose.yml")
    assert '- "127.0.0.1:5432:5432"' in contents
    assert '- "127.0.0.1:8080:8080"' in contents
    assert '- "5432:5432"' not in contents
    assert '- "8080:8080"' not in contents


def test_map_kubernetes_services_remain_cluster_internal() -> None:
    """Keep map database, STAC, and Dagster off public database-style services."""
    for relative_path in (
        "map/k8s/postgis-pgstac.yaml",
        "ingestion/dagster/k8s/dagster.yaml",
    ):
        contents = read_repo_file(relative_path)
        assert "type: LoadBalancer" not in contents
        assert "type: NodePort" not in contents
    assert not (ROOT / "map/macos/run-map-port-forwards.sh").exists()
    assert not (ROOT / "map/macos/install.sh").exists()
    assert not (ROOT / "map/macos/com.ihv.map-port-forwards.plist.tpl").exists()


def test_map_read_consumers_use_dedicated_postgres_roles() -> None:
    """Keep QGIS and stac-fastapi off the application owner credential."""
    postgis_manifest = read_repo_file("map/k8s/postgis-pgstac.yaml")
    role_job = read_repo_file("map/k8s/postgis-readonly-roles.job.yaml")
    qgis_guide = read_repo_file("map/QGIS.md")

    stac_deployment = postgis_manifest.split("name: map-stac-api", maxsplit=1)[1]
    assert "name: map-pgstac-readonly-credentials" in stac_deployment
    assert "name: map-postgis-credentials" not in stac_deployment
    assert "GRANT pgstac_read" in role_job
    assert "GRANT SELECT ON ALL TABLES IN SCHEMA gis" in role_job
    assert "default_transaction_read_only TO true" in role_job
    assert "map-postgis-readonly-credentials" in qgis_guide
    assert "`map-postgis-credentials` Secret" not in qgis_guide


def test_s3_read_consumers_do_not_receive_write_credentials() -> None:
    """Keep anonymous tiles credential-free and MCP sync on a read identity."""
    for relative_path in (
        "map/k8s/titiler.yaml",
        "mcp/k8s/reference-ingest-cronjob.yaml",
    ):
        contents = read_repo_file(relative_path)
        assert "name: s3-credentials" not in contents
        if relative_path == "map/k8s/titiler.yaml":
            assert "secretKeyRef:" not in contents
            assert "secretName:" not in contents
            assert "name: AWS_NO_SIGN_REQUEST" in contents
        else:
            assert "name: s3-readonly-credentials" in contents

    sync_script = read_repo_file("storage/scripts/sync_s3_access_secrets.sh")
    assert "\nsource " not in sync_script
    assert "s3-readonly-credentials" in sync_script
    assert "s3-readwrite-credentials" in sync_script


def test_public_write_audit_is_credential_free_and_fail_closed() -> None:
    """Retain redacted live proof for each named public data surface."""
    audit = json.loads(
        read_repo_file(
            "tests/fixtures/operational_evidence/security/evidence/public-write-access-audit.json"
        )
    )

    assert audit["credentials_in_report"] is False
    assert audit["live_secret_value_scan"]["tracked_value_matches"] == 0
    assert set(audit["services"]) == {
        "chirpstack",
        "influxdb",
        "mcp",
        "postgis",
        "s3",
        "thingsboard",
    }
    assert audit["services"]["influxdb"]["public_read_token_write_http_status"] == 403
    assert audit["services"]["postgis"]["qgis_transaction_read_only"] is True
    assert audit["services"]["s3"]["anonymous_root_list_http_status"] == 403
    assert audit["services"]["s3"]["anonymous_public_get_http_status"] == 200
    assert audit["services"]["s3"]["anonymous_public_write_http_status"] == 403


def test_runtime_secret_manifests_are_not_tracked_again() -> None:
    """Keep runtime-only Secret objects out of the repository working tree."""
    assert not (ROOT / "storage/k8s/secret-cephfs-webdav-credentials.yaml").exists()
    assert not (ROOT / "splat/k8s/secrets/gitlab-git-token-ordingj.yaml").exists()


def test_unauthenticated_nerfstudio_viewer_is_local_only() -> None:
    """Do not reintroduce public ingress resources for the viewer without auth."""
    contents = read_repo_file("splat/k8s/networking/nerfstudio-viewer.yaml")
    assert "kind: Ingress" not in contents
    assert "kind: HTTPRoute" not in contents
    assert "kind: Service" in contents
