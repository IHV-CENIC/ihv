"""Run pinned copies of a live CronJob's Job template on held nodes and keep their evidence.

Each copy keeps the live template, image, deadline, service account, and Pod labels. Only the
node affinity changes, plus an optional command for one named container. Every container also
gets QUIET_ENV, so a copy sends no email or Slack message. It keeps alert state in a file in
its own Pod, not on the live CronJob. The failure wrapper still saves a failed command's log.
The runner never deletes a probe Job, so the failed-Job sweeper can archive a failure. It
saves each Job's Pods and their events on every poll, because the Job controller deletes a Pod
at its deadline.

Copies start between 15 and 45 seconds past the minute. Some Jobs write state to their own
CronJob, and a write at the minute boundary once stopped the controller from scheduling that
CronJob. The summary reports a minute-level source CronJob that did not schedule in the run.

Example:
    python -m k8s.nodes.native_probe --namespace nrp-thingsboard \
        --cronjob ihv-chirpstack-archive-deadman --prefix deadman-probe-ab12cd \
        --node patternlab.calit2.optiputer.net --out tmp/tasks/dev/<task>/probes
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
import time
from typing import Any

from common.io import kubectl as kubectl_cli

Kubectl = Callable[[Sequence[str], str | None], str]
MAX_NAME = 63
# Env takes precedence over envFrom, so these values also blank the ihv-failure-slack Secret.
QUIET_ENV = {
    "SLACK_WEBHOOK_URL": "",
    "FAILURE_ALERT_WEBHOOK_URL": "",
    "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "0",
    "SEND_FAILURE_ALERTS": "0",
    "FAILURE_ALERT_STATE_BACKEND": "file",
}


def run_kubectl(args: Sequence[str], stdin: str | None = None) -> str:
    """Run kubectl and return its output. This is the default ``Kubectl`` callable.

    Args:
        args: kubectl arguments, including ``-n`` when the command needs a namespace.
        stdin: Optional text for standard input, for example a Job for ``create -f -``.

    Returns:
        Standard output of kubectl.

    Raises:
        common.io.kubectl.KubectlError: If kubectl exits with an error.
    """
    return kubectl_cli.run(*args, input_text=stdin)


def pinned_job(
    cronjob: dict[str, Any],
    node: str,
    name: str,
    *,
    container: str | None = None,
    command: list[str] | None = None,
) -> dict[str, Any]:
    """Return a standalone Job from the CronJob template, required to run on one node."""
    spec = deepcopy(cronjob["spec"]["jobTemplate"]["spec"])
    pod = spec["template"]["spec"]
    pod.setdefault("affinity", {})["nodeAffinity"] = {
        "requiredDuringSchedulingIgnoredDuringExecution": {
            "nodeSelectorTerms": [
                {
                    "matchExpressions": [
                        {"key": "kubernetes.io/hostname", "operator": "In", "values": [node]}
                    ]
                }
            ]
        }
    }
    for each in pod.get("initContainers", []) + pod["containers"]:
        kept = [entry for entry in each.get("env", []) if entry["name"] not in QUIET_ENV]
        each["env"] = kept + [
            {"name": name, "value": value} for name, value in QUIET_ENV.items()
        ]
    if command is not None:
        matches = [c for c in pod["containers"] if c["name"] == container]
        if len(matches) != 1:
            raise ValueError(f"No single container named {container!r}")
        matches[0]["command"] = command
        matches[0].pop("args", None)
    source = cronjob["metadata"]["name"]
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": cronjob["metadata"]["namespace"],
            "labels": {
                "app.kubernetes.io/name": "node-review-probe",
                "app.kubernetes.io/part-of": "ihv-observability",
            },
            "annotations": {
                "ihv-cenic.org/probe-node": node,
                "ihv-cenic.org/probe-source": f"cronjob/{source}",
            },
        },
        "spec": spec,
    }


def creation_delay(now: datetime) -> float:
    """Return the seconds to wait so Jobs start between 15 and 45 seconds past the minute."""
    second = now.second + now.microsecond / 1_000_000
    if 15 <= second <= 45:
        return 0.0
    return (15 - second) % 60


def outcome(job: dict[str, Any]) -> str:
    """Return Complete, the failure reason, or Unfinished for one Job."""
    conditions = {c["type"]: c for c in job.get("status", {}).get("conditions", [])}
    if conditions.get("Complete", {}).get("status") == "True":
        return "Complete"
    failed = conditions.get("Failed", {})
    if failed.get("status") == "True":
        return failed.get("reason", "Failed")
    return "Unfinished"


@dataclass(frozen=True)
class Probe:
    """One probe batch: the source CronJob, its held nodes, and the evidence folder."""

    namespace: str
    cronjob: str
    prefix: str
    nodes: tuple[str, ...]
    out: Path
    container: str | None = None
    command: list[str] | None = None
    timeout: float = 900
    poll: float = 15
    settle: float = 120


def _get(kubectl: Kubectl, namespace: str, *args: str) -> dict[str, Any]:
    return json.loads(kubectl(["-n", namespace, "get", *args, "-o", "json"], None))


def _write(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=1) + "\n")


def _capture(kubectl: Kubectl, probe: Probe, name: str) -> dict[str, Any]:
    """Save the Job, its Pods, and their events. Save logs once the Job has finished."""
    job = _get(kubectl, probe.namespace, "job", name)
    _write(probe.out / f"{name}-job.json", job)
    pods = _get(kubectl, probe.namespace, "pods", "-l", f"job-name={name}")
    if not pods["items"]:
        return job
    _write(probe.out / f"{name}-pods.json", pods)
    finished = outcome(job) != "Unfinished"
    for pod in pods["items"]:
        pod_name = pod["metadata"]["name"]
        selector = f"involvedObject.name={pod_name}"
        events = _get(kubectl, probe.namespace, "events", "--field-selector", selector)
        if events["items"]:
            _write(probe.out / f"{pod_name}-events.json", events)
        if finished:
            try:
                logs = kubectl(
                    [
                        "-n",
                        probe.namespace,
                        "logs",
                        pod_name,
                        "--all-containers",
                        "--timestamps",
                    ],
                    None,
                )
            except kubectl_cli.KubectlError as error:
                logs = f"logs unavailable: {(error.stderr or '').strip() or error}\n"
            (probe.out / f"{pod_name}.log").write_text(logs)
    return job


def _row(probe: Probe, name: str, node: str, job: dict[str, Any]) -> dict[str, Any]:
    """Summarize one probe from its Job and the last Pod list that the runner saved."""
    pods_file = probe.out / f"{name}-pods.json"
    pods = json.loads(pods_file.read_text())["items"] if pods_file.exists() else []
    startup = None
    exits = []
    for pod in pods:
        created = datetime.fromisoformat(pod["metadata"]["creationTimestamp"])
        for status in pod.get("status", {}).get("containerStatuses", []):
            state = status.get("state", {})
            started = (state.get("running") or state.get("terminated") or {}).get("startedAt")
            if started:
                startup = int((datetime.fromisoformat(started) - created).total_seconds())
            if "terminated" in state:
                exits.append(state["terminated"].get("exitCode"))
    return {
        "job": name,
        "node": node,
        "result": outcome(job),
        "exit_codes": exits,
        "startup_seconds": startup,
    }


def run(
    probe: Probe,
    kubectl: Kubectl = run_kubectl,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Create one pinned copy per node, wait for each, and write ``results.json``."""
    names = [f"{probe.prefix}-{index}" for index in range(len(probe.nodes))]
    if any(len(name) > MAX_NAME for name in names):
        raise ValueError(f"Probe Job names must have at most {MAX_NAME} characters")
    probe.out.mkdir(parents=True, exist_ok=True)
    source = _get(kubectl, probe.namespace, "cronjob", probe.cronjob)
    _write(probe.out / f"{probe.cronjob}-cronjob-before.json", source)
    before = source.get("status", {}).get("lastScheduleTime")

    sleep(creation_delay(now()))
    created_at = monotonic()
    for name, node in zip(names, probe.nodes, strict=True):
        job = pinned_job(source, node, name, container=probe.container, command=probe.command)
        kubectl(["create", "-f", "-"], json.dumps(job))

    pending = dict(zip(names, probe.nodes, strict=True))
    finished: dict[str, dict[str, Any]] = {}
    deadline = created_at + probe.timeout
    while pending and monotonic() < deadline:
        sleep(probe.poll)
        for name in list(pending):
            job = _capture(kubectl, probe, name)
            if outcome(job) != "Unfinished":
                finished[name] = _row(probe, name, pending.pop(name), job)
    for name, node in pending.items():
        finished[name] = _row(probe, name, node, _capture(kubectl, probe, name))

    remaining = probe.settle - (monotonic() - created_at)
    if remaining > 0:
        sleep(remaining)
    after = _get(kubectl, probe.namespace, "cronjob", probe.cronjob)
    _write(probe.out / f"{probe.cronjob}-cronjob-after.json", after)
    last = after.get("status", {}).get("lastScheduleTime")
    schedule = source["spec"]["schedule"]
    summary = {
        "namespace": probe.namespace,
        "cronjob": probe.cronjob,
        "schedule": schedule,
        "last_schedule_before": before,
        "last_schedule_after": last,
        "source_stalled": schedule == "* * * * *" and (not last or last == before),
        "probes": [finished[name] for name in names],
    }
    _write(probe.out / "results.json", summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    """Run one probe batch and return 1 when a probe failed or the source CronJob stalled."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--cronjob", required=True)
    parser.add_argument("--prefix", required=True, help="Job name prefix, unique per batch")
    parser.add_argument("--node", action="append", required=True, dest="nodes")
    parser.add_argument("--out", type=Path, required=True, help="Evidence folder")
    parser.add_argument("--container", help="Container whose command --command-json replaces")
    parser.add_argument(
        "--command-json", help='Replacement command, such as ["python3", "-c", "..."]'
    )
    parser.add_argument("--timeout", type=float, default=900)
    options = parser.parse_args(argv)
    if (options.container is None) != (options.command_json is None):
        parser.error("--container and --command-json go together")
    summary = run(
        Probe(
            namespace=options.namespace,
            cronjob=options.cronjob,
            prefix=options.prefix,
            nodes=tuple(options.nodes),
            out=options.out,
            container=options.container,
            command=json.loads(options.command_json) if options.command_json else None,
            timeout=options.timeout,
        )
    )
    print(json.dumps(summary, indent=1))
    failed = any(row["result"] != "Complete" for row in summary["probes"])
    return 1 if failed or summary["source_stalled"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
