"""Require a separate West recovery copy while preserving native writer identity."""

from pathlib import Path
import yaml


def test_west_recovery_copy_preserves_native_storage_and_verified_sources():
    """Preserve old storage and fencing while metrics follow the active replacement."""
    documents = list(yaml.safe_load_all(Path("map/k8s/postgis-west-replica.yaml").read_text()))
    certificate = next(d for d in documents if d["kind"] == "Certificate")
    cluster = next(d for d in documents if d["kind"] == "Cluster")
    service = next(d for d in documents if d["kind"] == "Service")
    assert all(d["metadata"]["namespace"] == "ihv-cenic" for d in documents)
    assert cluster["metadata"]["name"] == "map-postgis-west"
    assert cluster["metadata"]["annotations"]["cnpg.io/fencedInstances"] == '["*"]'
    spec = cluster["spec"]
    assert spec["replica"] == {"primary": "map-postgis-west", "source": "map-postgis-east"}
    assert spec["affinity"]["nodeSelector"]["topology.kubernetes.io/region"] == "us-west"
    assert spec["storage"] == {"storageClass": "rook-ceph-block", "size": "50Gi"}
    assert spec["walStorage"] == {"storageClass": "rook-ceph-block", "size": "10Gi"}
    assert "map-postgis-data" not in str(spec)
    bootstrap = spec["bootstrap"]["pg_basebackup"]
    assert bootstrap["owner"] == bootstrap["database"] == "ihv-cenic"
    assert bootstrap["secret"]["name"] == "map-postgis-regional-app"
    assert bootstrap["source"] == "map-postgis-east"
    sources = {s["name"]: s for s in spec["externalClusters"]}
    assert set(sources) == {
        "map-postgis",
        "map-postgis-west",
        "map-postgis-east",
        "map-postgis-pacific",
    }
    for name, source in sources.items():
        host = name + ("" if name == "map-postgis" else "-rw") + ".ihv-cenic.svc"
        assert source["connectionParameters"]["host"] == host
        assert source["connectionParameters"]["sslmode"] == "verify-full"
        assert source["connectionParameters"]["application_name"] == "map-postgis-west"
        assert "slotName" not in source
    assert spec["postgresql"]["parameters"]["max_slot_wal_keep_size"] == "4GB"
    assert "synchronous_standby_names" not in spec["postgresql"]["parameters"]
    cert = certificate["spec"]
    assert cert["issuerRef"]["kind"] == "Issuer"
    assert cert["issuerRef"]["name"] == "map-postgis-native-ca"
    assert spec["certificates"]["serverTLSSecret"] == cert["secretName"]
    for name in [
        "map-postgis",
        "map-postgis-west-rw",
        "map-postgis-west-r",
        "map-postgis-west-ro",
    ]:
        assert name + ".ihv-cenic.svc" in cert["dnsNames"]
    assert service["spec"]["selector"] == {
        "cnpg.io/cluster": "map-postgis-west-recovery-20261002",
        "cnpg.io/instanceRole": "primary",
    }
    monitor = next(
        d
        for d in yaml.safe_load_all(
            Path("map/k8s/postgis-regional-monitoring.yaml").read_text()
        )
        if d["kind"] == "ServiceMonitor"
    )
    assert service["metadata"]["labels"] == {
        **monitor["spec"]["selector"]["matchLabels"],
        "ihv_expected_role": "writer",
    }
