import hashlib

import subprocess
import json
import re
import collections

pods = json.loads(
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
)["items"]
all_tokens = set()
for p in pods:
    n = p["metadata"]["name"]
    r = subprocess.run(
        ["kubectl", "logs", "-n", "nrp-thingsboard", n, "--since=2h", "--tail=30000"],
        capture_output=True,
        text=True,
    )
    counts: collections.Counter[str] = collections.Counter()
    tokens = set()
    start = end = None
    for line in r.stdout.splitlines():
        m = re.search(r'"(GET|POST|PUT|DELETE) ([^ ]+) HTTP/[^\"]+" (\d+)', line)
        if not m:
            continue
        method, path, status = m.groups()
        t = re.search(r"/api/v1/([^/?]+)/", path)
        if t:
            tokens.add(t[1])
            counts["device_requests_with_token_in_logged_URL"] += 1
        elif path == "/api/auth/login":
            counts["login_" + status] += 1
        elif path.startswith("/api/apiKey"):
            counts["key_management_" + method + "_" + status] += 1
        elif "/credentials" in path:
            counts["device_credential_reads_" + status] += 1
    print(
        json.dumps(
            {
                "pod": n,
                "counts": dict(counts),
                "unique_device_tokens_in_logs": len(tokens),
                "log_command_ok": r.returncode == 0,
            }
        )
    )

    all_tokens.update(tokens)
q = (
    "select md5(c.credentials_id),d.name from device_credentials c join device d on d.id=c"
    ".device_id where d.tenant_id='dda91ad0-af5a-11f0-9290-07ec1ba25b56' and c.credentials"
    "_type='ACCESS_TOKEN';"
)
r = subprocess.run(
    [
        "kubectl",
        "exec",
        "-n",
        "nrp-thingsboard",
        "thingsboard-native-postgres-1",
        "--",
        "psql",
        "-U",
        "postgres",
        "-d",
        "thingsboard",
        "-Atc",
        q,
    ],
    capture_output=True,
    text=True,
    check=True,
)

seen = {hashlib.md5(t.encode()).hexdigest() for t in all_tokens}
matches = [
    line.split("|", 1)[1] for line in r.stdout.splitlines() if line.split("|", 1)[0] in seen
]
print(
    json.dumps(
        {
            "unique_tokens_in_sample": len(all_tokens),
            "current_tenant_device_tokens_matched": len(matches),
            "matched_device_names": matches,
        }
    )
)
