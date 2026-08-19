"""Regression tests for checked-in portal security configuration."""

from __future__ import annotations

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
    """Keep map database, STAC, and Dagster access behind local port-forwards."""
    for relative_path in (
        "map/k8s/postgis-pgstac.yaml",
        "map/k8s/dagster.yaml",
    ):
        contents = read_repo_file(relative_path)
        assert "type: LoadBalancer" not in contents
        assert "type: NodePort" not in contents
    port_forward_script = read_repo_file("map/macos/run-map-port-forwards.sh")
    assert (
        'MAP_PORT_FORWARD_ADDRESS="${MAP_PORT_FORWARD_ADDRESS:-127.0.0.1}"'
        in port_forward_script
    )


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
