"""Require a separate West recovery copy while preserving native writer identity."""

from pathlib import Path

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource


def test_west_recovery_copy_preserves_native_storage_and_verified_sources():
    """Preserve old storage and fencing while metrics follow the active replacement."""
    documents = manifest_documents(Path("map/k8s/postgis-west-replica.yaml"))
    certificate = manifest_resource(documents, "Certificate")
    cluster = manifest_resource(documents, "Cluster")
    service = manifest_resource(documents, "Service")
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
    monitor = manifest_resource(
        Path("map/k8s/postgis-regional-monitoring.yaml"), "ServiceMonitor"
    )
    assert service["metadata"]["labels"] == {
        **monitor["spec"]["selector"]["matchLabels"],
        "ihv_expected_role": "writer",
    }
