"""Resume collector token rotation from fresh server and Secret states."""

import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path("tmp/task-credential-containment")
JOURNAL = "collector-token-journal.json"
# Each collector Secret maps to the kind and name of the producer that reads it.
COLLECTORS = {
    "ihv-weather-gov-reference": ("cronjob", "ihv-weather-gov-observation-sync"),
    "ihv-purpleair-sync": ("deployment", "ihv-purpleair-sync"),
}
# The PurpleAir Pod has 60 seconds of termination grace.
POD_STOP_WAIT_SECONDS = 90
POD_STOP_POLL_SECONDS = 5
# An evicted Pod stays listed in the Failed phase, but it cannot use a token.
FINISHED_PHASES = {"Succeeded", "Failed"}


def kubectl(args):
    result = subprocess.run(
        ["kubectl", "--request-timeout=30s", "-n", "ihv-cenic", *args],
        capture_output=True,
        text=True,
        timeout=40,
    )
    if result.returncode:
        raise RuntimeError("Kubernetes operation failed: " + args[0])
    return result.stdout


def api(plan, path, body=None):
    headers = {"X-Authorization": "ApiKey " + plan["api_key"]}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        plan["origin"] + path,
        headers=headers,
        data=json.dumps(body).encode() if body is not None else None,
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except (OSError, ValueError):
        raise RuntimeError("Device credential operation failed") from None


def status(plan, token):
    request = urllib.request.Request(plan["origin"] + "/api/v1/" + token + "/attributes")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError:
        raise RuntimeError("Device authentication check failed") from None


def write_private(path, value):
    """Atomically replace a private journal or result without exposing token values."""
    descriptor, filename = tempfile.mkstemp(prefix=".collector-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w") as output:
            json.dump(value, output, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(filename, path)
    finally:
        if os.path.exists(filename):
            os.unlink(filename)


def patch_resource(kind, name, resource, path, value, root):
    patch = [
        {"op": "test", "path": "/metadata/uid", "value": resource["metadata"]["uid"]},
        {
            "op": "test",
            "path": "/metadata/resourceVersion",
            "value": resource["metadata"]["resourceVersion"],
        },
        {"op": "add", "path": path, "value": value},
    ]
    descriptor, filename = tempfile.mkstemp(prefix=".collector-patch-", dir=root)
    try:
        with os.fdopen(descriptor, "w") as output:
            json.dump(patch, output)
        kubectl(["patch", kind, name, "--type=json", "--patch-file", filename])
    finally:
        os.unlink(filename)


def get_resource(kind, name):
    return json.loads(kubectl(["get", kind, name, "-o", "json"]))


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def start_entry(journal, secret, root, identity):
    """Return the journal entry of a collector, and record its identity before any change."""
    entry = journal["collectors"].get(secret)
    if entry is None:
        entry = identity
        journal["collectors"][secret] = entry
        # Persist restore intent before the first mutation.
        write_private(root / JOURNAL, journal)
    return entry


def stop_cronjob(cron, secret, root, journal):
    current = get_resource("cronjob", cron)
    entry = start_entry(
        journal,
        secret,
        root,
        {
            "cronjobUID": current["metadata"]["uid"],
            "restoreSuspended": current["spec"].get("suspend", False),
        },
    )
    require(
        current["metadata"]["uid"] == entry.get("cronjobUID"),
        "Collector CronJob identity changed",
    )
    if not current["spec"].get("suspend", False):
        patch_resource("cronjob", cron, current, "/spec/suspend", True, root)
    current = get_resource("cronjob", cron)
    require(
        current["metadata"]["uid"] == entry["cronjobUID"]
        and current["spec"].get("suspend") is True,
        "Collector suspension did not verify",
    )
    require(
        not current.get("status", {}).get("active"),
        "Active producer must finish before rotation",
    )
    jobs = json.loads(kubectl(["get", "jobs", "-o", "json"]))["items"]
    for job in jobs:
        if any(
            owner.get("uid") == entry["cronjobUID"]
            for owner in job["metadata"].get("ownerReferences", [])
        ):
            require(
                any(
                    condition.get("type") in {"Complete", "Failed"}
                    and condition.get("status") == "True"
                    for condition in job.get("status", {}).get("conditions", [])
                ),
                "Owned producer Job must finish before rotation",
            )
    return entry


def restore_cronjob(cron, entry, root, journal):
    # Create one deterministic verification Job while the schedule is still suspended.
    job_name = cron.removeprefix("ihv-") + "-credential-" + journal["planSHA256"][:12]
    raw = kubectl(["get", "job", job_name, "--ignore-not-found", "-o", "json"])
    if raw.strip():
        job = json.loads(raw)
        require(
            any(
                owner.get("uid") == entry["cronjobUID"]
                for owner in job["metadata"].get("ownerReferences", [])
            ),
            "Verification Job identity differs from rotation",
        )
        require(
            "verificationJobUID" not in entry
            or job["metadata"]["uid"] == entry["verificationJobUID"],
            "Verification Job was replaced",
        )
    else:
        require("verificationJobUID" not in entry, "Recorded verification Job is missing")
        job = json.loads(
            kubectl(["create", "job", job_name, "--from=cronjob/" + cron, "-o", "json"])
        )
    require(
        any(
            owner.get("uid") == entry["cronjobUID"]
            for owner in job["metadata"].get("ownerReferences", [])
        ),
        "Verification Job identity differs from rotation",
    )
    entry["verificationJobUID"] = job["metadata"]["uid"]
    write_private(root / JOURNAL, journal)
    current = get_resource("cronjob", cron)
    require(
        current["metadata"]["uid"] == entry["cronjobUID"], "Collector CronJob identity changed"
    )
    if current["spec"].get("suspend", False) != entry["restoreSuspended"]:
        patch_resource(
            "cronjob", cron, current, "/spec/suspend", entry["restoreSuspended"], root
        )
    verify_cron = get_resource("cronjob", cron)
    require(
        verify_cron["metadata"]["uid"] == entry["cronjobUID"]
        and verify_cron["spec"].get("suspend", False) == entry["restoreSuspended"],
        "Collector schedule restore did not verify",
    )
    return {
        "cronjob": cron,
        "schedule_restored": True,
        "schedule_suspended": entry["restoreSuspended"],
        "verification_job": job_name,
    }


def pod_selector(deployment):
    """Return the label selector of a Deployment's Pods, which its ReplicaSets own."""
    selector = deployment["spec"]["selector"]
    labels = selector.get("matchLabels", {})
    require(
        labels and set(selector) == {"matchLabels"},
        "Collector Deployment selector is unsupported",
    )
    return ",".join(key + "=" + value for key, value in sorted(labels.items()))


def live_pods(selector):
    """Return the Pods of a selector that can still run."""
    pods = json.loads(kubectl(["get", "pods", "-l", selector, "-o", "json"]))["items"]
    return [pod for pod in pods if pod.get("status", {}).get("phase") not in FINISHED_PHASES]


def stop_deployment(name, secret, root, journal):
    current = get_resource("deployment", name)
    selector = pod_selector(current)
    entry = start_entry(
        journal,
        secret,
        root,
        {
            "deploymentUID": current["metadata"]["uid"],
            "restoreReplicas": current["spec"].get("replicas", 1),
        },
    )
    require(
        current["metadata"]["uid"] == entry.get("deploymentUID"),
        "Collector Deployment identity changed",
    )
    if current["spec"].get("replicas", 1) != 0:
        patch_resource("deployment", name, current, "/spec/replicas", 0, root)
    current = get_resource("deployment", name)
    require(
        current["metadata"]["uid"] == entry["deploymentUID"]
        and current["spec"].get("replicas") == 0,
        "Collector scale-down did not verify",
    )
    # A stopped Pod saves the log of a running cycle before it ends.
    deadline = time.monotonic() + POD_STOP_WAIT_SECONDS
    while live_pods(selector):
        require(time.monotonic() < deadline, "Active producer must finish before rotation")
        time.sleep(POD_STOP_POLL_SECONDS)
    return entry


def restore_deployment(name, entry, root, journal):
    # The first cycle of the new Pod verifies the token. Run collector-proof.py for it.
    current = get_resource("deployment", name)
    require(
        current["metadata"]["uid"] == entry["deploymentUID"],
        "Collector Deployment identity changed",
    )
    if current["spec"].get("replicas", 1) != entry["restoreReplicas"]:
        patch_resource(
            "deployment", name, current, "/spec/replicas", entry["restoreReplicas"], root
        )
    verify = get_resource("deployment", name)
    require(
        verify["metadata"]["uid"] == entry["deploymentUID"]
        and verify["spec"].get("replicas", 1) == entry["restoreReplicas"],
        "Collector scale restore did not verify",
    )
    return {
        "deployment": name,
        "replicas_restored": True,
        "replicas": entry["restoreReplicas"],
        "pod_selector": pod_selector(verify),
    }


PRODUCERS = {
    "cronjob": (stop_cronjob, restore_cronjob),
    "deployment": (stop_deployment, restore_deployment),
}


def rotate_device(plan, device, secret, root, journal):
    kind, name = COLLECTORS[secret]
    stop, restore = PRODUCERS[kind]
    old, new = device["before"]["credentialsId"], device["new_token"]
    require(
        isinstance(old, str) and isinstance(new, str) and old and new and old != new,
        "Frozen token plan is invalid",
    )
    entry = stop(name, secret, root, journal)
    sec = get_resource("secret", secret)
    keys = []
    for key, value in sec["data"].items():
        decoded = base64.b64decode(value, validate=True)
        if decoded in {old.encode(), new.encode()}:
            keys.append(key)
    require(len(keys) == 1, "Secret token differs from frozen plan")
    key = keys[0]
    if "secretUID" not in entry:
        entry.update({"secretUID": sec["metadata"]["uid"], "secretKey": key})
        write_private(root / JOURNAL, journal)
    require(
        sec["metadata"]["uid"] == entry["secretUID"] and key == entry["secretKey"],
        "Collector Secret identity changed",
    )
    credentials = api(plan, "/api/device/" + device["device_id"] + "/credentials")
    require(
        credentials.get("credentialsType") == "ACCESS_TOKEN"
        and credentials.get("id") == device["before"].get("id")
        and credentials.get("deviceId") == device["before"].get("deviceId")
        and credentials.get("credentialsId") in {old, new},
        "Server credentials differ from frozen plan",
    )
    if credentials["credentialsId"] == old:
        credentials["credentialsId"] = new
        api(plan, "/api/device/credentials", credentials)
    # A timeout may have followed a successful server mutation. Always read back.
    verify_server = api(plan, "/api/device/" + device["device_id"] + "/credentials")
    require(
        verify_server == {**credentials, "credentialsId": new},
        "Server credential update did not verify",
    )
    if base64.b64decode(sec["data"][key]) != new.encode():
        escaped = key.replace("~", "~0").replace("/", "~1")
        patch_resource(
            "secret",
            secret,
            sec,
            "/data/" + escaped,
            base64.b64encode(new.encode()).decode(),
            root,
        )
    verify = get_resource("secret", secret)
    require(
        verify["metadata"]["uid"] == entry["secretUID"]
        and base64.b64decode(verify["data"][key]) == new.encode(),
        "Secret token update did not verify",
    )
    old_status, new_status = status(plan, old), status(plan, new)
    require(old_status == 401 and new_status == 200, "Device authentication check failed")
    return {
        "name": device["name"],
        "secret": secret,
        "old_token_status": old_status,
        "new_token_status": new_status,
        **restore(name, entry, root, journal),
    }


def main(root=ROOT):
    plan = json.loads((root / "device-token-plan.secret.json").read_text())
    devices = []
    for device in plan["devices"]:
        refs = [ref for ref in device["references"] if ref.get("kind") == "secrets"]
        if not refs:
            continue
        require(
            len(refs) == 1
            and refs[0]["name"] in COLLECTORS
            and refs[0].get("namespace") == "ihv-cenic",
            "Collector reference differs from supported plan",
        )
        before = device["before"]
        require(
            before.get("credentialsType") == "ACCESS_TOKEN"
            and before.get("id", {}).get("id")
            and before.get("deviceId", {}).get("id") == device["device_id"]
            and isinstance(before.get("credentialsId"), str)
            and isinstance(device.get("new_token"), str)
            and before["credentialsId"]
            and device["new_token"]
            and before["credentialsId"] != device["new_token"],
            "Frozen token plan is invalid",
        )
        devices.append((device, refs[0]["name"]))
    require(
        len(devices) == 2 and {secret for _, secret in devices} == set(COLLECTORS),
        "Frozen plan must contain both supported collectors",
    )
    fingerprint = hashlib.sha256(
        json.dumps({"origin": plan["origin"], "devices": devices}, sort_keys=True).encode()
    ).hexdigest()
    lock = os.open(
        root / "collector-token-rotation.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600
    )
    with os.fdopen(lock, "w") as lock_file:
        os.fchmod(lock_file.fileno(), 0o600)
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another collector rotation is running") from None
        path = root / JOURNAL
        journal = (
            json.loads(path.read_text())
            if path.exists()
            else {
                "schema": 1,
                "planSHA256": fingerprint,
                "collectors": {},
            }
        )
        require(
            journal.get("schema") == 1 and journal.get("planSHA256") == fingerprint,
            "Rotation journal differs from frozen plan",
        )
        results = []
        for device, secret in devices:
            result = rotate_device(plan, device, secret, root, journal)
            results.append(result)
            write_private(root / "collector-token-results.json", results)
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
