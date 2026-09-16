"""Guard canonical endpoint identity and shared replication trust before failover routing."""

from pathlib import Path

import yaml

K8S = Path(__file__).resolve().parents[1] / "map/k8s"


def test_replica_server_identities_cover_the_existing_writer_endpoint() -> None:
    """Require both promoted destinations to retain full hostname verification."""
    certificates = {
        item["metadata"]["name"]: item
        for item in yaml.safe_load_all(
            (K8S / "postgis-regional-server-certificates.yaml").read_text()
        )
    }
    replicas = list(yaml.safe_load_all((K8S / "postgis-regional-replicas.yaml").read_text()))
    assert len(certificates) == len(replicas) == 2
    for replica in replicas:
        cluster = replica["metadata"]["name"]
        references = replica["spec"]["certificates"]
        certificate = certificates[references["serverTLSSecret"]]
        spec = certificate["spec"]
        assert certificate["metadata"]["namespace"] == replica["metadata"]["namespace"]
        assert references["serverCASecret"] == spec["secretName"]
        assert spec["secretName"] != cluster + "-server"  # Preserve CNPG-owned secrets.
        required_names = {
            base + suffix
            for base in ("map-postgis", *(cluster + "-" + role for role in ("rw", "r", "ro")))
            for suffix in ("", ".ihv-cenic", ".ihv-cenic.svc", ".ihv-cenic.svc.cluster.local")
        }
        assert set(spec["dnsNames"]) == required_names
        assert spec["issuerRef"] == {
            "name": "map-postgis-native-ca",
            "kind": "Issuer",
            "group": "cert-manager.io",
        }
        assert not spec.get("isCA", False)
        assert set(spec["usages"]) == {"digital signature", "server auth"}
        assert spec["privateKey"]["rotationPolicy"] == "Always"
        assert spec["secretTemplate"]["labels"]["cnpg.io/reload"] == "true"


def test_replication_trust_accepts_existing_peers_after_promotion() -> None:
    """Keep client trust distinct from server identity and reload renewed credentials."""
    certificates = {
        item["metadata"]["name"]: item["spec"]
        for item in yaml.safe_load_all(
            (K8S / "postgis-regional-certificates.yaml").read_text()
        )
        if item["kind"] == "Certificate"
    }
    for replica in yaml.safe_load_all((K8S / "postgis-regional-replicas.yaml").read_text()):
        refs = replica["spec"]["certificates"]
        client = certificates[refs["replicationTLSSecret"]]
        assert refs["clientCASecret"] == client["secretName"]
        assert client["commonName"] == "streaming_replica"
        assert set(client["usages"]) == {"digital signature", "client auth"}
        assert client["issuerRef"]["name"] == "map-postgis-native-ca"
        assert client["secretTemplate"]["labels"]["cnpg.io/reload"] == "true"
        assert refs["serverTLSSecret"] != refs["replicationTLSSecret"]
