"""Rotate collector tokens with suspended schedules and guarded Secret updates."""

import base64
import json
import os
import subprocess
import urllib.request
import urllib.error
from pathlib import Path

root = Path("tmp/task-credential-containment")
plan = json.loads((root / "device-token-plan.secret.json").read_text())
out = []
headers = {"X-Authorization": "ApiKey " + plan["api_key"]}


def kubectl(args):
    r = subprocess.run(
        ["kubectl", "-n", "ihv-cenic", *args], capture_output=True, text=True, timeout=40
    )
    if r.returncode:
        raise RuntimeError("Kubernetes operation failed: " + args[0])
    return r.stdout


def api(path, body=None, auth=True):
    h = dict(headers) if auth else {}
    if body is not None:
        h["Content-Type"] = "application/json"
    request = urllib.request.Request(
        plan["origin"] + path,
        headers=h,
        data=json.dumps(body).encode() if body is not None else None,
    )
    with urllib.request.urlopen(request, timeout=30) as r:
        return json.load(r)


def status(token):
    try:
        request = urllib.request.Request(plan["origin"] + "/api/v1/" + token + "/attributes")
        with urllib.request.urlopen(request, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


for d in plan["devices"]:
    refs = [x for x in d["references"] if x.get("kind") == "secrets"]
    if not refs:
        continue
    assert len(refs) == 1
    ref = refs[0]
    secret = ref["name"]
    cron = (
        "ihv-weather-gov-observation-sync"
        if secret == "ihv-weather-gov-reference"
        else "ihv-purpleair-sync"
    )
    old = d["before"]["credentialsId"]
    new = d["new_token"]
    identifier = d["device_id"]
    current = json.loads(kubectl(["get", "cronjob", cron, "-o", "json"]))
    assert current["spec"].get("suspend", False) is False
    kubectl(["patch", "cronjob", cron, "--type=merge", "-p", '{"spec":{"suspend":true}}'])
    current = json.loads(kubectl(["get", "cronjob", cron, "-o", "json"]))
    assert not current.get("status", {}).get("active"), (
        "Active producer must finish before rotation"
    )
    sec = json.loads(kubectl(["get", "secret", secret, "-o", "json"]))
    keys = [k for k, v in sec["data"].items() if base64.b64decode(v).decode() == old]
    assert len(keys) == 1, "Secret token differs from frozen plan"
    c = api("/api/device/" + identifier + "/credentials")
    assert c["credentialsId"] == old
    c["credentialsId"] = new
    api("/api/device/credentials", c)
    key = keys[0]
    patch = [
        {
            "op": "test",
            "path": "/metadata/resourceVersion",
            "value": sec["metadata"]["resourceVersion"],
        },
        {
            "op": "replace",
            "path": "/data/" + key,
            "value": base64.b64encode(new.encode()).decode(),
        },
    ]
    p = root / (secret + "-patch.secret.json")
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(patch, f)
    kubectl(["patch", "secret", secret, "--type=json", "--patch-file", str(p)])
    verify = json.loads(kubectl(["get", "secret", secret, "-o", "json"]))
    assert base64.b64decode(verify["data"][key]).decode() == new
    a = status(old)
    b = status(new)
    assert a == 401 and b == 200, "Device authentication check failed"
    kubectl(["patch", "cronjob", cron, "--type=merge", "-p", '{"spec":{"suspend":false}}'])
    job = cron.replace("ihv-", "") + "-credential-0910"
    kubectl(["create", "job", job, "--from=cronjob/" + cron])
    out.append(
        {
            "name": d["name"],
            "secret": secret,
            "cronjob": cron,
            "old_token_status": a,
            "new_token_status": b,
            "schedule_restored": True,
            "verification_job": job,
        }
    )
    (root / "collector-token-results.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out[-1]), flush=True)
assert len(out) == 2
