"""Ensure a regional mount failure cannot block the other metadata snapshot job."""

from pathlib import Path

import yaml

from tests.support.influx_runtime_test_support import assert_central_backup_placement
from tests.support.k8s_manifest_support import pod_spec_of


ROOT = Path(__file__).resolve().parents[4]


def test_metadata_jobs_have_independent_regional_mount_dependencies() -> None:
    """A missing Central mount must not prevent the West job from starting."""
    runtime = ROOT / "sensors/influxdb/runtime"
    jobs = [
        yaml.safe_load(path.read_text())
        for path in runtime.glob("influxdb-metadata-snapshot*.yaml")
    ]
    assert len(jobs) == 2
    claims = set()
    names = set()
    for job in jobs:
        names.add(job["metadata"]["name"])
        pod = pod_spec_of(job)
        container = pod["containers"][0]
        assert len(pod["volumes"]) == 1
        assert len(container["volumeMounts"]) == 1
        claim = pod["volumes"][0]["persistentVolumeClaim"]["claimName"]
        claims.add(claim)
        env = {item["name"]: item.get("value") for item in container["env"]}
        assert env["DESTS"] == container["volumeMounts"][0]["mountPath"]
        assert env["RETAIN"] == "192"
        assert container["command"] == [
            "python",
            "-m",
            "sensors.influxdb.runtime.snapshot_metadata",
        ]
        if claim == "influx-backup":
            assert pod["nodeSelector"] == {"topology.kubernetes.io/region": "us-west"}
        else:
            # Bound missed-start counting after long maintenance.
            assert job["spec"]["suspend"] is False
            assert 10 <= job["spec"]["startingDeadlineSeconds"] <= 15 * 60
            assert_central_backup_placement(job)
    assert claims == {"influx-backup", "influx-backup-central"}
    assert names == {"influxdb-metadata-snapshot", "influxdb-metadata-snapshot-central"}
