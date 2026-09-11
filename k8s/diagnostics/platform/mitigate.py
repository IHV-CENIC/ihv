import json
from pathlib import Path

p = Path("k8s/config/cluster-node-exclusions.json")
r = json.loads(p.read_text())
e = "k8s/monitoring/incidents/2026-09-10-platform-followup.md"
f = "nautilus-ext-gpu01.fullerton.edu"
h = "hcc-prp-c5038.unl.edu"
g = "hcc-chase-shor-c4709.unl.edu"
s = "starlightdtn108.scidmz.northwestern.edu"
reasons = {
    f: (
        "Containerd socket refused four IHV Jobs at 16:15 UTC; node has active GPU bus and"
        " NVRM RPC faults and 21 observed boot-time changes in 24 hours."
    ),
    h: (
        "Containerd EOF failures affected Dagster health and two monitors; seven observed "
        "boot-time changes in 24 hours."
    ),
    g: (
        "Missing NVIDIA runtime binary failed the email Job at 16:52 UTC; a later bounded "
        "runtime probe passed. Keep excluded pending stability review."
    ),
    s: (
        "Reproduced internal and external DNS EAI_AGAIN errors over UDP and TCP; control n"
        "ode passed. Calico also timed out reaching the API service."
    ),
}
for n, reason in reasons.items():
    r["nodes"][n] = {
        "reason": reason,
        "evidence": list(dict.fromkeys(r["nodes"].get(n, {}).get("evidence", []) + [e])),
        "last_reviewed": "2026-09-10",
        "review_due": "2026-09-17",
    }
for profile, nodes in [
    ("monitoring", [f, h, g, s]),
    ("cvat-autoscaler", [f, h, g]),
    ("dagster-health", [f, h, g]),
]:
    r["profiles"][profile] = list(dict.fromkeys(r["profiles"][profile] + nodes))
r["profiles"]["weather-gov"] = [f]
t = "sensors/thingsboard/k8s/weather-gov-observation-sync.yaml"
r["targets"].append(t)
p.write_text(json.dumps(r, indent=2) + "\n")
p = Path(t)
text = p.read_text()
needle = "          restartPolicy: Never\n"
addition = """          affinity:
            nodeAffinity:
              requiredDuringSchedulingIgnoredDuringExecution:
                nodeSelectorTerms:
                  - matchExpressions:
                      - key: kubernetes.io/hostname
                        operator: NotIn
                        values: # node-exclusions: weather-gov
                          - nautilus-ext-gpu01.fullerton.edu
"""
assert text.count(needle) == 1
p.write_text(text.replace(needle, needle + addition))
