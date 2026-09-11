import subprocess
from pathlib import Path

pods = subprocess.check_output(
    ["kubectl", "get", "pods", "-n", "nrp-thingsboard", "-o", "name"], text=True
).splitlines()
for pod in pods:
    if not any(
        x in pod
        for x in [
            "thingsboard-native-rule-engine-",
            "thingsboard-native-js-",
            "thingsboard-native-http-",
        ]
    ):
        continue
    r = subprocess.run(
        [
            "kubectl",
            "logs",
            "-n",
            "nrp-thingsboard",
            pod,
            "--since-time=2026-09-09T02:29:00Z",
            "--timestamps=true",
        ],
        text=True,
        capture_output=True,
        timeout=45,
    )
    if r.returncode:
        print(pod, r.stderr)
        continue
    lines = r.stdout.splitlines()
    selected = []
    for log_record in lines:
        if (
            log_record.startswith("2026-09-09T02:")
            and log_record[:20] < "2026-09-09T02:33:00Z"
        ):
            selected.append(log_record)
    Path("tmp/task-packet-defects/" + pod.split("/")[1] + ".log").write_text(
        "\n".join(selected) + "\n"
    )
    print(pod, "window_lines", len(selected), flush=True)
