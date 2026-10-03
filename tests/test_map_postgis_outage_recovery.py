"""Keep the staged outage copy separate from authoritative writer ownership."""

from pathlib import Path

import yaml

NAME = "map-postgis-west-recovery-20261002"
MANIFEST = Path(__file__).resolve().parents[1] / "map/k8s/postgis-west-recovery-20261002.yaml"


def test_recovery_cannot_enable_writes_or_adopt_original_claims() -> None:
    """Require a fresh West standby that cannot take authoritative writer ownership."""
    certificate, cluster = list(yaml.safe_load_all(MANIFEST.read_text()))
    assert certificate["kind"] == "Certificate"
    assert cluster["kind"] == "Cluster"
    assert cluster["metadata"]["name"] == NAME
    spec = cluster["spec"]
    assert spec["replica"] == {"primary": "map-postgis-west", "source": "map-postgis-east"}
    assert spec["replica"]["primary"] != NAME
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
    """Preserve hostname verification and existing replication identity for the staged copy."""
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
