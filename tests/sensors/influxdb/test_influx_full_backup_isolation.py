"""Exercise independent regional backup jobs and their published backup contract."""

from pathlib import Path
import gzip
import os
import shutil
import subprocess

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST as NODE_MANIFEST
from k8s.nodes.cluster_node_exclusions import load_manifest
from tests.support.influx_runtime_test_support import assert_central_backup_placement
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable


ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "sensors/influxdb/full-backup.yaml"


def jobs():
    """Load the full-backup jobs from their deployment bundle."""
    return yaml.safe_load(MANIFEST.read_text())["items"]


def test_full_backup_jobs_have_independent_pvc_dependencies():
    """Each regional full backup can run with only its own claim mounted."""
    items = jobs()
    assert len(items) == 3
    claims = set()
    scripts = set()
    for item in items:
        pod = pod_spec_of(item)
        assert len(pod["volumes"]) == 1
        claim = pod["volumes"][0]["persistentVolumeClaim"]["claimName"]
        claims.add(claim)
        container = pod["containers"][0]
        assert len(container["volumeMounts"]) == 1
        scripts.add(container["args"][0])
        if claim == "influx-backup":
            assert pod["nodeSelector"] == {"topology.kubernetes.io/region": "us-west"}
            excluded = pod["affinity"]["nodeAffinity"][
                "requiredDuringSchedulingIgnoredDuringExecution"
            ]["nodeSelectorTerms"][0]["matchExpressions"]
            assert excluded == [
                {
                    "key": "kubernetes.io/hostname",
                    "operator": "NotIn",
                    "values": load_manifest(NODE_MANIFEST)["profiles"][
                        "influx-full-backup-west"
                    ],
                }
            ]
        elif claim == "influx-backup-central":
            assert_central_backup_placement(item)
        else:
            # The claim is South-East Ceph RBD, so either Georgia Tech host outside the list.
            assert pod["nodeSelector"] == {
                "kubernetes.io/arch": "amd64",
                "topology.kubernetes.io/region": "us-east",
                "topology.kubernetes.io/zone": "gatech",
            }
            assert "tolerations" not in pod
            assert pod["affinity"]["nodeAffinity"][
                "requiredDuringSchedulingIgnoredDuringExecution"
            ]["nodeSelectorTerms"] == [
                {
                    "matchExpressions": [
                        {
                            "key": "kubernetes.io/hostname",
                            "operator": "NotIn",
                            "values": load_manifest(NODE_MANIFEST)["profiles"][
                                "core-services"
                            ],
                        }
                    ]
                }
            ]
            assert not pod["automountServiceAccountToken"]
            env = {entry["name"]: entry.get("value") for entry in container["env"]}
            assert env["BACKUP_ROOT"] == "/backup/south-east-archives"
            assert item["spec"]["schedule"] == "17 4 * * *"
            assert item["spec"]["timeZone"] == "Etc/UTC"
    assert claims == {"influx-backup", "influx-backup-central", "influxdb-standby-data"}
    assert len(scripts) == 1


@pytest.mark.parametrize("mode", ["valid", "zero_bolt", "broken_gzip", "failed_command"])
def test_full_backup_publishes_only_verified_data(tmp_path, mode):
    """Reject invalid backups without publishing or pruning the last good copy."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for command in ("mv", "find"):
        executable = shutil.which("g" + command) or shutil.which(command)
        (bin_dir / command).symlink_to(executable)
    fake = bin_dir / "influx"
    write_executable(
        fake,
        "#!/usr/bin/env python3\n"
        "import sys,os,pathlib,gzip\n"
        "p=pathlib.Path(sys.argv[2]);mode=os.environ['TEST_MODE']\n"
        "if mode=='failed_command':sys.exit(1)\n"
        "(p/'test.manifest').write_text('{}')\n"
        "(p/'test.sqlite.gz').write_bytes(gzip.compress(b'sqlite'))\n"
        "payload=b'\\0'*8192 if mode=='zero_bolt' else b'x'*8192\n"
        "(p/'test.bolt.gz').write_bytes(gzip.compress(payload))\n"
        "if mode=='broken_gzip':(p/'test.tsm.gz').write_bytes(b'bad')\n",
    )
    root = tmp_path / "backup"
    previous = root / "full/2020-01-01T000000Z"
    previous.mkdir(parents=True)
    (previous / "saved").write_text("keep")
    container = pod_spec_of(jobs()[0])["containers"][0]
    result = subprocess.run(
        [shutil.which("bash"), "-c", container["args"][0]],
        env={
            **os.environ,
            "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"],
            "BACKUP_ROOT": str(root),
            "INFLUX_HOST": "http://unused",
            "INFLUX_TOKEN": "test-token",
            "RETAIN": "1",
            "TEST_MODE": mode,
        },
        capture_output=True,
        text=True,
    )
    if mode == "valid":
        assert result.returncode == 0, result.stderr
        assert not previous.exists()
        published = list((root / "full").glob("*Z"))
        assert len(published) == 1
        assert gzip.decompress((published[0] / "test.bolt.gz").read_bytes()) == b"x" * 8192
        assert "verified" in (root / "full/BACKUPS.log").read_text()
    else:
        assert result.returncode != 0
        assert (previous / "saved").read_text() == "keep"
        assert not (root / "full/BACKUPS.log").exists()
        assert list((root / "full").glob("*Z")) == [previous]
    assert not list((root / "full").glob(".incomplete.*"))
