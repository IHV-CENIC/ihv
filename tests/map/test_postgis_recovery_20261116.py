"""Keep recovery replicas on new claims while preserving writer and client identity."""

import copy
from pathlib import Path

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource


ROOT = Path("map/k8s")
# service-01 hit ENFILE ("too many open files in system") from December 15, 2026.
HELD_EAST_HOST = "service-01.nrp.mghpcc.org"


def _host_terms(affinity):
    """Return the hostname In expressions of a Cluster affinity."""
    terms = affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
    return [
        expression
        for term in terms["nodeSelectorTerms"]
        for expression in term["matchExpressions"]
        if expression["key"] == "kubernetes.io/hostname" and expression["operator"] == "In"
    ]


def _without_held_east_host(affinity):
    """Return a copy of an affinity without the held East host in its In lists."""
    result = copy.deepcopy(affinity)
    for expression in _host_terms(result):
        hosts = expression["values"]
        expression["values"] = [host for host in hosts if host != HELD_EAST_HOST]
    return result


def test_recovery_uses_independent_claims_and_the_current_writer():
    """A replacement follows the current writer without reusing a divergent claim."""
    old = manifest_documents(ROOT / "postgis-regional-recovery-20261012.yaml")
    new = manifest_documents(ROOT / "postgis-regional-recovery-20261116.yaml")
    writer = manifest_resource(
        manifest_documents(ROOT / "postgis-west-recovery-20261002.yaml"), "Cluster"
    )
    assert len(new) == 2
    for retained, replacement in zip(old, new):
        region = retained["metadata"]["labels"]["ihv-storage-region"]
        assert replacement["metadata"]["name"] == f"map-postgis-{region}-recovery-20261116"
        assert replacement["metadata"]["name"] != retained["metadata"]["name"]
        assert retained["metadata"]["annotations"]["cnpg.io/reconciliationLoop"] == "disabled"
        assert "annotations" not in replacement["metadata"]
        spec = replacement["spec"]
        assert "volumeName" not in spec["storage"]
        assert "dataSource" not in spec["storage"]
        assert (
            spec["bootstrap"]["pg_basebackup"]["source"]
            == "map-postgis-west-recovery-20261002"
        )
        assert spec["replica"] == {
            "primary": "map-postgis-west-recovery-20261002",
            "source": "map-postgis-west-recovery-20261002",
        }
        for field in ("certificates", "resources", "storage", "walStorage", "postgresql"):
            assert spec[field] == retained["spec"][field]
        expected_affinity = retained["spec"]["affinity"]
        if region == "east":
            expected_affinity = _without_held_east_host(expected_affinity)
        assert spec["affinity"] == expected_affinity
        # A replacement keeps the retained image until it moves to the writer's archive image.
        assert spec["imageName"] in {
            retained["spec"]["imageName"],
            writer["spec"]["imageName"],
        }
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
            assert source["connectionParameters"]["sslmode"] == "verify-full"


def test_east_copy_avoids_the_host_whose_file_table_is_full():
    """Keep the East copy at MGHPCC, next to East Ceph, but off service-01."""
    documents = manifest_documents(ROOT / "postgis-regional-recovery-20261116.yaml")
    east = manifest_resource(documents, "Cluster", "map-postgis-east-recovery-20261116")
    affinity = east["spec"]["affinity"]
    assert affinity["nodeSelector"]["topology.kubernetes.io/region"] == "us-east"
    assert [expression["values"] for expression in _host_terms(affinity)] == [
        ["service-02.nrp.mghpcc.org"]
    ]
    assert east["spec"]["storage"]["storageClass"] == "rook-ceph-block-east"


def test_east_copy_reads_the_wal_that_the_writer_no_longer_keeps():
    """Let the East copy catch up from the writer's WAL archive after a long outage."""
    writer = manifest_resource(
        manifest_documents(ROOT / "postgis-west-recovery-20261002.yaml"), "Cluster"
    )
    archive = writer["spec"]["backup"]["barmanObjectStore"]
    documents = manifest_documents(ROOT / "postgis-regional-recovery-20261116.yaml")
    east = manifest_resource(documents, "Cluster", "map-postgis-east-recovery-20261116")
    sources = {source["name"]: source for source in east["spec"]["externalClusters"]}
    source = sources[east["spec"]["replica"]["source"]]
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
