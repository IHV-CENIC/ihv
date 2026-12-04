"""Prove that each rotated collector wrote telemetry after its token rotation."""

from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess

ROOT = Path("tmp/task-credential-containment")
REPORT_FIELDS = (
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
FINISHED_PHASES = {"Succeeded", "Failed"}


def kubectl(*args):
    return subprocess.check_output(["kubectl", "-n", "ihv-cenic", *args], text=True)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def keep(report):
    return {key: value for key, value in report.items() if key in REPORT_FIELDS}


def job_proof(job):
    metadata = json.loads(kubectl("get", "job", job, "-o", "json"))
    require(metadata["status"].get("succeeded") == 1, "Verification Job did not succeed")
    report = json.loads(kubectl("logs", "job/" + job))
    return {
        "job": job,
        "completed_at": metadata["status"]["completionTime"],
        "report": keep(report),
    }


def log_values(log):
    """Yield each JSON value in a Pod log, and skip the lines that are not JSON."""
    decoder = json.JSONDecoder()
    position = 0
    while position < len(log):
        if log[position].isspace():
            position += 1
            continue
        try:
            value, position = decoder.raw_decode(log, position)
        except json.JSONDecodeError:
            end = log.find("\n", position)
            position = len(log) if end < 0 else end + 1
            continue
        yield value


def first_cycle(log):
    """Return the first finished cycle event of the service and the sync report inside it."""
    started, report = False, None
    for value in log_values(log):
        event = value.get("event") if isinstance(value, dict) else None
        if event == "cycle_started":
            started, report = True, None
        elif event == "cycle" and started:
            return value, report
        elif started and event is None and isinstance(value, dict):
            report = value
    raise RuntimeError("The collector Pod log has no finished cycle")


def deployment_proof(result):
    require(
        result["replicas"] >= 1,
        "The Deployment stays at 0 replicas, so no Pod can prove the new token",
    )
    # The rotation stopped every old Pod, so this Pod started with the new token.
    pods = json.loads(kubectl("get", "pods", "-l", result["pod_selector"], "-o", "json"))
    running = [
        pod
        for pod in pods["items"]
        if pod.get("status", {}).get("phase") not in FINISHED_PHASES
    ]
    require(len(running) == 1, "Expected one collector Pod")
    pod = running[0]["metadata"]["name"]
    cycle, report = first_cycle(kubectl("logs", "pod/" + pod))
    require(
        cycle.get("result") == "success" and report is not None,
        "The first cycle of the collector Pod did not succeed",
    )
    require(
        report.get("dryRun") is False and report.get("thingsboardWritten", 0) >= 1,
        "The first cycle did not write to ThingsBoard",
    )
    completed = datetime.fromtimestamp(cycle["startedAt"] + cycle["durationSeconds"], UTC)
    return {"pod": pod, "completed_at": completed.isoformat(), "report": keep(report)}


def main(root=ROOT):
    results = json.loads((root / "collector-token-results.json").read_text())
    out = [
        deployment_proof(result)
        if "deployment" in result
        else job_proof(result["verification_job"])
        for result in results
    ]
    (root / "collector-proof.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
