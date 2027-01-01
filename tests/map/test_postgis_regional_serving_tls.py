"""Guard canonical endpoint identity and shared replication trust before failover routing."""

import json
from pathlib import Path

from tests.support.k8s_manifest_support import (
    assert_prefers_west_in_north_america,
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)

K8S = Path(__file__).resolve().parents[2] / "map/k8s"


def test_replica_server_identities_cover_the_existing_writer_endpoint() -> None:
    """Require both promoted destinations to retain full hostname verification."""
    certificates = {
        item["metadata"]["name"]: item
        for item in manifest_documents(K8S / "postgis-regional-server-certificates.yaml")
    }
    replicas = manifest_documents(K8S / "postgis-regional-recovery-20261116.yaml")
    assert len(certificates) == len(replicas) == 2
    for replica in replicas:
        # The managed aliases keep the original regional names, so the identity covers them.
        cluster = "map-postgis-" + replica["metadata"]["labels"]["ihv-storage-region"]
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
        for item in manifest_documents(K8S / "postgis-regional-certificates.yaml")
        if item["kind"] == "Certificate"
    }
    for replica in manifest_documents(K8S / "postgis-regional-recovery-20261116.yaml"):
        refs = replica["spec"]["certificates"]
        client = certificates[refs["replicationTLSSecret"]]
        assert refs["clientCASecret"] == client["secretName"]
        assert client["commonName"] == "streaming_replica"
        assert set(client["usages"]) == {"digital signature", "client auth"}
        assert client["issuerRef"]["name"] == "map-postgis-native-ca"
        assert client["secretTemplate"]["labels"]["cnpg.io/reload"] == "true"
        assert refs["serverTLSSecret"] != refs["replicationTLSSecret"]


def test_stac_reads_west_standby_without_changing_writer_ownership() -> None:
    """Keep public catalog reads on the West standby with TLS and read-only settings.

    The API Pod prefers us-west, near that standby, and can run in another North America
    region when West has no room.
    """
    resources = manifest_documents(K8S / "postgis-pgstac/postgis-pgstac.yaml")
    deployment = manifest_resource(resources, "Deployment", "map-stac-api")
    pod = pod_spec_of(deployment)
    assert_prefers_west_in_north_america(pod)
    container = pod["containers"][0]
    env = {item["name"]: item["value"] for item in container["env"]}
    assert env["PGHOST"] == "map-postgis-west-recovery-20261002-ro.ihv-cenic.svc"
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
    service = manifest_resource(resources, "Service", "map-postgis")
    assert service["spec"]["selector"] == {
        "cnpg.io/cluster": "map-postgis-west-recovery-20261002",
        "cnpg.io/instanceRole": "primary",
    }
    assert not [item for item in resources if item["kind"] == "StatefulSet"]
