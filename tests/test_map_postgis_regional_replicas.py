"""Guard storage independence and preserved application identity in Map replicas."""

from pathlib import Path

import yaml


def test_regional_copies_preserve_source_identity_without_synchronous_dependency():
    """Require independent regional storage and streaming from the active replacement."""
    documents = list(
        yaml.safe_load_all(Path("map/k8s/postgis-regional-replicas.yaml").read_text())
    )
    assert len(documents) == 2
    classes = set()
    regions = set()
    for document in documents:
        spec = document["spec"]
        assert not spec["affinity"].get("tolerations")
        assert document["metadata"]["namespace"] == "ihv-cenic"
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
        source = spec["externalClusters"][0]
        assert source["connectionParameters"]["sslmode"] == "verify-full"
        assert source["connectionParameters"]["user"] == "streaming_replica"
        assert "slotName" not in source
        assert source["sslRootCert"]["key"] == "tls.crt"
        parameters = spec["postgresql"]["parameters"]
        assert "synchronous_standby_names" not in parameters
        assert parameters["max_slot_wal_keep_size"] == "4GB"
        assert spec["storage"]["storageClass"] == spec["walStorage"]["storageClass"]
        classes.add(spec["storage"]["storageClass"])
        regions.add(spec["affinity"]["nodeSelector"]["topology.kubernetes.io/region"])
    assert classes == {"rook-ceph-block-east", "rook-ceph-block-pacific"}
    assert regions == {"us-east", "pacific"}


def test_peer_sources_use_verified_regional_endpoints_without_changing_writer():
    """Keep alternate replication routes independent from the canonical writer Service."""
    documents = list(
        yaml.safe_load_all(Path("map/k8s/postgis-regional-replicas.yaml").read_text())
    )
    names = {document["metadata"]["name"] for document in documents}
    for document in documents:
        name = document["metadata"]["name"]
        spec = document["spec"]
        peer_names = names | {"map-postgis-west", "map-postgis-west-recovery-20261002"}
        sources = {source["name"]: source for source in spec["externalClusters"]}
        assert set(sources) == {"map-postgis", *peer_names}
        assert spec["replica"] == {
            "primary": "map-postgis-west-recovery-20261002",
            "source": "map-postgis-west-recovery-20261002",
        }
        for peer_name in peer_names:
            peer = sources[peer_name]
            parameters = peer["connectionParameters"]
            assert parameters["host"] == peer_name + "-rw.ihv-cenic.svc"
            assert parameters["application_name"] == name
            assert parameters["sslmode"] == "verify-full"
            assert parameters["user"] == "streaming_replica"
            assert "slotName" not in peer
            for field in ("sslKey", "sslCert", "sslRootCert"):
                assert peer[field] == sources["map-postgis"][field]
