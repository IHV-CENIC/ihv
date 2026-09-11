import json
import subprocess
from pathlib import Path

root = Path("tmp/task-credential-containment")
results = json.loads((root / "collector-token-results.json").read_text())
out = []
for x in results:
    job = x["verification_job"]
    metadata = json.loads(
        subprocess.check_output(
            ["kubectl", "-n", "ihv-cenic", "get", "job", job, "-o", "json"], text=True
        )
    )
    assert metadata["status"].get("succeeded") == 1
    raw = subprocess.check_output(
        ["kubectl", "-n", "ihv-cenic", "logs", "job/" + job], text=True
    )
    report = json.loads(raw)
    keep = {
        k: v
        for k, v in report.items()
        if k
        in (
            "station",
            "observations",
            "written",
            "thingsboardWritten",
            "influxdbWritten",
            "dryRun",
            "dry_run",
            "telemetry_records",
            "records",
        )
    }
    out.append(
        {"job": job, "completed_at": metadata["status"]["completionTime"], "report": keep}
    )
(root / "collector-proof.json").write_text(json.dumps(out, indent=2) + "\n")
print(json.dumps(out, indent=2))
