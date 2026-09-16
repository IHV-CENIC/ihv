"""Check physical recovery compatibility, independent storage, and trusted replica routes."""

from pathlib import Path
import yaml


def documents(name):
    return list(yaml.safe_load_all(Path("yolo/k8s/" + name).read_text()))


def test_regions_keep_source_as_only_writer_with_independent_storage():
    clusters = documents("cvat-postgres-regional-replicas.yaml")
    assert len(clusters) == 2
    seen = set()
    for cluster in clusters:
        spec = cluster["spec"]
        region = cluster["metadata"]["labels"]["ihv-storage-region"]
        seen.add(region)
        assert spec["replica"] == {"primary": "cvat-postgresql", "source": "cvat-postgresql"}
        assert spec["bootstrap"]["pg_basebackup"] == {
            "source": "cvat-postgresql",
            "database": "cvat",
            "owner": "cvat",
            "secret": {"name": "cvat-postgres-regional-app"},
        }
        assert (
            spec["storage"]["storageClass"]
            == spec["walStorage"]["storageClass"]
            == "rook-ceph-block-" + region
        )
        assert (
            spec["affinity"]["nodeSelector"]["topology.kubernetes.io/region"]
            == {"east": "us-east", "pacific": "pacific"}[region]
        )
        parameters = spec["postgresql"]["parameters"]
        assert "synchronous_standby_names" not in parameters
        for name, minimum in {
            "max_connections": 100,
            "max_worker_processes": 8,
            "max_wal_senders": 16,
            "max_prepared_transactions": 0,
            "max_locks_per_transaction": 64,
        }.items():
            assert int(parameters[name]) >= minimum
        assert parameters["max_slot_wal_keep_size"] == "1GB"
        assert spec["postgresUID"] == spec["postgresGID"] == 1001
        assert spec["imageName"].endswith(
            "@sha256:6929ae35659e82c015176ce3683e7e9e8a2953cad33cebc8e009f880ded3f635"
        )
    assert seen == {"east", "pacific"}


def test_replication_routes_and_server_certificates_share_trust():
    certificates = {
        c["metadata"]["name"]: c["spec"]
        for c in documents("cvat-postgres-regional-server-certificates.yaml")
    }
    for cluster in documents("cvat-postgres-regional-replicas.yaml"):
        spec = cluster["spec"]
        name = cluster["metadata"]["name"]
        cert = certificates[spec["certificates"]["serverTLSSecret"]]
        assert cert["issuerRef"]["name"] == "cvat-postgres-ca"
        assert "cvat-postgresql.ihv-cenic.svc" in cert["dnsNames"]
        assert name + "-rw.ihv-cenic.svc" in cert["dnsNames"]
        assert cert["secretTemplate"]["labels"]["cnpg.io/reload"] == "true"
        assert {s["name"] for s in spec["externalClusters"]} == {
            "cvat-postgresql",
            "cvat-postgres-east",
            "cvat-postgres-pacific",
        }
        for source in spec["externalClusters"]:
            connection = source["connectionParameters"]
            assert connection["sslmode"] == "verify-full"
            assert connection["user"] == "streaming_replica"
            assert connection["application_name"] == name
            assert "slotName" not in source
            assert source["sslRootCert"] == {"name": "cvat-postgres-ca", "key": "tls.crt"}
            assert source["sslCert"] == {"name": "cvat-postgres-replication", "key": "tls.crt"}
            assert source["sslKey"] == {"name": "cvat-postgres-replication", "key": "tls.key"}
