"""Keep recovery replicas on new claims while preserving writer and client identity."""

from pathlib import Path

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource


ROOT = Path("map/k8s")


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
        for field in (
            "certificates",
            "resources",
            "storage",
            "walStorage",
            "affinity",
            "postgresql",
        ):
            assert spec[field] == retained["spec"][field]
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


def test_west_fence_preserves_the_current_writer_and_fresh_standby():
    """Keep only the retained divergent instance stopped during native replacement."""
    documents = manifest_documents(ROOT / "postgis-west-recovery-20261002.yaml")
    cluster = manifest_resource(documents, "Cluster")
    assert cluster["metadata"]["annotations"] == {
        "cnpg.io/fencedInstances": '["map-postgis-west-recovery-20261002-2"]'
    }
    assert cluster["spec"]["instances"] == 2
    assert cluster["spec"]["replica"]["primary"] == "map-postgis-west-recovery-20261002"
