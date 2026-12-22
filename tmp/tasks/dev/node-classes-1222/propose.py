"""Write the proposed class registry of December 22 into a checkout.

Usage: python propose.py REPO_ROOT

Reads the registry of REPO_ROOT and classes-1222.json, adds the node classes, applies the
releases that we approved on December 22, and writes the registry back. Then run
`make cluster-nodes-sync` in REPO_ROOT to write the lists.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REGISTRY = Path("k8s/config/cluster-node-exclusions.json")

# Services, databases, brokers, monitoring and alert Jobs, data protection Jobs, the ODM
# resubmitter, and long Dagster runs. A not-Ready minute stops them or makes them alert.
UNSTABLE_SCOPE = [
    "core-services",
    "dagster-services",
    "thingsboard-kafka",
    "cvat-redis",
    "jupyterhub-hub",
    "walg-archive",
    "csub-storage",
    "purpleair",
    "weather-gov",
    "cvat-autoscaler",
    "monitoring",
    "map-tls-health",
    "archive-heartbeat",
    "email-bridge",
    "archive-deadman",
    "cvat-tls-cephfs-health",
    "dagster-health",
    "influx-snapshot-west",
    "map-west-outage-recovery",
    "influx-full-backup-west",
    "influx-restore-west",
    "dagster-artifacts-east",
    "s3-cephfs-mirror",
    "audit-backup-central",
    "cvat-backend-backup",
    "cvat-coordinated-backup",
    "internet2-hartford",
    "direct-odm-resubmitter",
    "dagster-runs",
]
# The profiles of Pods that reserve a GPU.
GPU_SCOPE = ["sam3-gpu", "notebook-gpu", "reference-ingest"]

CLASSES = {
    "unusable": {
        "description": (
            "The node cannot start our containers, or cannot reach S3, the registry, or DNS,"
            " or NRP tainted, cordoned, or removed it. Every profile avoids it."
        ),
        "avoided_by": "all",
    },
    "unstable": {
        "description": (
            "The node had not-Ready minutes, slow Pod starts, or hardware error reports."
            " Services, databases, brokers, monitoring and alert Jobs, data protection Jobs,"
            " and long runs avoid it. Short work that a retry repairs can use it."
        ),
        "avoided_by": UNSTABLE_SCOPE,
    },
    "gpu": {
        "description": (
            "The GPU or its driver failed, or the node has no allocatable GPU."
            " The Pods that reserve a GPU avoid it."
        ),
        "avoided_by": GPU_SCOPE,
    },
    "workload": {
        "description": (
            "One workload failed on the node while others ran. Its record names the profiles"
            " of that workload in holds."
        ),
        "avoided_by": "holds",
    },
    "held": {
        "description": (
            "A workload waits for its first qualification run on the node. Its record names"
            " the profiles of that workload in holds."
        ),
        "avoided_by": "holds",
    },
}

# Approved on December 22: no fault on record that still applies.
RELEASED = {
    "gpu-17.nrp.mghpcc.org",
    "hpc-nrp-g1.nmsu.edu",
    "msu-nrp.aglt2.org",
    "nrp-c11.nysernet.org",
    "nrp-c17.nysernet.org",
    "pas.loui.net.internet2.edu",
    "hcc-nrp-shor-c5809.unl.edu",
    "hcc-nrp-shor-c6017.unl.edu",
    "bak-hpc2.csub.edu",
    "pas.hart2.net.internet2.edu",
    "gdc-mren-dtn.scidmz.northwestern.edu",
    # Unstable nodes that meet the release rule. fiona8-1 meets it at 19:40 UTC.
    "oru.gp-argo.greatplains.net",
    "gp-argo.usd.edu",
    "pas.minn.net.internet2.edu",
    "fiona8-1.calit2.uci.edu",
}
# Released from their holds. Each keeps the GPU class for its 0 allocatable GPUs.
GPU_ONLY = {"k8s-a100-01.suncorridor.org", "ren-gp-argo-01.madren.org"}
# One workload failed on each, while other workloads ran. Each keeps its current profiles as
# holds. On haosu-07 the copies of other Jobs passed on December 18.
WORKLOAD = {
    "nautilus-it-cpu13.fullerton.edu",
    "fiona-dtn-1.calit2.uci.edu",
    "k8s-haosu-07.sdsc.optiputer.net",
    "k8s-haosu-11.sdsc.optiputer.net",
    "k8s-haosu-23.sdsc.optiputer.net",
}


def node_classes(row: dict) -> list[str]:
    """Return the classes of one node record, without a class that another one covers."""
    if row["node"] in GPU_ONLY:
        return ["gpu"]
    if row["node"] in WORKLOAD:
        return ["workload"]
    names = [name for name in row["classes"] if not name.startswith("process:")]
    if "unusable" in names:
        return ["unusable"]
    return names


def main() -> int:
    """Write the proposed registry into the checkout that the first argument names."""
    path = Path(sys.argv[1]) / REGISTRY
    data = json.loads(path.read_text())
    rows = {row["node"]: row for row in json.loads((HERE / "classes-1222.json").read_text())}
    nodes = {}
    for hostname, record in data["nodes"].items():
        if hostname in RELEASED:
            continue
        names = node_classes(rows[hostname])
        nodes[hostname] = {**record, "classes": names}
        if any(CLASSES[name]["avoided_by"] == "holds" for name in names):
            nodes[hostname]["holds"] = [
                profile for profile, hosts in data["profiles"].items() if hostname in hosts
            ]
    data["nodes"] = nodes
    # Put the classes after the process policies, before the lists that they give.
    ordered = {}
    for key, value in data.items():
        if key == "profiles":
            ordered["classes"] = CLASSES
        ordered[key] = value
    path.write_text(json.dumps(ordered, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
