"""Keep the active replacement separate from the unavailable original writer."""

from pathlib import Path

import yaml

NAME = "map-postgis-west-recovery-20261002"
MANIFEST = Path(__file__).resolve().parents[2] / "map/k8s/postgis-west-recovery-20261002.yaml"


def test_recovery_uses_independent_claims_and_preserves_the_original_fence() -> None:
    """Require independent storage and preserve the unavailable original writer fence."""
    certificate, cluster = list(yaml.safe_load_all(MANIFEST.read_text()))
    assert certificate["kind"] == "Certificate"
    assert cluster["kind"] == "Cluster"
    assert cluster["metadata"]["name"] == NAME
    spec = cluster["spec"]
    assert spec["replica"] == {"primary": NAME, "source": "map-postgis-east"}
    assert "promotionToken" not in spec["replica"]
    original = next(
        d
        for d in yaml.safe_load_all(
            MANIFEST.with_name("postgis-west-replica.yaml").read_text()
        )
        if d["kind"] == "Cluster"
    )
    assert original["metadata"]["annotations"]["cnpg.io/fencedInstances"] == '["*"]'
    assert spec["bootstrap"]["pg_basebackup"]["source"] == "map-postgis-east"
    assert set(spec["bootstrap"]) == {"pg_basebackup"}
    assert spec["storage"] == {"storageClass": "rook-ceph-block", "size": "50Gi"}
    assert spec["walStorage"] == {"storageClass": "rook-ceph-block", "size": "10Gi"}
    assert spec["affinity"]["nodeSelector"]["topology.kubernetes.io/region"] == "us-west"
    expressions = spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"]
    excluded = {node for expression in expressions for node in expression["values"]}
    assert {"cph-blade12.humboldt.edu", "cph-blade16.humboldt.edu"} <= excluded


def test_recovery_keeps_verified_server_and_replication_trust() -> None:
    """Preserve hostname verification and existing replication identity for the active copy."""
    certificate, cluster = list(yaml.safe_load_all(MANIFEST.read_text()))
    spec = cluster["spec"]
    identity = certificate["spec"]
    assert spec["certificates"]["serverTLSSecret"] == identity["secretName"]
    assert spec["certificates"]["serverCASecret"] == identity["secretName"]
    assert spec["certificates"]["replicationTLSSecret"] == "map-postgis-native-replication"
    assert spec["certificates"]["clientCASecret"] == "map-postgis-native-replication"
    assert identity["issuerRef"]["name"] == "map-postgis-native-ca"
    assert NAME + "-rw.ihv-cenic.svc" in identity["dnsNames"]
    assert "map-postgis.ihv-cenic.svc" in identity["dnsNames"]
    assert identity["privateKey"]["rotationPolicy"] == "Always"
    east = next(e for e in spec["externalClusters"] if e["name"] == "map-postgis-east")
    assert east["connectionParameters"]["host"] == "map-postgis-east-rw.ihv-cenic.svc"
    assert east["connectionParameters"]["sslmode"] == "verify-full"
    assert east["sslKey"]["name"] == "map-postgis-native-replication"
    assert east["sslRootCert"]["name"] == "map-postgis-native-ca"


def test_original_writer_quarantine_keeps_management_access_and_spares_copies() -> None:
    """Block original-writer clients while preserving stop reconciliation and other copies."""
    path = MANIFEST.with_name("postgis-west-client-quarantine.yaml")
    policy = yaml.safe_load(path.read_text())
    assert policy["kind"] == "NetworkPolicy"
    assert policy["metadata"]["namespace"] == "ihv-cenic"
    spec = policy["spec"]
    assert spec["podSelector"] == {"matchLabels": {"cnpg.io/cluster": "map-postgis-west"}}
    assert spec["policyTypes"] == ["Ingress"]
    assert "egress" not in spec
    ports = [port for rule in spec["ingress"] for port in rule["ports"]]
    assert ports == [{"protocol": "TCP", "port": 8000}, {"protocol": "TCP", "port": 9187}]
    assert all(set(rule) == {"ports"} for rule in spec["ingress"])
