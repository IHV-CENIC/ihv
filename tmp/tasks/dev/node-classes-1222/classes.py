"""Write the proposed exclusion class of each registry node, with its live state.

Usage: python3 tmp/tasks/dev/node-classes-1222/classes.py (from the repository root)

Reads the registry and state-1222.json, and writes classes-1222.json and table.md. A node can
have more than one class. The first class is the widest one.
"""

import json
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
REGISTRY = Path("k8s/config/cluster-node-exclusions.json")

NRP_TAINT = "NRP taint blocks scheduling now"
CLASSES = {
    # Unusable: the node cannot run containers or reach shared services.
    "service-01.nrp.mghpcc.org": (["unusable"], "Cannot start containers (runc, open files)"),
    "nautilus-it-gpu05.fullerton.edu": (["unusable"], "TLS to S3 and the registry times out"),
    "nautilus-it-gpu06.fullerton.edu": (["unusable"], "TLS to S3 and the registry times out"),
    "patternlab.calit2.optiputer.net": (["unusable"], "Image pulls failed (Dec 19)"),
    "cph-blade12.humboldt.edu": (["unusable"], NRP_TAINT + ", cordoned"),
    "cph-blade16.humboldt.edu": (["unusable"], NRP_TAINT + ", cordoned"),
    "k8s-haosu-15.sdsc.optiputer.net": (["unusable", "gpu"], NRP_TAINT + ", cordoned"),
    "k8s-chase-ci-02.calit2.optiputer.net": (["unusable", "gpu"], NRP_TAINT + ", GPUFailed"),
    "nautilus02.hsrn.nyu.edu": (["unusable", "gpu"], NRP_TAINT + ", GPUFailed"),
    "dtn-sp.testbeds.rnp.br": (["unusable"], NRP_TAINT),
    "k8s-chase-ci-05.calit2.optiputer.net": (["unusable", "gpu"], NRP_TAINT + ", GPUFailed"),
    "k8s-haosu-17.sdsc.optiputer.net": (["unusable"], NRP_TAINT),
    "k8s-haosu-18.sdsc.optiputer.net": (["unusable"], NRP_TAINT),
    "k8s-haosu-21.sdsc.optiputer.net": (["unusable"], NRP_TAINT),
    "k8s-haosu-22.sdsc.optiputer.net": (["unusable"], NRP_TAINT),
    "nautilus-ext-gpu01.fullerton.edu": (["unusable"], NRP_TAINT),
    "hcc-chase-shor-c4705.unl.edu": (["unusable"], NRP_TAINT + " (testing)"),
    "bw6600-01.ts.fresnostate.edu": (["unusable"], NRP_TAINT + " (reservation)"),
    "gpu-01.csusb.edu": (["unusable"], NRP_TAINT + " (reservation)"),
    "ry-gpu-15.sdsc.optiputer.net": (["unusable"], NRP_TAINT + " (reservation)"),
    "ry-gpu-16.sdsc.optiputer.net": (["unusable"], NRP_TAINT + " (reservation)"),
    "ucsd-nrp.cern.ch": (["unusable"], NRP_TAINT + " (reservation)"),
    "tusk-ps.sox.net": (["unusable"], "Absent from the cluster"),
    "k8s-haosu-06.sdsc.optiputer.net": (
        ["unusable", "workload"],
        NRP_TAINT + ". Before: truncated libpython in the resubmitter image",
    ),
    # Unstable: not-Ready minutes, slow Pod start, or hardware error reports.
    "k8s-haosu-09.sdsc.optiputer.net": (["unstable"], "Pod start stalls (Dec 20, Dec 22)"),
    "ucm-fiona01.ucmerced.edu": (["unstable"], "Not-Ready minutes"),
    "k8s-chase-ci-07.calit2.optiputer.net": (["unstable"], "Not-Ready minutes"),
    "prp-gpu-2.t2.ucsd.edu": (["unstable"], "Not-Ready minutes"),
    "k8s-haosu-03.sdsc.optiputer.net": (["unstable"], "CPUFailed"),
    "k8s-haosu-12.sdsc.optiputer.net": (["unstable"], "Not-Ready minutes, Pod start stall"),
    "k8s-haosu-11.sdsc.optiputer.net": (["workload"], "Autoscaler start stalls (7 of 37)"),
    "k8s-haosu-23.sdsc.optiputer.net": (["workload"], "Start and pull stalls of its holds"),
    "k8s-haosu-07.sdsc.optiputer.net": (["workload"], "CVAT TLS check start stall (Dec 15)"),
    "ry-gpu-08.sdsc.optiputer.net": (["unstable"], "Not-Ready minutes"),
    "ry-gpu-06.sdsc.optiputer.net": (["unstable"], "Containers restarted, old ports held"),
    "suncave-14": (["unstable"], "CperHardwareErrorFatal"),
    "suncave-12": (["unstable"], "CperHardwareErrorFatal"),
    "hcc-chase-shor-c4709.unl.edu": (["unstable"], "Not-Ready minutes"),
    "hcc-nrp-sec-c1109.unl.edu": (["unstable"], "Not-Ready minutes"),
    "nrp-01.laccd.edu": (["unstable", "gpu"], "Not-Ready minutes, GPUFailed, NVRMRPCFailed"),
    "fiona8-1.calit2.uci.edu": (["unstable"], "Not-Ready minutes (5 in 7 days)"),
    "oru.gp-argo.greatplains.net": (["unstable"], "30 not-Ready min on Dec 11, none since"),
    "pas.minn.net.internet2.edu": (["unstable"], "Image pull failures (Nov 25)"),
    "gp-argo.usd.edu": (["unstable"], "FailedKillPod (Nov 11)"),
    # GPU or driver: GPU workloads only.
    "k8s-chase-ci-01.calit2.optiputer.net": (["gpu"], "0 allocatable GPUs, shutdown taint"),
    "node-1-1.sdsc.optiputer.net": (["gpu"], "0 allocatable GPUs"),
    # One workload.
    "nautilus-it-cpu13.fullerton.edu": (["workload"], "Kafka broker CPU contention"),
    "fiona-dtn-1.calit2.uci.edu": (["workload"], "CVAT Redis check needs a new RBD claim"),
    # Held: no fault on record.
    "gpu-17.nrp.mghpcc.org": (["held"], "No fault on record"),
    "hpc-nrp-g1.nmsu.edu": (["held"], "No fault on record"),
    "k8s-a100-01.suncorridor.org": (["held", "gpu"], "No fault on record, 0 allocatable GPUs"),
    "msu-nrp.aglt2.org": (["held"], "No fault on record"),
    "nrp-c11.nysernet.org": (["held"], "No fault on record"),
    "nrp-c17.nysernet.org": (["held"], "No fault on record"),
    "pas.loui.net.internet2.edu": (["held"], "No fault on record"),
    "ren-gp-argo-01.madren.org": (["held", "gpu"], "No fault on record, 0 allocatable GPUs"),
    "hcc-nrp-shor-c5809.unl.edu": (["held"], "No fault on record"),
    "hcc-nrp-shor-c6017.unl.edu": (["held"], "No fault on record"),
    "bak-hpc2.csub.edu": (["held"], "No fault on record"),
    "pas.hart2.net.internet2.edu": (["held"], "Probes passed Dec 16"),
    "gdc-mren-dtn.scidmz.northwestern.edu": (["held"], "DNS fault gone, probes passed Dec 18"),
}


def main():
    """Write classes-1222.json and table.md."""
    registry = json.loads(REGISTRY.read_text())
    state = json.loads((HERE / "state-1222.json").read_text())["nodes"]
    member = defaultdict(list)
    for profile, nodes in registry["profiles"].items():
        for node in nodes:
            member[node].append(profile)
    for policy, body in registry.get("process_policies", {}).items():
        for rule in body.get("exclusions", []):
            member[rule["hostname"]].append(f"process:{policy}")
    nodes = sorted(set(registry["nodes"]) | set(member))
    missing = [n for n in nodes if n not in CLASSES]
    extra = [n for n in CLASSES if n not in nodes]
    if missing or extra:
        raise SystemExit(f"unclassified {missing}, unknown {extra}")
    rows = []
    for node in nodes:
        classes, basis = CLASSES[node]
        live = state.get(node, {})
        last = live.get("last_not_ready_epoch")
        rows.append(
            {
                "node": node,
                "classes": classes,
                "basis": basis,
                "profiles": sorted(member[node]),
                "region": live.get("region", ""),
                "ready": live.get("ready"),
                "not_ready_minutes_7d": live.get("not_ready_minutes_7d"),
                "last_not_ready": time.strftime("%m-%d %H:%M", time.gmtime(last))
                if last
                else "",
                "gpus_allocatable": live.get("gpus_allocatable"),
                "problem_conditions": live.get("problem_conditions", []),
            }
        )
    (HERE / "classes-1222.json").write_text(json.dumps(rows, indent=2) + "\n")
    order = ["unusable", "unstable", "gpu", "workload", "held"]
    rows.sort(key=lambda r: (order.index(r["classes"][0]), r["node"]))
    lines = [
        "# Proposed node classes, December 22",
        "",
        "| Node | Class | Basis | Region | Not-Ready min (7 d) | Profiles today |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        minutes = r["not_ready_minutes_7d"]
        minutes = "" if minutes is None else f"{minutes:g}"
        lines.append(
            f"| `{r['node']}` | {', '.join(r['classes'])} | {r['basis']} | {r['region']} | "
            f"{minutes} | {len(r['profiles'])}: {', '.join(r['profiles'])} |"
        )
    (HERE / "table.md").write_text("\n".join(lines) + "\n")
    counts = defaultdict(int)
    for r in rows:
        counts[r["classes"][0]] += 1
    print("nodes", len(rows), dict(counts))


if __name__ == "__main__":
    main()
