"""Guard canonical endpoint identity and shared replication trust before failover routing."""

import json
from pathlib import Path

import yaml

K8S = Path(__file__).resolve().parents[2] / "map/k8s"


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


def test_stac_outage_reads_do_not_change_writer_ownership() -> None:
    """Permit replica search without cache writes, weak TLS, or writer promotion."""
    resources = list(yaml.safe_load_all((K8S / "postgis-pgstac.yaml").read_text()))
    deployment = next(
        item
        for item in resources
        if item["kind"] == "Deployment" and item["metadata"]["name"] == "map-stac-api"
    )
    pod = deployment["spec"]["template"]["spec"]
    assert pod["nodeSelector"] == {"topology.kubernetes.io/region": "us-east"}
    container = pod["containers"][0]
    env = {item["name"]: item["value"] for item in container["env"]}
    assert env["PGHOST"] == "map-postgis-east-rw.ihv-cenic.svc"
    settings = json.loads(env["SERVER_SETTINGS"])
    assert settings["pgstac.readonly"] == "true"
    assert settings["default_transaction_read_only"] == "on"
    assert settings["search_path"] == "pgstac,public"
    assert container["envFrom"] == [{"secretRef": {"name": "map-pgstac-readonly-credentials"}}]
    assert env["PGSSLMODE"] == "verify-full"
    mount = next(item for item in container["volumeMounts"] if item["name"] == "db-ca")
    assert mount["readOnly"] is True
    assert env["PGSSLROOTCERT"] == mount["mountPath"] + "/tls.crt"
    volume = next(item for item in pod["volumes"] if item["name"] == "db-ca")
    assert volume["secret"]["secretName"] == "map-postgis-native-ca"
    assert volume["secret"]["items"] == [{"key": "tls.crt", "path": "tls.crt"}]
    assert container["readinessProbe"]["httpGet"]["path"] == "/collections"
    assert container["livenessProbe"]["httpGet"]["path"] == "/"
    service = next(
        item
        for item in resources
        if item["kind"] == "Service" and item["metadata"]["name"] == "map-postgis"
    )
    assert service["spec"]["selector"] == {
        "cnpg.io/cluster": "map-postgis-west-recovery-20261002",
        "cnpg.io/instanceRole": "primary",
    }
    native = next(item for item in resources if item["kind"] == "StatefulSet")
    assert native["spec"]["replicas"] == 0
