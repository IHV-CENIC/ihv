import subprocess
import json
import re

p = json.loads(
    subprocess.check_output(
        [
            "kubectl",
            "get",
            "pods",
            "-n",
            "nrp-thingsboard",
            "-l",
            "app=thingsboard-native-gateway",
            "-o",
            "json",
        ]
    )
)
for pod in p["items"]:
    if pod["metadata"].get("deletionTimestamp"):
        continue
    name = pod["metadata"]["name"]
    r = subprocess.run(
        ["kubectl", "logs", "-n", "nrp-thingsboard", name, "--since=2m", "--tail=1000"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    lines = r.stdout.splitlines()
    req = [
        log_record
        for log_record in lines
        if re.search(r"\] (GET|POST|PUT|DELETE) \d{3} ", log_record)
    ]
    print(
        json.dumps(
            {
                "pod": name,
                "metadata_only_access_rows": len(req),
                "access_rows_with_paths": sum("/api/" in log_record for log_record in lines),
                "probe_secret_found": any(
                    "ihv-security-probe-not-a-token" in log_record
                    or "ihv-sensitive-query" in log_record
                    for log_record in lines
                ),
                "success": r.returncode == 0,
            }
        )
    )
