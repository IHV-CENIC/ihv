"""Take one read-only health snapshot of our namespaces, and keep it as evidence.

Run it from the repository root::

    python3 -m k8s.dev.health_snapshot --out FOLDER [--namespace NS ...] [--since TIME]
        [--skip SECTION ...] [--url URL] [--via-pod NAMESPACE/POD[:CONTAINER]]
        [--kafka-pod NAME]

Each section reads only, and none sends a message:

- ``alerts``: the firing alerts of the query set ``ihv_firing_alerts``. An alert of the
  severity ``info`` is data, not a finding. ``--url`` and ``--via-pod`` work as in
  ``k8s.diagnostics.prometheus_query``.
- ``pods``: each Pod in the phase ``Failed`` or ``Unknown``, ``Pending`` for more than 10
  minutes, with a container that waits for a reason such as ``CrashLoopBackOff``, or with a
  container that restarted since TIME. A failed Pod of a Job counts in ``jobs``.
- ``workloads``: each Deployment and StatefulSet with fewer ready or updated replicas than it
  asks for.
- ``cronjobs``: each CronJob that runs on a schedule, has no active Job, and whose last
  schedule is later than its last success.
- ``jobs``: each Job that failed since TIME, 24 hours before the run by default. Its Job, Pods,
  and logs go to ``FOLDER/jobs/<namespace>/<job>/``, because NRP removes finished Pods within
  hours.
- ``endpoints``: an HTTPS GET of each host of the Ingress objects in the HEAD commit, and of
  the splat viewer. No answer, or a status of 500 or more, is a finding.
- ``databases``: each Zalando ``postgresql`` whose status is not ``Running``, and each
  CloudNativePG ``Cluster`` whose phase is not healthy. A hibernated cluster is data.
- ``kafka``: the under-replicated, under-min-ISR, and unavailable partitions, as the broker
  ``--kafka-pod`` in ``nrp-thingsboard`` reads them.
- ``watchdogs``: the heartbeat of each Mac Studio watchdog, as the sensor ingestion API reads
  it in its own Pod. The token stays in that Pod.

The default namespaces are those of IHV, mcp, and coder. Coder is off on purpose, and its
0-replica StatefulSet and 0-instance database give no finding.

A read that fails is a finding of its section. Each section writes ``FOLDER/<section>.json``,
and ``FOLDER/summary.md`` lists skipped sections, failed reads and findings.
Saved logs and exec output are redacted. The exit status is 1 when a section has a finding,
and 2 for a usage error.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from common.io import kubectl
from common.io.redaction import redact
from k8s.dev.apply_committed import run_command
from k8s.diagnostics import prometheus_query
from k8s.images.apply_image_pin import committed_documents
from k8s.jobs import job_evidence
from k8s.jobs.job_evidence import new_folder

# IHV and mcp run in the first two, and coder in the third.
NAMESPACES = ("ihv-cenic", "nrp-thingsboard", "ihv-cenic-coder")
SECTIONS = (
    "alerts",
    "pods",
    "workloads",
    "cronjobs",
    "jobs",
    "endpoints",
    "databases",
    "kafka",
    "watchdogs",
)
# Container wait reasons that need us. ContainerCreating and PodInitializing pass in time.
WAITING = frozenset(
    {
        "CrashLoopBackOff",
        "CreateContainerConfigError",
        "CreateContainerError",
        "ErrImagePull",
        "ImagePullBackOff",
        "InvalidImageName",
        "RunContainerError",
    }
)
# The first of these labels names the object of an alert.
TARGET_LABELS = (
    "cronjob",
    "job_name",
    "pod",
    "statefulset",
    "deployment",
    "daemonset",
    "check",
)
PENDING_LIMIT = timedelta(minutes=10)
SINCE = timedelta(hours=24)
HEALTHY_CNPG = "Cluster in healthy state"
REQUEST_SECONDS = 30
PROCESS_SECONDS = 90
HTTP_SECONDS = 20
# The splat viewer is a path of the map host, so the Ingress hosts do not name it.
EXTRA_URLS = ("https://map-ihv-cenic.nrp-nautilus.io/splats/",)
KAFKA_NAMESPACE = "nrp-thingsboard"
KAFKA_POD = "thingsboard-native-kafka-2"
KAFKA_FLAGS = (
    "under-replicated-partitions",
    "under-min-isr-partitions",
    "unavailable-partitions",
)
# A small heap keeps the admin client from taking memory from the broker. Tests set KAFKA_BIN.
KAFKA_SCRIPT = (
    "export KAFKA_HEAP_OPTS='-Xmx256m -Xms64m'; B=${KAFKA_BIN:-/opt/bitnami/kafka/bin}; "
    f"for flag in {' '.join(KAFKA_FLAGS)}; do "
    'echo "$flag $($B/kafka-topics.sh --bootstrap-server localhost:9092 --describe '
    "--$flag | grep -c 'Partition:')\"; done"
)
WATCHDOG_NAMESPACE = "ihv-cenic"
WATCHDOG_POD = "deploy/map-sensor-ingestion"
WATCHDOG_CONTAINER = "api"
WATCHDOGS = ("chirpstack-archive", "chirpstack-archive-backup")
# The same limit as the heartbeat rules of k8s/monitoring/ihv-cronjob-alerts.yaml.
HEARTBEAT_SECONDS = 180
WATCHDOG_URL = "http://127.0.0.1:8080/chirpstack-integration/watchdog-heartbeat?watchdog_id="
# The API Pod runs this program with ``python3 - URL ID ...``. It reads the token from its own
# env and prints one JSON line for each watchdog, without the token.
WATCHDOG_PROGRAM = """\
import json, os, sys, urllib.request
token = os.environ.get("SENSOR_INGESTION_TOKEN", "")
base = sys.argv[1]
keys = ("healthy", "failedChecks", "observedAt", "ageSeconds")
for watchdog in sys.argv[2:]:
    headers = {"Authorization": "Bearer " + token}
    request = urllib.request.Request(base + watchdog, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = json.load(response)
        row = {"watchdog": watchdog, **{key: body.get(key) for key in keys}}
    except Exception as error:
        row = {"watchdog": watchdog, "error": type(error).__name__ + ": " + str(error)[:200]}
    print(json.dumps(row))
"""
READ_ERRORS = (
    kubectl.KubectlError,
    subprocess.TimeoutExpired,
    OSError,
    ValueError,
    KeyError,
    SystemExit,
)


@dataclass
class Section:
    """The result of one section.

    Attributes:
        name: Section name, one of ``SECTIONS``.
        findings: One line for each thing that needs us.
        data: What the section read, for the record.
        incomplete: The section could not finish its reads.
    """

    name: str
    findings: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    incomplete: bool = False


def parse_time(text: str) -> datetime:
    """Return the UTC time of a Kubernetes or RFC 3339 timestamp.

    Raises:
        ValueError: If the text is not a timestamp.
    """

    value = datetime.fromisoformat(text)
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def items(value: object) -> list[dict[str, Any]]:
    """Return the ``items`` of a kubectl list, or an empty list."""

    found = value.get("items") if isinstance(value, Mapping) else None
    return [item for item in found or [] if isinstance(item, dict)]


def owned_by_job(obj: Mapping[str, Any]) -> bool:
    """Return whether a Job owns the object."""

    owners = obj.get("metadata", {}).get("ownerReferences") or []
    return any(owner.get("kind") == "Job" for owner in owners)


def alert_findings(report: Mapping[str, Any]) -> list[str]:
    """Return one line for each firing alert of the set that is not of the severity ``info``.

    Args:
        report: Report of ``prometheus_query.query_set_report`` for ``ihv_firing_alerts``.
    """

    findings = []
    for name in ("firing", "ihv_elsewhere"):
        for series in report["results"].get(name, {}).get("result", []):
            labels = series["metric"]
            if labels.get("severity") == "info":
                continue
            target = next(
                (labels[key] for key in TARGET_LABELS if key in labels),
                "",
            )
            findings.append(
                " ".join(
                    part
                    for part in (labels.get("alertname", "?"), labels.get("namespace"), target)
                    if part
                )
            )
    return sorted(findings)


def pod_findings(
    namespace: str, pods: Iterable[Mapping[str, Any]], now: datetime, since: datetime
) -> list[str]:
    """Return the Pods that fail or wait too long, and their containers that need us.

    Args:
        namespace: Namespace of the Pods.
        pods: Pods from ``kubectl get pods -o json``.
        now: Time of the read.
        since: A container that stopped at or after this time restarted, which is a finding.
    """

    findings = []
    for pod in pods:
        name = f"{namespace}/{pod['metadata']['name']}"
        status = pod.get("status", {})
        phase = status.get("phase", "Unknown")
        if phase == "Unknown" or (phase == "Failed" and not owned_by_job(pod)):
            findings.append(f"{name} is {phase}")
        created = pod["metadata"].get("creationTimestamp")
        if phase == "Pending" and created and now - parse_time(created) > PENDING_LIMIT:
            findings.append(f"{name} is Pending since {created}")
        statuses = status.get("initContainerStatuses", []) + status.get(
            "containerStatuses", []
        )
        for container in statuses:
            label = f"{name} container {container['name']}"
            reason = (container.get("state", {}).get("waiting") or {}).get("reason")
            if reason in WAITING:
                findings.append(f"{label} waits: {reason}")
            last = (container.get("lastState") or {}).get("terminated") or {}
            if last.get("finishedAt") and parse_time(last["finishedAt"]) >= since:
                findings.append(
                    f"{label} restarted {container.get('restartCount', 0)} times, last stop "
                    f"{last['finishedAt']}: {last.get('reason')} exit {last.get('exitCode')}"
                )
    return findings


def workload_findings(namespace: str, workloads: Iterable[Mapping[str, Any]]) -> list[str]:
    """Return each Deployment or StatefulSet with too few ready or updated replicas."""

    findings = []
    for workload in workloads:
        wanted = workload.get("spec", {}).get("replicas", 1)
        status = workload.get("status", {})
        ready = status.get("readyReplicas", 0)
        updated = status.get("updatedReplicas", 0)
        if wanted and (ready < wanted or updated < wanted):
            findings.append(
                f"{namespace}/{workload['kind']}/{workload['metadata']['name']}: "
                f"ready {ready}/{wanted}, updated {updated}/{wanted}"
            )
    return findings


def cronjob_findings(namespace: str, cronjobs: Iterable[Mapping[str, Any]]) -> list[str]:
    """Return each CronJob on a schedule whose last schedule did not succeed.

    A CronJob with an active Job is still running, so it is not a finding.
    """

    findings = []
    for cronjob in cronjobs:
        status = cronjob.get("status", {})
        if cronjob.get("spec", {}).get("suspend") or status.get("active"):
            continue
        scheduled = status.get("lastScheduleTime")
        succeeded = status.get("lastSuccessfulTime")
        if scheduled and (succeeded is None or parse_time(succeeded) < parse_time(scheduled)):
            findings.append(
                f"{namespace}/{cronjob['metadata']['name']}: last schedule {scheduled}, "
                f"last success {succeeded or 'none'}"
            )
    return findings


def failed_since(
    jobs: Iterable[Mapping[str, Any]], since: datetime
) -> list[Mapping[str, Any]]:
    """Return the Jobs made at or after ``since`` whose ``Failed`` condition is true."""

    return [
        job
        for job in jobs
        if parse_time(job["metadata"]["creationTimestamp"]) >= since
        and any(
            condition.get("type") == "Failed" and condition.get("status") == "True"
            for condition in job.get("status", {}).get("conditions") or []
        )
    ]


def failure_reason(job: Mapping[str, Any]) -> str:
    """Return the reason of the ``Failed`` condition of a Job."""

    for condition in job.get("status", {}).get("conditions") or []:
        if condition.get("type") == "Failed":
            return str(condition.get("reason") or "")
    return ""


def endpoint_finding(url: str, status: int | None, error: str) -> str | None:
    """Return a finding for a URL with no answer or a server error, else ``None``."""

    if status is None:
        return f"{url}: no answer: {error}"
    if status >= 500:
        return f"{url}: HTTP {status}"
    return None


def database_findings(
    namespace: str,
    zalando: Iterable[Mapping[str, Any]],
    clusters: Iterable[Mapping[str, Any]],
) -> list[str]:
    """Return each Zalando or CloudNativePG cluster that is not healthy.

    A CloudNativePG cluster with the annotation ``cnpg.io/hibernation: on`` is skipped.
    """

    findings = []
    for postgresql in zalando:
        state = postgresql.get("status", {}).get("PostgresClusterStatus")
        if state != "Running":
            findings.append(f"{namespace}/{postgresql['metadata']['name']}: Zalando {state}")
    for cluster in clusters:
        annotations = cluster["metadata"].get("annotations") or {}
        if annotations.get("cnpg.io/hibernation") == "on":
            continue
        phase = cluster.get("status", {}).get("phase")
        if phase != HEALTHY_CNPG:
            findings.append(
                f"{namespace}/{cluster['metadata']['name']}: CloudNativePG {phase}"
            )
    return findings


def kafka_counts(text: str) -> dict[str, int | None]:
    """Return the partition count of each flag in ``KAFKA_FLAGS``, ``None`` when missing."""

    counts: dict[str, int | None] = dict.fromkeys(KAFKA_FLAGS)
    for line in text.splitlines():
        flag, _, count = line.strip().partition(" ")
        if flag in counts and count.isdigit():
            counts[flag] = int(count)
    return counts


def kafka_findings(counts: Mapping[str, int | None]) -> list[str]:
    """Return a finding for each flag with partitions or without a count."""

    return [
        f"{flag}: {'no count' if count is None else count}"
        for flag, count in counts.items()
        if count != 0
    ]


def watchdog_rows(text: str) -> list[dict[str, Any]]:
    """Return the JSON rows of ``WATCHDOG_PROGRAM``.

    Raises:
        ValueError: If a line is not a JSON object.
    """

    rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("a watchdog row is not a JSON object")
    return rows


def watchdog_findings(rows: Iterable[Mapping[str, Any]], expected: Sequence[str]) -> list[str]:
    """Return each watchdog with a failed read, a failed check, an old heartbeat, or no row."""

    findings = []
    seen = set()
    for row in rows:
        name = row.get("watchdog")
        seen.add(name)
        age = row.get("ageSeconds")
        if row.get("error"):
            findings.append(f"{name}: {row['error']}")
        elif row.get("healthy") is not True:
            findings.append(f"{name}: not healthy, failed checks {row.get('failedChecks')}")
        elif not isinstance(age, int | float) or age > HEARTBEAT_SECONDS:
            findings.append(f"{name}: heartbeat age {age} s")
    findings += [f"{name}: no row" for name in expected if name not in seen]
    return findings


def ingress_hosts(run: Callable[..., Any], repo: str, commit: str) -> list[str]:
    """Return the hosts of each Ingress in the commit, outside ``tmp/`` and ``k8s/archive/``.

    Raises:
        SystemExit: If Git cannot read a file of the commit.
    """

    listed = run(
        [
            "git",
            "-C",
            repo,
            "grep",
            "-l",
            "-e",
            "kind: Ingress",
            commit,
            "--",
            "*.yaml",
            "*.yml",
        ]
    )
    hosts = set()
    for line in listed.stdout.splitlines():
        path = line.removeprefix(f"{commit}:")
        if path.startswith(("tmp/", "k8s/archive/")):
            continue
        for document in committed_documents(run, repo, commit, path):
            if isinstance(document, dict) and document.get("kind") == "Ingress":
                for rule in document.get("spec", {}).get("rules") or []:
                    if rule.get("host"):
                        hosts.add(rule["host"])
    return sorted(hosts)


def http_status(url: str, timeout: int = HTTP_SECONDS) -> tuple[int | None, float, str]:
    """Return the HTTP status of a GET, its seconds, and the error when no answer came."""

    started = time.monotonic()
    request = Request(url, headers={"User-Agent": "health-snapshot"})
    try:
        with urlopen(request, timeout=timeout) as response:
            status: int | None = response.status
            error = ""
    except HTTPError as http_error:
        # The error holds the open answer, so close it.
        http_error.close()
        status, error = http_error.code, ""
    except (URLError, OSError) as failure:
        status, error = None, str(getattr(failure, "reason", failure))
    return status, round(time.monotonic() - started, 2), error


def get_list(namespace: str, kind: str) -> list[dict[str, Any]]:
    """Return the objects of one kind in a namespace.

    Raises:
        kubectl.KubectlError: If kubectl fails.
        subprocess.TimeoutExpired: If kubectl runs too long.
    """

    return items(
        kubectl.run_json(
            "get",
            kind,
            "-o",
            "json",
            namespace=namespace,
            request_timeout=REQUEST_SECONDS,
            timeout=PROCESS_SECONDS,
        )
    )


def exec_text(
    namespace: str,
    target: str,
    command: Sequence[str],
    *,
    container: str | None = None,
    stdin: str | None = None,
) -> str:
    """Return the redacted output of a command in a Pod.

    Raises:
        kubectl.KubectlError: If the exec or the command fails.
        subprocess.TimeoutExpired: If the exec runs too long.
    """

    options = ["-i"] if stdin is not None else []
    if container is not None:
        options += ["-c", container]
    output = kubectl.run(
        "exec",
        *options,
        target,
        "--",
        *command,
        namespace=namespace,
        request_timeout=REQUEST_SECONDS,
        timeout=PROCESS_SECONDS,
        input_text=stdin,
    )
    return redact(output)


def save_job(folder: Path, namespace: str, job: Mapping[str, Any]) -> list[str]:
    """Save a failed Job, its Pods, and the redacted logs of their containers.

    Returns:
        Capture gaps for the summary, including unavailable Pods and failed reads.

    Raises:
        OSError: If a file cannot be written.
    """

    target = folder / "jobs" / namespace / job["metadata"]["name"]
    target.mkdir(parents=True, exist_ok=True)
    (target / "job.json").write_text(json.dumps(job_evidence.scrub(job), indent=2) + "\n")
    try:
        pods = job_evidence.read_pods(namespace, job["metadata"]["uid"])
    except READ_ERRORS as error:
        message = f"Pod read failed: {redact(str(error))}"
        (target / "pods-error.txt").write_text(message + "\n")
        return [message]
    (target / "pods.json").write_text(json.dumps(job_evidence.scrub(pods), indent=2) + "\n")
    gaps = job_evidence.inventory_gaps(job, pods)
    for pod in pods:
        for container in job_evidence.containers(pod):
            path = target / f"{container.pod}--{container.name}.log"
            try:
                path.write_text(redact(job_evidence.read_log(namespace, container)))
            except READ_ERRORS as error:
                message = f"log read failed: {redact(str(error))}"
                path.write_text(message + "\n")
                gaps.append(f"{path.name}: {message}")
    return gaps


@dataclass(frozen=True)
class Options:
    """The settings of one snapshot.

    Attributes:
        folder: New folder of the evidence.
        namespaces: Namespaces to read.
        since: Earliest creation time of a failed Job to report.
        now: Time of the run.
        url: Prometheus base URL.
        via: Pod that sends the Prometheus requests, or ``None``.
        kafka_pod: Kafka broker Pod in ``KAFKA_NAMESPACE``.
    """

    folder: Path
    namespaces: tuple[str, ...]
    since: datetime
    now: datetime
    url: str
    via: prometheus_query.PodTarget | None
    kafka_pod: str


def read_alerts(options: Options, section: Section) -> None:
    """Fill the section ``alerts``."""

    query_set = prometheus_query.load_query_set(
        "ihv_firing_alerts", [f"namespaces={'|'.join(options.namespaces)}"]
    )
    report = prometheus_query.query_set_report(
        query_set, url=options.url, window={}, timeout=60, via=options.via
    )
    section.data["results"] = report["results"]
    valid = {}
    for name in query_set.queries:
        result = report["results"].get(name)
        if isinstance(result, dict) and isinstance(result.get("result"), list):
            valid[name] = result
        else:
            section.incomplete = True
            section.findings.append(f"{name}: missing alert result")
    section.findings += alert_findings({"results": valid})


def read_pods(options: Options, section: Section) -> None:
    """Fill the section ``pods``."""

    for namespace in options.namespaces:
        pods = get_list(namespace, "pods")
        section.data[namespace] = {"pods": len(pods)}
        section.findings += pod_findings(namespace, pods, options.now, options.since)


def read_workloads(options: Options, section: Section) -> None:
    """Fill the section ``workloads``."""

    for namespace in options.namespaces:
        workloads = get_list(namespace, "deployments,statefulsets")
        section.data[namespace] = {"workloads": len(workloads)}
        section.findings += workload_findings(namespace, workloads)


def read_cronjobs(options: Options, section: Section) -> None:
    """Fill the section ``cronjobs``."""

    for namespace in options.namespaces:
        cronjobs = get_list(namespace, "cronjobs")
        section.data[namespace] = {"cronjobs": len(cronjobs)}
        section.findings += cronjob_findings(namespace, cronjobs)


def read_jobs(options: Options, section: Section) -> None:
    """Fill the section ``jobs``, and save each failed Job."""

    for namespace in options.namespaces:
        failed = failed_since(get_list(namespace, "jobs"), options.since)
        section.data[namespace] = [job["metadata"]["name"] for job in failed]
        for job in failed:
            label = f"{namespace}/{job['metadata']['name']}"
            section.findings.append(f"{label} failed: {failure_reason(job)}")
            for gap in save_job(options.folder, namespace, job):
                section.incomplete = True
                section.findings.append(f"{label}: {gap}")


def read_endpoints(options: Options, section: Section) -> None:
    """Fill the section ``endpoints``."""

    urls = [f"https://{host}/" for host in ingress_hosts(run_command, ".", "HEAD")]
    for url in [*urls, *EXTRA_URLS]:
        status, seconds, error = http_status(url)
        if status is None:
            section.incomplete = True
            error = redact(error)
        section.data[url] = {"status": status, "seconds": seconds, "error": error}
        if finding := endpoint_finding(url, status, error):
            section.findings.append(finding)


def read_databases(options: Options, section: Section) -> None:
    """Fill the section ``databases``."""

    for namespace in options.namespaces:
        zalando = get_list(namespace, "postgresql")
        clusters = get_list(namespace, "clusters.postgresql.cnpg.io")
        section.data[namespace] = {
            "zalando": {
                pg["metadata"]["name"]: pg.get("status", {}).get("PostgresClusterStatus")
                for pg in zalando
            },
            "cloudnativepg": {
                cluster["metadata"]["name"]: cluster.get("status", {}).get("phase")
                for cluster in clusters
            },
        }
        section.findings += database_findings(namespace, zalando, clusters)


def read_kafka(options: Options, section: Section) -> None:
    """Fill the section ``kafka``."""

    text = exec_text(KAFKA_NAMESPACE, options.kafka_pod, ["bash", "-c", KAFKA_SCRIPT])
    counts = kafka_counts(text)
    section.data = {"pod": options.kafka_pod, "counts": counts}
    section.findings += kafka_findings(counts)


def read_watchdogs(options: Options, section: Section) -> None:
    """Fill the section ``watchdogs``."""

    text = exec_text(
        WATCHDOG_NAMESPACE,
        WATCHDOG_POD,
        ["python3", "-", WATCHDOG_URL, *WATCHDOGS],
        container=WATCHDOG_CONTAINER,
        stdin=WATCHDOG_PROGRAM,
    )
    rows = watchdog_rows(text)
    section.data["rows"] = rows
    section.findings += watchdog_findings(rows, WATCHDOGS)


READERS: dict[str, Callable[[Options, Section], None]] = {
    "alerts": read_alerts,
    "pods": read_pods,
    "workloads": read_workloads,
    "cronjobs": read_cronjobs,
    "jobs": read_jobs,
    "endpoints": read_endpoints,
    "databases": read_databases,
    "kafka": read_kafka,
    "watchdogs": read_watchdogs,
}


def run_section(name: str, options: Options) -> Section:
    """Run one section. A failed read becomes a finding of the section."""

    section = Section(name)
    try:
        READERS[name](options, section)
    except READ_ERRORS as error:
        section.incomplete = True
        section.findings.append(f"read failed: {redact(str(error))}")
    return section


def summary_text(sections: Sequence[Section], options: Options) -> str:
    """Return the Markdown summary of the snapshot."""

    lines = [
        f"# Health snapshot {options.now.strftime('%Y-%m-%dT%H:%M:%SZ')}",
        "",
        f"Namespaces: {', '.join(options.namespaces)}. Failed Jobs since "
        f"{options.since.strftime('%Y-%m-%dT%H:%M:%SZ')}.",
        "",
    ]
    skipped = sorted(set(SECTIONS) - {section.name for section in sections})
    incomplete = [section.name for section in sections if section.incomplete]
    if skipped:
        lines.extend([f"Skipped sections: {', '.join(skipped)}", ""])
    if incomplete:
        lines.extend([f"Incomplete reads: {', '.join(incomplete)}", ""])
    for section in sections:
        lines.append(f"## {section.name}: {len(section.findings)} findings")
        lines.append("")
        lines += [f"- {finding}" for finding in section.findings] or ["None."]
        lines.append("")
    return "\n".join(lines)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the options.

    Raises:
        SystemExit: With status 2 for a usage error.
    """

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=new_folder, required=True, help="new or empty folder")
    parser.add_argument(
        "--namespace",
        action="append",
        dest="namespaces",
        help=f"repeatable, default: {' '.join(NAMESPACES)}",
    )
    parser.add_argument("--since", type=parse_time, help="earliest failed Job, RFC 3339")
    parser.add_argument("--skip", action="append", default=[], choices=SECTIONS)
    parser.add_argument("--url", default=prometheus_query.DEFAULT_URL)
    parser.add_argument(
        "--via-pod", type=prometheus_query.pod_target, metavar="NAMESPACE/POD[:CONTAINER]"
    )
    parser.add_argument("--kafka-pod", default=KAFKA_POD)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, *, now: datetime | None = None) -> int:
    """Run each section that is not skipped, write the evidence, and print the summary.

    Args:
        argv: Command-line words, or ``None`` for ``sys.argv``.
        now: Time of the run, for tests. Default: the current UTC time.
    """

    args = parse_args(argv)
    moment = now or datetime.now(UTC)
    options = Options(
        folder=args.out,
        namespaces=tuple(args.namespaces or NAMESPACES),
        since=args.since or moment - SINCE,
        now=moment,
        url=args.url,
        via=args.via_pod,
        kafka_pod=args.kafka_pod,
    )
    options.folder.mkdir(parents=True, exist_ok=True)
    sections = [run_section(name, options) for name in SECTIONS if name not in args.skip]
    for section in sections:
        record = {"section": section.name, "findings": section.findings, "data": section.data}
        (options.folder / f"{section.name}.json").write_text(
            json.dumps(record, indent=2) + "\n"
        )
    text = summary_text(sections, options)
    (options.folder / "summary.md").write_text(text)
    sys.stdout.write(text)
    return 1 if any(section.findings for section in sections) else 0


if __name__ == "__main__":
    kubectl.enable_access()
    raise SystemExit(main())
