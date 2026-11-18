"""Keep recovery replicas on new claims while preserving writer and client identity."""

from pathlib import Path

import yaml


ROOT = Path("map/k8s")


def test_recovery_uses_independent_claims_and_the_current_writer():
    """A replacement follows the current writer without reusing a divergent claim."""
    old = list(
        yaml.safe_load_all((ROOT / "postgis-regional-recovery-20261012.yaml").read_text())
    )
    new = list(
        yaml.safe_load_all((ROOT / "postgis-regional-recovery-20261116.yaml").read_text())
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
            "imageName",
        ):
            assert spec[field] == retained["spec"][field]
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
    documents = list(
        yaml.safe_load_all((ROOT / "postgis-west-recovery-20261002.yaml").read_text())
    )
    cluster = next(d for d in documents if d["kind"] == "Cluster")
    assert cluster["metadata"]["annotations"] == {
        "cnpg.io/fencedInstances": '["map-postgis-west-recovery-20261002-2"]'
    }
    assert cluster["spec"]["instances"] == 2
    assert cluster["spec"]["replica"]["primary"] == "map-postgis-west-recovery-20261002"
