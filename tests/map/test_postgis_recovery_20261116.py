"""Keep recovery replicas on new claims while preserving writer and client identity."""

from pathlib import Path

import pytest

from tests.support.image_pin_support import assert_pinned
from tests.support.k8s_manifest_support import manifest_documents, manifest_resource


ROOT = Path("map/k8s")
REGIONS = {
    "east": ("us-east", "rook-ceph-block-east"),
    "pacific": ("pacific", "rook-ceph-block-pacific"),
}


def _host_terms(affinity):
    """Return the hostname In expressions of a Cluster affinity."""
    terms = affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
    return [
        expression
        for term in terms["nodeSelectorTerms"]
        for expression in term["matchExpressions"]
        if expression["key"] == "kubernetes.io/hostname" and expression["operator"] == "In"
    ]


def _copies():
    """Return the November 16 copies by their storage region."""
    documents = manifest_documents(ROOT / "postgis-regional-recovery-20261116.yaml")
    assert len(documents) == 2
    return {item["metadata"]["labels"]["ihv-storage-region"]: item for item in documents}


def test_recovery_uses_independent_claims_and_the_current_writer():
    """A replacement follows the current writer on fresh claims in its own region."""
    copies = _copies()
    writer = manifest_resource(
        manifest_documents(ROOT / "postgis-west-recovery-20261002.yaml"), "Cluster"
    )
    assert set(copies) == set(REGIONS)
    for region, replacement in copies.items():
        node_region, storage_class = REGIONS[region]
        assert replacement["metadata"]["name"] == f"map-postgis-{region}-recovery-20261116"
        assert replacement["metadata"]["namespace"] == "ihv-cenic"
        assert "annotations" not in replacement["metadata"]
        spec = replacement["spec"]
        assert "volumeName" not in spec["storage"]
        assert "dataSource" not in spec["storage"]
        assert spec["storage"]["storageClass"] == storage_class
        assert spec["walStorage"]["storageClass"] == storage_class
        assert spec["affinity"]["nodeSelector"]["topology.kubernetes.io/region"] == node_region
        assert not spec["affinity"].get("tolerations")
        assert spec["bootstrap"]["pg_basebackup"] == {
            "source": "map-postgis-west-recovery-20261002",
            "database": "ihv-cenic",
            "owner": "ihv-cenic",
            "secret": {"name": "map-postgis-regional-app"},
        }
        assert spec["replica"] == {
            "primary": "map-postgis-west-recovery-20261002",
            "source": "map-postgis-west-recovery-20261002",
        }
        # A replacement keeps the upstream image until it moves to the writer's archive image.
        if spec["imageName"] != writer["spec"]["imageName"]:
            assert_pinned(spec["imageName"], "postgis/postgis", r"18-3\.6-alpine")
        assert spec["instances"] == 1
        assert spec["enablePDB"] is True
        aliases = spec["managed"]["services"]["additional"]
        assert {entry["serviceTemplate"]["metadata"]["name"] for entry in aliases} == {
            f"map-postgis-{region}-{role}" for role in ("rw", "r", "ro")
        }
        for source in spec["externalClusters"]:
            if source["name"].endswith("recovery-20261116"):
                peer_region = source["name"].split("-")[2]
                assert (
                    source["connectionParameters"]["host"]
                    == f"map-postgis-{peer_region}-rw.ihv-cenic.svc"
                )


def test_copies_keep_regional_identity_and_stream_without_a_synchronous_dependency():
    """Preserve TLS and replication identity, and bound the WAL that a slot can hold."""
    copies = _copies()
    for region, replacement in copies.items():
        spec = replacement["spec"]
        assert spec["certificates"] == {
            "serverTLSSecret": f"map-postgis-{region}-regional-server",
            "serverCASecret": f"map-postgis-{region}-regional-server",
            "clientCASecret": "map-postgis-native-replication",
            "replicationTLSSecret": "map-postgis-native-replication",
        }
        parameters = spec["postgresql"]["parameters"]
        assert "synchronous_standby_names" not in parameters
        assert parameters["max_slot_wal_keep_size"] == "4GB"
        for source in spec["externalClusters"]:
            connection = source["connectionParameters"]
            assert connection["sslmode"] == "verify-full"
            assert connection["user"] == "streaming_replica"
            assert connection["application_name"] == f"map-postgis-{region}"
            assert "slotName" not in source
            assert source["sslRootCert"] == {"name": "map-postgis-native-ca", "key": "tls.crt"}
    east, pacific = copies["east"]["spec"], copies["pacific"]["spec"]
    for field in ("resources", "postgresql"):
        assert east[field] == pacific[field], field
    for field in ("storage", "walStorage"):
        assert east[field]["size"] == pacific[field]["size"], field


def test_east_copy_runs_on_any_east_node_outside_the_registry_profile():
    """Let the East copy use any us-east node, prefer MGHPCC, and avoid service-01."""
    documents = manifest_documents(ROOT / "postgis-regional-recovery-20261116.yaml")
    east = manifest_resource(documents, "Cluster", "map-postgis-east-recovery-20261116")
    affinity = east["spec"]["affinity"]
    assert affinity["nodeSelector"]["topology.kubernetes.io/region"] == "us-east"
    assert _host_terms(affinity) == []
    required = affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
    [not_in] = [
        expression
        for term in required["nodeSelectorTerms"]
        for expression in term["matchExpressions"]
        if expression["operator"] == "NotIn"
    ]
    assert "service-01.nrp.mghpcc.org" in not_in["values"]
    [preferred] = affinity["nodeAffinity"]["preferredDuringSchedulingIgnoredDuringExecution"]
    assert preferred["preference"]["matchExpressions"] == [
        {"key": "topology.kubernetes.io/zone", "operator": "In", "values": ["mghpcc"]}
    ]
    assert east["spec"]["storage"]["storageClass"] == "rook-ceph-block-east"


@pytest.mark.parametrize(
    "copy", ["map-postgis-east-recovery-20261116", "map-postgis-pacific-recovery-20261116"]
)
def test_copy_reads_the_wal_that_the_writer_no_longer_keeps(copy):
    """Let each regional copy catch up from the writer's WAL archive after a long outage."""
    writer = manifest_resource(
        manifest_documents(ROOT / "postgis-west-recovery-20261002.yaml"), "Cluster"
    )
    archive = writer["spec"]["backup"]["barmanObjectStore"]
    documents = manifest_documents(ROOT / "postgis-regional-recovery-20261116.yaml")
    cluster = manifest_resource(documents, "Cluster", copy)
    sources = {source["name"]: source for source in cluster["spec"]["externalClusters"]}
    source = sources[cluster["spec"]["replica"]["source"]]
    assert source["barmanObjectStore"] == {
        "destinationPath": archive["destinationPath"],
        "endpointURL": archive["endpointURL"],
        "s3Credentials": archive["s3Credentials"],
        "serverName": writer["metadata"]["name"],
        "wal": {"maxParallel": 2},
    }
    assert source["connectionParameters"]["sslmode"] == "verify-full"


def test_west_fence_preserves_the_current_writer_and_fresh_standby():
    """Keep only the retained divergent instance stopped during native replacement."""
    documents = manifest_documents(ROOT / "postgis-west-recovery-20261002.yaml")
    cluster = manifest_resource(documents, "Cluster")
    assert cluster["metadata"]["annotations"] == {
        "cnpg.io/fencedInstances": '["map-postgis-west-recovery-20261002-2"]'
    }
    assert cluster["spec"]["instances"] == 2
    assert cluster["spec"]["replica"]["primary"] == "map-postgis-west-recovery-20261002"
