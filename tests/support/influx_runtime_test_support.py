"""Share the watchdog fixture, the image import path, and the Central backup placement."""

import importlib
from pathlib import Path

import pytest

from k8s.nodes.cluster_node_exclusions import MANIFEST as NODE_MANIFEST
from k8s.nodes.cluster_node_exclusions import load_manifest
from tests.support.k8s_manifest_support import pod_spec_of

IMAGE_SOURCES = (
    Path(__file__).resolve().parents[2] / "sensors/influxdb/runtime/image-sources.list"
)

CENTRAL_CLAIM_LABELS = {"ihv-claim": "influx-backup-central"}


def assert_central_backup_placement(cron_job: dict) -> None:
    """Check that a Central CronJob runs beside the running users of its shared claim.

    The Central Jobs share the ReadWriteOnce claim ``influx-backup-central``, and their runs
    overlap. Each Pod requires a us-east host outside the ``core-services`` list, and the node
    of a running Pod with the same claim label. No Pod names a host, and none tolerates the
    reservation taint, which would admit it to the reserved us-east hosts of other groups.

    Args:
        cron_job: The CronJob that mounts ``influx-backup-central``.
    """
    template = cron_job["spec"]["jobTemplate"]["spec"]["template"]
    pod = pod_spec_of(cron_job)
    assert template["metadata"]["labels"] == CENTRAL_CLAIM_LABELS
    assert pod["nodeSelector"] == {"kubernetes.io/arch": "amd64"}
    assert not [t for t in pod.get("tolerations", []) if t["key"] == "nautilus.io/reservation"]
    term = pod["affinity"]["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][
        "nodeSelectorTerms"
    ]
    assert term == [
        {
            "matchExpressions": [
                {
                    "key": "topology.kubernetes.io/region",
                    "operator": "In",
                    "values": ["us-east"],
                },
                {
                    "key": "kubernetes.io/hostname",
                    "operator": "NotIn",
                    "values": load_manifest(NODE_MANIFEST)["profiles"]["core-services"],
                },
            ]
        }
    ]
    assert pod["affinity"]["podAffinity"] == {
        "requiredDuringSchedulingIgnoredDuringExecution": [
            {
                "labelSelector": {"matchLabels": CENTRAL_CLAIM_LABELS},
                "topologyKey": "kubernetes.io/hostname",
            }
        ]
    }


def prepend_image_source_dirs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Put each directory that the runtime image copies into ``/app`` on the import path.

    Args:
        monkeypatch: Fixture that restores ``sys.path`` after the test.
    """
    sources = IMAGE_SOURCES.read_text().split()
    root = IMAGE_SOURCES.parents[3]
    for source in sources:
        if source.endswith(".py"):
            monkeypatch.syspath_prepend(str((root / source).parent))


@pytest.fixture
def watchdog(monkeypatch):
    """Load the package watchdog with isolated token and reporting lists."""
    monkeypatch.setenv("INFLUX_TOKEN", "test-token")
    module = importlib.import_module("sensors.influxdb.runtime.watchdog")
    monkeypatch.setattr(module, "problems", [])
    monkeypatch.setattr(module, "notes", [])
    return module
