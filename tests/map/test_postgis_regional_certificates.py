"""Check tenant scope and TLS identity separation for Map PostgreSQL replication."""

from pathlib import Path

from tests.support.k8s_manifest_support import manifest_documents

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "map/k8s/postgis-regional-certificates.yaml"


def test_replication_certificates_use_only_namespace_owned_issuers() -> None:
    """Keep the certificate chain within the authorized application namespace."""
    documents = manifest_documents(MANIFEST)
    issuers = {item["metadata"]["name"] for item in documents if item["kind"] == "Issuer"}
    certificates = [item for item in documents if item["kind"] == "Certificate"]
    assert len(certificates) == 3
    for item in documents:
        assert item["apiVersion"] == "cert-manager.io/v1"
        assert item["kind"] in {"Issuer", "Certificate"}
        assert item["metadata"]["namespace"] == "ihv-cenic"
    for certificate in certificates:
        reference = certificate["spec"]["issuerRef"]
        assert reference["kind"] == "Issuer"
        assert reference["name"] in issuers
        assert reference["group"] == "cert-manager.io"


def test_server_and_replication_client_have_separate_tls_identities() -> None:
    """Prevent a client identity from becoming a server or certificate authority."""
    certificates = {
        item["metadata"]["name"]: item["spec"]
        for item in manifest_documents(MANIFEST)
        if item["kind"] == "Certificate"
    }
    ca = certificates["map-postgis-native-ca"]
    server = certificates["map-postgis-native-server"]
    client = certificates["map-postgis-native-replication"]
    assert len({item["secretName"] for item in certificates.values()}) == 3
    assert ca["isCA"] is True
    assert set(ca["usages"]) == {"cert sign", "crl sign"}
    assert "map-postgis.ihv-cenic.svc" in server["dnsNames"]
    assert client["commonName"] == "streaming_replica"
    assert set(server["usages"]) == {"digital signature", "server auth"}
    assert set(client["usages"]) == {"digital signature", "client auth"}
    for leaf in (server, client):
        assert not leaf.get("isCA", False)
        assert leaf["privateKey"]["rotationPolicy"] == "Always"
        assert leaf["issuerRef"]["name"] == "map-postgis-native-ca"
