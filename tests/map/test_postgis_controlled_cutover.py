"""Check that prepared maintained files cannot route back to the retired native writer."""

import unittest
from pathlib import Path

from tests.support.k8s_manifest_support import manifest_documents

ROOT = Path("map/k8s")


class FinalManifests(unittest.TestCase):
    def test_final_roles_routes_and_retirement(self):
        """Keep clients on the replacement, with the native and original writers retired."""
        docs = []
        for name in [
            "postgis-pgstac.yaml",
            "postgis-west-recovery-20261002.yaml",
            "postgis-regional-recovery-20261116.yaml",
            "postgis-regional-monitoring.yaml",
            "postgis-source-monitoring.yaml",
            "postgis-tls-health.yaml",
        ]:
            path = ROOT / name
            docs.extend(manifest_documents(path))
        by_key = {(d["kind"], d["metadata"]["name"]): d for d in docs}
        self.assertNotIn(("StatefulSet", "map-postgis"), by_key)
        # The retired native writer's claim stays defined, so an apply never drops its data.
        claim = by_key["PersistentVolumeClaim", "map-postgis-data"]
        self.assertEqual(
            claim["spec"],
            {
                "accessModes": ["ReadWriteOnce"],
                "resources": {"requests": {"storage": "50Gi"}},
                "storageClassName": "rook-ceph-block",
            },
        )
        service = by_key["Service", "map-postgis"]["spec"]
        self.assertEqual(
            service["selector"],
            {
                "cnpg.io/cluster": "map-postgis-west-recovery-20261002",
                "cnpg.io/instanceRole": "primary",
            },
        )
        self.assertEqual(
            service["ports"], [{"name": "postgres", "port": 5432, "targetPort": 5432}]
        )
        self.assertEqual(
            by_key["PrometheusRule", "ihv-map-postgres-source"]["spec"]["groups"], []
        )
        for name in ["map-postgis-restart", "map-postgis-native-reload-health"]:
            self.assertNotIn(("CronJob", name), by_key)
        self.assertFalse((ROOT / "postgis-restart.yaml").exists())
        self.assertFalse(
            by_key["CronJob", "map-postgis-tls-health"]["spec"].get("suspend", False)
        )
        writer = "map-postgis-west-recovery-20261002"
        self.assertNotIn(("Cluster", "map-postgis-west"), by_key)
        copies = [
            "map-postgis-east-recovery-20261116",
            "map-postgis-pacific-recovery-20261116",
        ]
        for name in [writer, *copies]:
            spec = by_key["Cluster", name]["spec"]
            source = "map-postgis-east" if name == writer else writer
            self.assertEqual(spec["replica"], {"primary": writer, "source": source})
            self.assertEqual(spec["bootstrap"]["pg_basebackup"]["source"], source)
            self.assertIn(name, {s["name"] for s in spec["externalClusters"]})
            self.assertNotIn("synchronous_standby_names", spec["postgresql"]["parameters"])
            self.assertEqual(spec["postgresql"]["parameters"]["max_slot_wal_keep_size"], "4GB")
        self.assertEqual(
            by_key["Service", "map-postgis-west-metrics"]["spec"]["selector"],
            {"cnpg.io/cluster": writer, "cnpg.io/instanceRole": "primary"},
        )
        self.assertEqual(
            by_key["Service", "map-postgis-west-metrics"]["metadata"]["labels"][
                "ihv_expected_role"
            ],
            "writer",
        )


if __name__ == "__main__":
    unittest.main()
