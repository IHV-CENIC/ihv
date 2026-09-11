import json
import subprocess
from pathlib import Path

p = Path("tmp/platform-20260910")
ns = "nrp-thingsboard"
summaries = []
for kind in ["pods", "jobs", "events"]:
    args = ["kubectl", "get", kind, "-n", ns, "-o", "json"]
    if kind != "events":
        args += ["-l", "ihv-diagnostic=platform-20260910"]
    x = json.loads(subprocess.check_output(args))
    (p / f"final-probe-{kind}.json").write_text(json.dumps(x))
    if kind == "pods":
        for o in x["items"]:
            name = o["metadata"]["name"]
            status = o["status"]
            states = [s.get("state") for s in status.get("containerStatuses", [])]
            row = {
                "pod": name,
                "node": o["spec"].get("nodeName"),
                "phase": status["phase"],
                "states": states,
            }
            if any("terminated" in s or "running" in s for s in states):
                r = subprocess.run(
                    ["kubectl", "logs", "-n", ns, name, "--timestamps=false"],
                    capture_output=True,
                    text=True,
                )
                (p / (name + ".log")).write_text(r.stdout)
                if "dns-" in name:
                    lines = [
                        json.loads(line)
                        for line in r.stdout.splitlines()
                        if line.startswith("{")
                    ]
                    row.update(
                        results=len(lines),
                        failures=sum(not log_record["ok"] for log_record in lines),
                        max_seconds=max(
                            (log_record.get("elapsed", 0) for log_record in lines),
                            default=None,
                        ),
                    )
            summaries.append(row)
(p / "probe-summary.json").write_text(json.dumps(summaries, indent=2))
print(json.dumps(summaries, indent=2))
