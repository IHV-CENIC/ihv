"""Qualify a new failure runtime image with probe Pods before its rollout.

Run it from the repository root, after CI publishes the image::

    python3 -m k8s.failure_logging.qualify_runtime render|run --image REF --out FOLDER
        [-n NAMESPACE] [--senders python,rclone] [--consumers bash,archive|none]
        [--hold SECONDS] [--validate-delivery] [--dry-run]

REF is the new image, ``NAME/ihv-failure-runtime@sha256:<64 hex>``. For each sender, the
command makes one probe Pod. Its init container copies the scripts of REF, as each CronJob of
ours does. Its main container runs the wrapper of the sender around
``k8s/failure_logging/probe_command.sh`` of REF. That script prints whether the command sees
the S3 keys, then waits for TERM. The main image of each probe is the pin of a committed file:
the base image of ``k8s/images/Dockerfile.failure-runtime`` for ``python``, and the rclone pin
of ``k8s.jobs.reader_pod`` for ``rclone``. The probe gets the node exclusions of the
``monitoring`` profile. It requires a North America region and prefers ``us-west``.

The sender path is on and each channel is off: ``SEND_FAILURE_ALERTS=1`` with the values of
``derived_job.QUIET_ENV`` for the rest. So the sender runs and sends no email or Slack message.
The probe writes its failure bundle to S3 with the keys of ``s3-credentials``.

Each consumer is a copy of a committed workload, made with ``k8s.jobs.derived_job``. Each
container whose image has the repository of REF gets REF, and the copy keeps the service
account and the deadline of 900 seconds. ``bash`` copies the Job
``failure-log-validation-restart``, whose command fails with 29 under the Bash wrapper of
``alpine/k8s``. Its sender runs with each channel off, as in the probe Pods. With
``--validate-delivery`` it keeps the channels of the manifest, so its failure sends a real
email and Slack message. ``archive`` copies the CronJob ``ihv-failed-job-archive`` with
``derived_job.QUIET_ENV``. It archives the failed Jobs of the look-back window, as each
scheduled run does.

``render`` writes each probe Pod to ``FOLDER/SENDER/pod.json``, and each consumer Job to
``FOLDER/CONSUMER/job.json``. ``run`` also does these steps for each sender, one after the
other:

1. Save the accepted Pod in ``FOLDER/SENDER/created.json``, then wait until it runs.
   A refused create gives the result ``Refused``. An uncertain create leaves ``launch.json``
   for review. Never delete a Pod by name alone. A Pod that does not run keeps its state
   and container logs in ``FOLDER/SENDER``.
2. Follow its log for ``--hold`` seconds, at most 300, then delete it with a grace period, as
   a Job deadline does. Cleanup requires the accepted UID, even after an error.
3. Read its newest bundle back from S3 in one reader Pod of ``k8s.jobs.reader_pod``. A bundle
   from more than 5 minutes before the create belongs to an older probe of the same name.

Then ``run`` creates each consumer Job and follows it to its end in ``FOLDER/CONSUMER``. The
Bash copy passes when it fails, its log shows the persisted bundle and the alert line, and the
listing of ``k8s.failure_logging.read_bundles`` shows the files of that bundle. The archive
copy passes when it succeeds and reads both namespaces.

The build of the runtime image copies only listed files, so
``k8s/images/failure-runtime-sources.list`` lists the probe command. Only an image built with
that list can pass. ``run`` writes ``FOLDER/summary.json`` with each failed check of each
sender and consumer, and deletes only its own Pods. The consumer Jobs stay, so their TTL or the
failed-Job archive takes them. The Bash copy fails on purpose, so ``run`` deletes it after its
checks, before ``KubeJobFailed`` fires. Its Job, Pods, events, and logs stay in the folder.
``--dry-run`` sends each probe and consumer with
``--dry-run=server`` only. Exit status: 0 when each sender and consumer passes, 1 when a check
fails, and 2 for a usage error or when the server refuses a probe, a consumer, or the reader.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Collection, Sequence
import contextlib
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any, Protocol

from common.io import kubectl
from common.io.cluster_access import AccessRequest, operator_access
from common.io.kubectl import KubectlError
from common.io.redaction import redact
from k8s.failure_logging import read_bundles
from k8s.jobs import derived_job, job_evidence, reader_pod
from k8s.jobs.derived_job import QUIET_ENV
from k8s.jobs.follow_job import EXIT_STATUS, uid_of
from k8s.jobs.job_evidence import (
    PROCESS_SECONDS,
    REFUSED,
    REQUEST_SECONDS,
    new_folder,
    read_object,
    scrub,
)
from k8s.nodes.cluster_node_exclusions import constrain_job_nodes
from k8s.nodes.region_rules import set_region

RUNTIME = re.compile(r"[^@\s]+/ihv-failure-runtime@sha256:[0-9a-f]{64}")
MANAGER_LABEL = "app.kubernetes.io/managed-by"
MANAGER = "k8s.failure_logging.qualify_runtime"
SCRIPTS = "/scripts"
PROBE_COMMAND = f"{SCRIPTS}/k8s/failure_logging/probe_command.sh"
LOG_BUCKET = "ihv-cenic"
LOG_PREFIX = "_logs"
HOLD_SECONDS = 10
# The probe command waits 600 seconds, so a longer hold would end it before TERM.
MAX_HOLD_SECONDS = 300
READER_SECONDS = 900
WAIT_SECONDS = 300
DELETE_SECONDS = 120
GRACE_SECONDS = 60
POD_DEADLINE_SECONDS = 900
# The sender runs, and each channel stays off.
SENDER_PROBE_ENV = {**QUIET_ENV, "SEND_FAILURE_ALERTS": "1", "SEND_RECOVERY_ALERTS": "1"}
# The probe log shows these lines when the command ran and got TERM.
PROBE_LINES = (
    "probe started",
    "probe waits for TERM",
    "command lacks the access key ID",
    "command lacks the secret key",
    "command got TERM",
)
STAMP = "%m%d%H%M%S"
# The folder of a bundle is the UTC time of the failure, such as 20261224T030512Z.
BUNDLE_STAMP = "%Y%m%dT%H%M%SZ"
# A bundle may be this much older than the create, for a clock of a node that runs behind.
CLOCK_MARGIN = timedelta(minutes=5)
# A failed check of these kinds means that the probe has no log or bundle to check.
NO_EVIDENCE = frozenset({"create", "running", "probe"})
FILE_MARK = "=== "
# The reader prints each file of the newest bundle of each probe after a mark line,
# NAME/FOLDER/FILE, or NAME/ for a probe without a bundle. The echo ends a file without a
# newline, so the next mark starts a line.
READBACK_SCRIPT = """base=$1; shift
for name in "$@"; do
    newest=$(rclone lsf --dirs-only "$base/$name" 2>/dev/null | sort | tail -n 1)
    [ -n "$newest" ] || { echo "=== $name/"; continue; }
    for file in $(rclone lsf --files-only "$base/$name/$newest"); do
        echo "=== $name/$newest$file"
        rclone cat "$base/$name/$newest$file"
        echo
    done
done
"""


@dataclass(frozen=True)
class Sender:
    """One failure-logging wrapper, as a probe runs it.

    Attributes:
        container: Name of the main container.
        source: Reader profile whose committed file pins the main image.
        command: Wrapper command, with the probe command at its end.
        bundle_lines: File and line pairs that the bundle of a probe holds. Each wrapper
            writes its own files.
        env: Environment of this wrapper, in addition to the common probe environment.
        alert_line: Line that the sender prints in the probe log, or ``None`` when the
            wrapper image has no Python to run the sender.
    """

    container: str
    source: reader_pod.Profile
    command: tuple[str, ...]
    bundle_lines: tuple[tuple[str, str], ...]
    env: tuple[tuple[str, str], ...] = ()
    alert_line: str | None = None


SENDERS = {
    "python": Sender(
        "backup",
        reader_pod.Profile("k8s/images/Dockerfile.failure-runtime", "python", "sh"),
        (
            "python",
            "-u",
            "-m",
            "k8s.failure_logging.run_with_python_failure_logging",
            "--",
            "/bin/sh",
            PROBE_COMMAND,
        ),
        (
            ("metadata.env", "reason=wrapped command failed with exit code 143"),
            ("wrapped-command.env", "exit_code=143"),
            ("wrapped-command.env", "received_signal=15"),
            ("stdout.log", "command got TERM"),
        ),
        (
            ("PYTHONPATH", SCRIPTS),
            ("PYTHONDONTWRITEBYTECODE", "1"),
            ("PERSIST_COMMAND_LOGS_ONLY", "1"),
            ("PERSIST_HELPER_TIMEOUT_SECONDS", "10"),
        ),
        "SMTP alerting suppressed; FAILURE_ALERT_NOTIFICATIONS_ENABLED is disabled.",
    ),
    "rclone": Sender(
        "copy",
        reader_pod.PROFILES["rclone"],
        (
            f"{SCRIPTS}/k8s/failure_logging/run_with_rclone_failure_logging.sh",
            "/bin/sh",
            PROBE_COMMAND,
        ),
        (
            ("metadata.env", "exit_code=143"),
            ("command.txt", PROBE_COMMAND),
            ("stdout.log", "command got TERM"),
        ),
        alert_line="WARNING: Python runtime not found; skipping SMTP failure alert",
    ),
}


@dataclass(frozen=True)
class Consumer:
    """A committed workload whose copy runs with the new runtime.

    Attributes:
        manifest: Path of the committed manifest.
        kind: ``Job`` or ``CronJob``.
        workload: Name of the workload in the manifest.
        container: Container whose log the checks read.
        outcome: Follow outcome of a copy that passes. The Bash command fails on purpose.
        log_lines: Lines that the log of the container shows.
        bundle_files: Files of the bundle that the log names. Empty for a copy without one.
        alerts: Whether the copy runs the failure-alert sender.
        delete: Whether the command deletes the copy after its checks. A copy that fails on
            purpose would else fire ``KubeJobFailed`` until its TTL ends.
    """

    manifest: str
    kind: str
    workload: str
    container: str
    outcome: str
    log_lines: tuple[str, ...]
    bundle_files: tuple[str, ...] = ()
    alerts: bool = False
    delete: bool = False


CONSUMERS = {
    "bash": Consumer(
        "notebooks/k8s/failure-log-validation-restart.job.yaml",
        "Job",
        "failure-log-validation-restart",
        "validation",
        "failed",
        ("Wrapped command failed with exit code 29", "Persisted failure logs to s3://"),
        ("metadata.txt", "job-logs.txt", "pods.txt"),
        alerts=True,
        delete=True,
    ),
    "archive": Consumer(
        "k8s/monitoring/failed-job-archive.yaml",
        "CronJob",
        "ihv-failed-job-archive",
        "archive",
        "succeeded",
        (
            "ihv-cenic: ",
            "nrp-thingsboard: ",
            "Job failure states within the look-back window.",
        ),
    ),
}
CONSUMER_DEADLINE_SECONDS = 900
CONSUMER_FOLLOW_SECONDS = 1800
OUTCOMES = {status: outcome for outcome, status in EXIT_STATUS.items()}
# A sender that delivers prints neither line.
NO_DELIVERY_LINES = ("SMTP alerting suppressed", "SMTP alerting skipped")


def probe_pod(
    sender_name: str, name: str, namespace: str, runtime: str, image: str
) -> dict[str, Any]:
    """Return the probe Pod of a sender, with the node exclusions and the region rule.

    Args:
        sender_name: Key of ``SENDERS``.
        name: Pod name.
        namespace: Namespace of the Pod.
        runtime: New failure runtime image.
        image: Main image of the sender.
    """

    sender = SENDERS[sender_name]
    secret = {"name": "s3-credentials"}
    env: list[dict[str, Any]] = [
        {
            "name": "POD_NAMESPACE",
            "valueFrom": {"fieldRef": {"fieldPath": "metadata.namespace"}},
        },
        {"name": "RESOURCE_TYPE", "value": "job"},
        {"name": "RESOURCE_NAME", "value": name},
        {"name": "HOME", "value": "/tmp"},
        {"name": "FAILURE_LOG_HIDE_S3_KEYS", "value": "1"},
        *({"name": key, "value": value} for key, value in sender.env),
        *({"name": key, "value": value} for key, value in SENDER_PROBE_ENV.items()),
    ]
    for key, value_key in (
        ("LOG_S3_ENDPOINT_URL", "S3_ENDPOINT_URL"),
        ("AWS_ACCESS_KEY_ID", "AWS_ACCESS_KEY_ID"),
        ("AWS_SECRET_ACCESS_KEY", "AWS_SECRET_ACCESS_KEY"),
    ):
        env.append({"name": key, "valueFrom": {"secretKeyRef": {**secret, "key": value_key}}})
    locked = {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}}
    small = {"cpu": "100m", "memory": "128Mi"}
    labels = {
        "app.kubernetes.io/name": "runtime-probe",
        "app.kubernetes.io/component": f"probe-{sender_name}",
        MANAGER_LABEL: MANAGER,
    }
    pod: dict[str, Any] = {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": name, "namespace": namespace, "labels": labels},
        "spec": {
            "restartPolicy": "Never",
            "automountServiceAccountToken": False,
            "activeDeadlineSeconds": POD_DEADLINE_SECONDS,
            "terminationGracePeriodSeconds": GRACE_SECONDS,
            "securityContext": {
                "runAsUser": 0,
                "runAsGroup": 0,
                "seccompProfile": {"type": "RuntimeDefault"},
            },
            "initContainers": [
                {
                    "name": "install-runtime-scripts",
                    "image": runtime,
                    "imagePullPolicy": "IfNotPresent",
                    "command": ["/bin/sh", "-ec"],
                    "args": [f"cp -R /opt/ihv-runtime/. {SCRIPTS}/"],
                    "securityContext": locked,
                    "resources": {"requests": dict(small), "limits": dict(small)},
                    "volumeMounts": [{"name": "scripts", "mountPath": SCRIPTS}],
                }
            ],
            "containers": [
                {
                    "name": sender.container,
                    "image": image,
                    "imagePullPolicy": "IfNotPresent",
                    "command": list(sender.command),
                    "env": env,
                    "securityContext": {**locked, "readOnlyRootFilesystem": True},
                    "resources": {
                        "requests": {"cpu": "200m", "memory": "256Mi"},
                        "limits": {"cpu": "200m", "memory": "256Mi"},
                    },
                    "volumeMounts": [
                        {"name": "scripts", "mountPath": SCRIPTS, "readOnly": True},
                        {"name": "temporary", "mountPath": "/tmp"},
                    ],
                }
            ],
            "volumes": [
                {"name": "scripts", "emptyDir": {}},
                {"name": "temporary", "emptyDir": {}},
            ],
        },
    }
    pod = constrain_job_nodes(pod, profiles=[reader_pod.EXCLUSION_PROFILE])
    set_region(pod["spec"]["affinity"]["nodeAffinity"], require_west=False)
    return pod


@dataclass(frozen=True)
class Bundle:
    """The newest failure bundle of a probe: its folder, the UTC time, and its files."""

    folder: str
    files: dict[str, str]


def bundle_files(text: str) -> dict[str, Bundle | None]:
    """Return the newest bundle of each probe that the readback printed, by probe name.

    Args:
        text: Output of ``READBACK_SCRIPT``.

    Returns:
        The bundle of each probe, or ``None`` for a probe without one.
    """

    found: dict[str, tuple[str, dict[str, list[str]]] | None] = {}
    lines: list[str] | None = None
    for line in text.splitlines():
        if line.startswith(FILE_MARK):
            name, _, rest = line.removeprefix(FILE_MARK).partition("/")
            folder, _, file = rest.partition("/")
            lines = None
            if not folder:
                found.setdefault(name, None)
                continue
            entry = found.get(name) or (folder, {})
            found[name] = entry
            lines = entry[1].setdefault(file, [])
        elif lines is not None:
            lines.append(line)
    return {
        name: None
        if entry is None
        else Bundle(entry[0], {file: "\n".join(body) for file, body in entry[1].items()})
        for name, entry in found.items()
    }


@dataclass
class Result:
    """The outcome of one probe: what it showed, and which checks failed."""

    sender: str
    name: str
    namespace: str = "ihv-cenic"
    created: str = ""
    result: str = "Pass"
    failed: list[str] = field(default_factory=list)
    node: str = ""
    delete_seconds: float | None = None
    uid: str = ""
    error: str = ""

    def fail(self, check: str) -> None:
        """Record a failed check."""

        self.failed.append(check)
        self.result = "Fail"


def check_probe(result: Result, log: str, bundle: Bundle | None) -> None:
    """Record each probe line, alert line, and bundle line that is missing.

    A bundle from before the create of the probe, less ``CLOCK_MARGIN``, belongs to an older
    probe of the same name, so it fails.

    Args:
        result: Result to update. Its ``created`` is the UTC time of the create.
        log: Probe log.
        bundle: Newest bundle of the probe, or ``None`` when it has none.
    """

    alert_line = SENDERS[result.sender].alert_line
    for line in (*PROBE_LINES, *([alert_line] if alert_line else [])):
        if line not in log:
            result.fail(f"log: {line}")
    if bundle is None:
        result.fail("bundle: none")
        return
    created = datetime.strptime(result.created, BUNDLE_STAMP).replace(tzinfo=UTC)
    if bundle.folder < (created - CLOCK_MARGIN).strftime(BUNDLE_STAMP):
        result.fail(f"bundle: {bundle.folder} is older than the probe")
        return
    for file, line in SENDERS[result.sender].bundle_lines:
        if line not in bundle.files.get(file, ""):
            result.fail(f"bundle {file}: {line}")


class Cluster(Protocol):
    """The cluster calls of a run, which a test replaces."""

    def create(self, pod: dict[str, Any], *, dry_run: bool) -> dict[str, Any]:
        """Create the Pod and return the reply of the server."""

    def wait_running(self, namespace: str, name: str) -> dict[str, Any] | None:
        """Return the Pod when it runs, else ``None``."""

    def follow(
        self, namespace: str, name: str, container: str, path: Path
    ) -> Callable[[], str]:
        """Start to save the log of a container, and return a call that ends it."""

    def delete(self, namespace: str, name: str, uid: str) -> float:
        """Delete the Pod with its grace period, and return the seconds that it took."""

    def save(self, namespace: str, name: str, uid: str, folder: Path) -> None:
        """Save the state of the Pod and the log of each container in the folder."""

    def readback(self, namespace: str, names: Sequence[str], out: Path) -> str:
        """Return the files of the newest bundle of each probe, as one text."""

    def run_job(self, text: str, folder: Path, *, dry_run: bool) -> int:
        """Create the rendered Job, follow it to its end, and return the follow status."""

    def bundle_listing(self, namespace: str, job: str, folder: Path) -> str:
        """Return the ``listing.tsv`` text of the bundles of a Job."""

    def delete_job(self, namespace: str, name: str, uid: str) -> None:
        """Delete the Job and its Pods, and wait until they are gone."""


class ReaderRefused(RuntimeError):
    """The server or an admission webhook refused the reader Pod."""


class Kubectl:
    """The real cluster calls, through kubectl and a reader Pod."""

    def __init__(self, sleep: Callable[[float], None] = time.sleep) -> None:
        """Keep the sleep call."""

        self.sleep = sleep

    def create(self, pod: dict[str, Any], *, dry_run: bool) -> dict[str, Any]:
        """Create the Pod and return the reply of the server."""

        reply = kubectl.run(
            "create",
            *(["--dry-run=server"] if dry_run else []),
            "-f",
            "-",
            "-o",
            "json",
            namespace=pod["metadata"]["namespace"],
            input_text=json.dumps(pod),
            request_timeout=REQUEST_SECONDS,
            timeout=PROCESS_SECONDS,
        )
        created = json.loads(reply)
        if not isinstance(created, dict):
            raise ValueError("Invalid create response for the probe Pod.")
        return created

    def wait_running(self, namespace: str, name: str) -> dict[str, Any] | None:
        """Return the Pod when it runs, else ``None`` after ``WAIT_SECONDS``."""

        deadline = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < deadline:
            pod = job_evidence.read_object(namespace, "pod", name)
            phase = ((pod or {}).get("status") or {}).get("phase")
            if pod is not None and phase == "Running":
                return pod
            if pod is None or phase in ("Succeeded", "Failed"):
                return None
            self.sleep(5)
        return None

    def follow(
        self, namespace: str, name: str, container: str, path: Path
    ) -> Callable[[], str]:
        """Start ``kubectl logs -f`` into the file, and return a call that ends it."""

        client = operator_access()
        request = AccessRequest("get", "pods", namespace, name=name, subresource="log")
        command = [
            "kubectl",
            *client.prefix,
            "-n",
            namespace,
            "logs",
            "-f",
            name,
            "-c",
            container,
        ]
        if client.check(request) == "denied":
            raise KubectlError(1, command, "", "(Forbidden) Self review denied get pods/log.")
        with path.open("w") as handle:
            process = subprocess.Popen(
                command, stdout=handle, stderr=subprocess.STDOUT, text=True
            )

        def end() -> str:
            """Wait for the end of the log, save it redacted, and return it."""

            try:
                process.wait(timeout=GRACE_SECONDS + 30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            text = redact(path.read_text())
            path.write_text(text)
            return text

        return end

    def delete(self, namespace: str, name: str, uid: str) -> float:
        """Delete the Pod with its grace period, and return the seconds that it took."""

        return self._delete(namespace, "pod", name, uid)

    def _delete(self, namespace: str, kind: str, name: str, uid: str) -> float:
        """Delete the accepted object and wait only for its UID to disappear."""

        if not uid.strip():
            raise ValueError("Cleanup needs the accepted UID.")
        base = "/api/v1" if kind == "pod" else "/apis/batch/v1"
        path = f"{base}/namespaces/{namespace}/{kind}s/{name}"
        options = {
            "apiVersion": "v1",
            "kind": "DeleteOptions",
            "preconditions": {"uid": uid},
            "propagationPolicy": "Foreground",
        }
        started = time.monotonic()
        try:
            kubectl.run(
                "delete",
                "--raw",
                path,
                "-f",
                "-",
                input_text=json.dumps(options),
                request_timeout=REQUEST_SECONDS,
                timeout=PROCESS_SECONDS,
            )
        except KubectlError as error:
            if "(NotFound)" not in str(error):
                raise
        else:
            while uid_of(read_object(namespace, kind, name)) == uid:
                if time.monotonic() - started >= DELETE_SECONDS:
                    raise subprocess.TimeoutExpired(
                        ["kubectl", "delete", kind, name], DELETE_SECONDS
                    )
                self.sleep(2)
        return round(time.monotonic() - started, 1)

    def save(self, namespace: str, name: str, uid: str, folder: Path) -> None:
        """Save the state of the Pod and the log of each container, without secrets."""

        pod = job_evidence.read_object(namespace, "pod", name)
        if uid_of(pod) != uid:
            return
        (folder / "state.json").write_text(json.dumps(scrub(pod), indent=1) + "\n")
        logs = kubectl.run(
            "logs",
            name,
            "--all-containers=true",
            "--prefix",
            "--ignore-errors",
            namespace=namespace,
            request_timeout=REQUEST_SECONDS,
            timeout=PROCESS_SECONDS,
        )
        (folder / "pod.log").write_text(redact(logs))

    def readback(self, namespace: str, names: Sequence[str], out: Path) -> str:
        """Start a reader with the read-only S3 keys, print each bundle, and stop it.

        Raises:
            ReaderRefused: If the server or a webhook refuses the reader.
            RuntimeError: If the reader does not run, or the script fails.
        """

        profile = reader_pod.PROFILES["rclone"]
        image = reader_pod.pinned_image(profile, reader_pod.head_text(profile.source))
        reader = f"{names[0]}-read"[:63].rstrip("-")
        request = reader_pod.Request(
            reader, namespace, "rclone", image, READER_SECONDS, s3="read"
        )
        folder = out / "reader"
        base = f"s3:{LOG_BUCKET}/{LOG_PREFIX}/job/{namespace}"
        printed = io.StringIO()
        cleanup = 0
        try:
            started = reader_pod.start(request, folder)
            if started == 2:
                raise ReaderRefused(f"The server refused the reader {reader}. See {folder}.")
            if started != 0:
                raise RuntimeError(f"The reader {reader} did not start. See {folder}.")
            with contextlib.redirect_stdout(printed):
                status = reader_pod.run_script(
                    namespace, reader, READBACK_SCRIPT, [base, *names], out=folder
                )
        except LookupError as error:
            raise RuntimeError(f"Could not verify reader {reader}: {error}") from error
        finally:
            if (folder / "created.json").is_file():
                cleanup = reader_pod.stop(namespace, reader, folder)
        (out / "readback.txt").write_text(printed.getvalue())
        if status != 0:
            raise RuntimeError(f"The readback script exited with {status}.")
        if cleanup:
            raise RuntimeError(f"Could not stop the original reader {reader}. See {folder}.")
        return printed.getvalue()

    def run_job(self, text: str, folder: Path, *, dry_run: bool) -> int:
        """Create the rendered Job with ``derived_job``, follow it, and return the status."""

        return derived_job.run(text, folder, dry_run=dry_run, timeout=CONSUMER_FOLLOW_SECONDS)

    def bundle_listing(self, namespace: str, job: str, folder: Path) -> str:
        """List the bundles of a Job with ``read_bundles``, and return ``listing.tsv``.

        Raises:
            ReaderRefused: If the server or a webhook refuses the reader.
            RuntimeError: If the reader or its script fails.
        """

        argv = ["--namespace", namespace, "--job", job, "--out", str(folder), "--list-only"]
        status = read_bundles.main(argv)
        if status == 2:
            raise ReaderRefused(f"The server refused the bundle reader. See {folder}.")
        if status != 0:
            raise RuntimeError(f"read_bundles exited with {status}. See {folder}.")
        return (folder / "listing.tsv").read_text()

    def delete_job(self, namespace: str, name: str, uid: str) -> None:
        """Delete the Job and its Pods, and wait until they are gone."""

        self._delete(namespace, "job", name, uid)


def runtime_reference(text: str) -> str:
    """Return the failure runtime image with its digest.

    Raises:
        argparse.ArgumentTypeError: If the text names another image or has no full digest.
    """

    if RUNTIME.fullmatch(text) is None:
        raise argparse.ArgumentTypeError(
            f"{text} must be NAME/ihv-failure-runtime@sha256:<64 hex>."
        )
    return text


def hold_seconds(text: str) -> float:
    """Return a hold time of more than 0 and at most ``MAX_HOLD_SECONDS`` seconds.

    Raises:
        argparse.ArgumentTypeError: If the text is no number in that range.
    """

    try:
        seconds = float(text)
    except ValueError:
        seconds = -1.0
    if not 0 < seconds <= MAX_HOLD_SECONDS:
        raise argparse.ArgumentTypeError(
            f"The hold is more than 0 and at most {MAX_HOLD_SECONDS} seconds."
        )
    return seconds


def _name_list(text: str, known: Collection[str], error: str) -> list[str]:
    """Return the names of a comma list, each a known name and each once.

    Raises:
        argparse.ArgumentTypeError: With ``error``, if a name is unknown or appears twice.
    """

    names = text.split(",")
    if any(name not in known for name in names) or len(set(names)) != len(names):
        raise argparse.ArgumentTypeError(error)
    return names


def sender_list(text: str) -> list[str]:
    """Return the senders of a comma list, such as ``python,rclone``.

    Raises:
        argparse.ArgumentTypeError: If a sender is unknown or appears twice.
    """

    return _name_list(text, SENDERS, f"Senders are a list of {', '.join(SENDERS)}, once each.")


def consumer_list(text: str) -> list[str]:
    """Return the consumers of a comma list, such as ``bash,archive``, or none for ``none``.

    Raises:
        argparse.ArgumentTypeError: If a consumer is unknown or appears twice.
    """

    if text == "none":
        return []
    return _name_list(
        text, CONSUMERS, f"Consumers are none, or a list of {', '.join(CONSUMERS)}, once each."
    )


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Return the options of the command line.

    Raises:
        SystemExit: With status 2 on a usage error.
    """

    parser = argparse.ArgumentParser(
        prog="python3 -m k8s.failure_logging.qualify_runtime",
        description=__doc__.split("\n", 1)[0],
    )
    parser.add_argument("action", choices=("render", "run"))
    parser.add_argument("--image", type=runtime_reference, required=True, help="new runtime")
    parser.add_argument("--out", type=new_folder, required=True, help="new evidence folder")
    parser.add_argument("-n", "--namespace", default="ihv-cenic")
    parser.add_argument("--senders", type=sender_list, default=list(SENDERS))
    parser.add_argument("--consumers", type=consumer_list, default=list(CONSUMERS))
    parser.add_argument(
        "--hold", type=hold_seconds, default=HOLD_SECONDS, help="seconds before the delete"
    )
    parser.add_argument(
        "--validate-delivery",
        action="store_true",
        help="the bash consumer sends a real failure alert",
    )
    parser.add_argument("--dry-run", action="store_true", help="with run: server dry run only")
    args = parser.parse_args(list(argv))
    if args.dry_run and args.action != "run":
        parser.error("--dry-run needs run.")
    if args.validate_delivery and "bash" not in args.consumers:
        parser.error("--validate-delivery needs the bash consumer.")
    return args


def render(
    args: argparse.Namespace, now: datetime, text_of: Callable[[str], str]
) -> dict[str, dict[str, Any]]:
    """Write the probe Pod of each sender, and return them by sender.

    Args:
        args: Options of the command line.
        now: Time of the run, which names each probe.
        text_of: Call that returns the committed text of a file.

    Raises:
        ValueError: If a committed file does not pin the main image of a sender once.
        subprocess.CalledProcessError: If Git cannot read a committed file.
    """

    stamp = now.strftime(STAMP)
    pods = {}
    for name in args.senders:
        source = SENDERS[name].source
        image = reader_pod.pinned_image(source, text_of(source.source))
        pod = probe_pod(
            name, f"runtime-probe-{name}-{stamp}", args.namespace, args.image, image
        )
        folder = args.out / name
        folder.mkdir(parents=True)
        (folder / "pod.json").write_text(json.dumps(pod, indent=1, sort_keys=True) + "\n")
        pods[name] = pod
    return pods


def consumer_changes(
    name: str, image: str, job_name: str, *, deliver: bool
) -> derived_job.Changes:
    """Return the changes of the copy of a consumer: the new runtime and the alert values.

    A copy without the sender gets ``QUIET_ENV``. The copy with the sender keeps it on. Without
    ``deliver`` each channel is off, as in the probe Pods. With ``deliver`` the copy keeps the
    channels of its manifest, so its failure sends a real alert.

    Args:
        name: Key of ``CONSUMERS``.
        image: New failure runtime image.
        job_name: Name of the copy, which also names its alert and its bundle.
        deliver: Whether the sender sends a real alert.
    """

    consumer = CONSUMERS[name]
    if not consumer.alerts:
        return derived_job.Changes(
            repo_image=image, quiet=True, deadline=CONSUMER_DEADLINE_SECONDS
        )
    env = {"SEND_FAILURE_ALERTS": "1", "FAILURE_ALERT_STATE_BACKEND": "file"}
    if not deliver:
        env = dict(SENDER_PROBE_ENV)
    env["RESOURCE_NAME"] = job_name
    return derived_job.Changes(
        env={consumer.container: env}, repo_image=image, deadline=CONSUMER_DEADLINE_SECONDS
    )


def read_consumer(consumer: Consumer) -> derived_job.Source:
    """Return the workload of a consumer in its manifest at ``HEAD``."""

    return derived_job.read_source(consumer.manifest, "HEAD", consumer.kind, consumer.workload)


def render_consumers(
    args: argparse.Namespace,
    now: datetime,
    source_of: Callable[[Consumer], derived_job.Source],
) -> dict[str, str]:
    """Write the Job of each consumer, and return the text of each Job by consumer.

    Args:
        args: Options of the command line.
        now: Time of the run, which names each copy.
        source_of: Call that returns the committed workload of a consumer.

    Raises:
        LookupError: If Git cannot read a manifest, or it does not hold its workload once.
    """

    stamp = now.strftime(STAMP)
    texts = {}
    for name in args.consumers:
        job_name = f"runtime-{name}-{stamp}"
        folder = args.out / name
        folder.mkdir(parents=True)
        changes = consumer_changes(name, args.image, job_name, deliver=args.validate_delivery)
        texts[name] = derived_job.render(source_of(CONSUMERS[name]), job_name, changes, folder)
    return texts


def consumer_log(folder: Path, container: str) -> str:
    """Return the saved log of the container of each Pod of a followed copy."""

    paths = sorted((folder / "follow" / "logs").glob(f"*/{container}.log"))
    return "".join(redact(path.read_text()) for path in paths)


def check_consumer(
    cluster: Cluster, result: Result, log: str, folder: Path, *, deliver: bool
) -> None:
    """Record each log line and bundle file of a consumer that is missing.

    Args:
        cluster: Cluster calls.
        result: Result to update.
        log: Log of the checked container.
        folder: Evidence folder of the copy.
        deliver: Whether the sender sent a real alert.
    """

    consumer = CONSUMERS[result.sender]
    for line in consumer.log_lines:
        if line not in log:
            result.fail(f"log: {line}")
    if consumer.alerts:
        alert_line = SENDERS["python"].alert_line
        if deliver:
            for line in NO_DELIVERY_LINES:
                if line in log:
                    result.fail(f"log has: {line}")
        elif alert_line and alert_line not in log:
            result.fail(f"log: {alert_line}")
    if not consumer.bundle_files:
        return
    persisted = re.search(
        rf"Persisted failure logs to s3://{LOG_BUCKET}/{LOG_PREFIX}/job/"
        rf"{re.escape(result.namespace)}/{re.escape(result.name)}/([0-9]{{8}}T[0-9]{{6}}Z)/",
        log,
    )
    if persisted is None:
        result.fail("bundle: the log names none")
        return
    try:
        listing = cluster.bundle_listing(result.namespace, result.name, folder / "bundles")
    except (ReaderRefused, RuntimeError, KubectlError, OSError) as error:
        result.fail("bundle: listing")
        result.error = error_text(error)
        return
    files = {
        fields[2]
        for fields in (line.split("\t") for line in listing.splitlines())
        if len(fields) > 2 and fields[0] == result.name and fields[1] == persisted[1]
    }
    for file in consumer.bundle_files:
        if file not in files:
            result.fail(f"bundle {persisted[1]}: {file}")


def accepted_uid(reply: object, namespace: str, name: str) -> str:
    """Return the UID only when the create response identifies this exact object."""

    meta = reply.get("metadata") if isinstance(reply, dict) else None
    if isinstance(meta, dict) and (meta.get("namespace"), meta.get("name")) == (
        namespace,
        name,
    ):
        uid = meta.get("uid")
        if isinstance(uid, str) and uid.strip():
            return uid
    raise ValueError(f"Cannot confirm the accepted UID for {namespace}/{name}.")


def run_consumer(
    cluster: Cluster,
    name: str,
    text: str,
    folder: Path,
    now: Callable[[], datetime],
    *,
    deliver: bool,
) -> Result:
    """Create and follow the copy of a consumer, and return its checked result.

    Args:
        cluster: Cluster calls.
        name: Key of ``CONSUMERS``.
        text: Rendered Job.
        folder: Evidence folder of the copy.
        now: Call that returns the time.
        deliver: Whether the sender sends a real alert.
    """

    job = json.loads(text)
    namespace, job_name = job["metadata"]["namespace"], job["metadata"]["name"]
    result = Result(name, job_name, namespace, now().strftime(BUNDLE_STAMP))
    status = cluster.run_job(text, folder, dry_run=False)
    outcome = OUTCOMES.get(status, "unread")
    if not (folder / "created.json").exists():
        # derived_job gives the status of a failed Job to a create that the server refused.
        if outcome == "failed":
            result.result = "Refused"
        else:
            result.fail("create")
        return result
    try:
        result.uid = accepted_uid(
            json.loads((folder / "created.json").read_text()), namespace, job_name
        )
    except (OSError, ValueError) as error:
        result.fail("create")
        result.error = error_text(error)
        return result
    if outcome != CONSUMERS[name].outcome:
        result.fail(f"outcome: {outcome}")
    check_consumer(
        cluster,
        result,
        consumer_log(folder, CONSUMERS[name].container),
        folder,
        deliver=deliver,
    )
    if CONSUMERS[name].delete:
        try:
            cluster.delete_job(namespace, job_name, result.uid)
        except (KubectlError, subprocess.TimeoutExpired) as error:
            result.fail("delete")
            result.error = error_text(error)
    return result


def run_probe(
    cluster: Cluster,
    sender: str,
    pod: dict[str, Any],
    folder: Path,
    hold: float,
    sleep: Callable[[float], None],
    now: Callable[[], datetime],
) -> tuple[Result, str]:
    """Create, follow, and delete one probe Pod, and return its result and its log.

    After an error or interrupt, clean up only a confirmed Pod. A probe that
    never runs keeps its state and its container logs in the folder.

    Args:
        cluster: Cluster calls.
        sender: Key of ``SENDERS``.
        pod: Probe Pod.
        folder: Evidence folder of the probe.
        hold: Seconds between the start of the log and the delete.
        sleep: Call that waits.
        now: Call that returns the time.
    """

    namespace, name = pod["metadata"]["namespace"], pod["metadata"]["name"]
    result = Result(sender, name, namespace, now().strftime(BUNDLE_STAMP))
    # The server can accept the Pod before an interruption hides its reply.
    receipt = {"namespace": namespace, "name": name}
    launch = folder / "launch.json"
    reader_pod.write_json(launch, {**receipt, "phase": "uncertain"})
    try:
        created = cluster.create(pod, dry_run=False)
        result.uid = accepted_uid(created, namespace, name)
    except (KubectlError, subprocess.TimeoutExpired, OSError, ValueError) as error:
        refused = isinstance(error, KubectlError) and REFUSED.search(str(error))
        if refused:
            result.result = "Refused"
        else:
            result.fail("create")
        result.error = error_text(error)
        reader_pod.write_json(
            launch,
            {
                **receipt,
                "phase": "refused" if refused else "uncertain",
                "error": result.error,
            },
        )
        return result, ""
    end: Callable[[], str] | None = None
    log = ""
    try:
        reader_pod.write_json(folder / "created.json", created)
        reader_pod.write_json(launch, {**receipt, "phase": "created", "uid": result.uid})
        running = cluster.wait_running(namespace, name)
        if running is None:
            result.fail("running")
            cluster.save(namespace, name, result.uid, folder)
        elif uid_of(running) != result.uid:
            result.fail("probe")
            result.error = "The running Pod has a different UID."
        else:
            result.node = running["spec"].get("nodeName", "")
            end = cluster.follow(
                namespace, name, SENDERS[sender].container, folder / "probe.log"
            )
            sleep(hold)
            delete_probe(cluster, result)
    except (KubectlError, subprocess.TimeoutExpired, OSError) as error:
        result.fail("probe")
        result.error = error_text(error)
    finally:
        if result.delete_seconds is None and "delete" not in result.failed:
            delete_probe(cluster, result)
        if end is not None:
            log = end()
    return result, log


def error_text(error: BaseException) -> str:
    """Return the redacted standard error of a failed call, else its message."""

    detail = getattr(error, "stderr", None)
    text = detail if isinstance(detail, str) and detail.strip() else str(error)
    return redact(text.strip())


def delete_probe(cluster: Cluster, result: Result) -> bool:
    """Delete the probe of a result, and record a failed delete as a failed check."""

    try:
        result.delete_seconds = cluster.delete(result.namespace, result.name, result.uid)
    except (KubectlError, subprocess.TimeoutExpired) as error:
        result.fail("delete")
        result.error = error_text(error)
        return False
    return True


def main(
    argv: Sequence[str] | None = None,
    *,
    cluster: Cluster | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    text_of: Callable[[str], str] = reader_pod.head_text,
    source_of: Callable[[Consumer], derived_job.Source] = read_consumer,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Run the command, and return its exit status.

    Args:
        argv: Arguments of the command line, else those of the process.
        cluster: Cluster calls, else the real ones.
        now: Call that returns the time.
        text_of: Call that returns the committed text of a file.
        source_of: Call that returns the committed workload of a consumer.
        sleep: Call that waits.
    """

    args = parse_args(sys.argv[1:] if argv is None else argv)
    started = now()
    try:
        pods = render(args, started, text_of)
        jobs = render_consumers(args, started, source_of)
    except (ValueError, LookupError, subprocess.CalledProcessError) as error:
        print(redact(str(error)), file=sys.stderr)
        return 2
    for name, pod in pods.items():
        print(f"{name}: {args.out / name / 'pod.json'}")
    for name in jobs:
        print(f"{name}: {args.out / name / 'job.json'}")
    if args.validate_delivery:
        print("bash: its failure sends a real email and Slack message.")
    if args.action == "render":
        return 0
    cluster = cluster or Kubectl(sleep)
    if args.dry_run:
        status = 0
        for name, pod in pods.items():
            try:
                cluster.create(pod, dry_run=True)
                print(f"{name}: the server accepts the probe. Nothing was made.")
            except (KubectlError, subprocess.TimeoutExpired, OSError, ValueError) as error:
                print(f"{name}: {redact(str(error))}", file=sys.stderr)
                status = 2
        for name, job_text in jobs.items():
            if cluster.run_job(job_text, args.out / name, dry_run=True) != 0:
                status = 2
        return status
    results, logs = [], {}
    for name, pod in pods.items():
        result, log = run_probe(cluster, name, pod, args.out / name, args.hold, sleep, now)
        results.append(result)
        logs[result.name] = log
    # A probe without a confirmed create and a log stream cannot verify a bundle.
    checked = [r for r in results if r.result != "Refused" and not NO_EVIDENCE & set(r.failed)]
    made = [result.name for result in checked]
    bundles: dict[str, Bundle | None] = {}
    readback = "Pass" if made else "None"
    if made:
        try:
            bundles = bundle_files(cluster.readback(args.namespace, made, args.out))
        except ReaderRefused as error:
            readback = "Refused"
            print(f"readback: {redact(str(error))}", file=sys.stderr)
        except (
            RuntimeError,
            KubectlError,
            subprocess.CalledProcessError,
            ValueError,
        ) as error:
            readback = "Fail"
            print(f"readback: {redact(str(error))}", file=sys.stderr)
    for result in checked:
        check_probe(result, logs[result.name], bundles.get(result.name))
    for name, job_text in jobs.items():
        results.append(
            run_consumer(
                cluster, name, job_text, args.out / name, now, deliver=args.validate_delivery
            )
        )
    summary = {
        "image": args.image,
        "readback": readback,
        "results": [vars(result) for result in results],
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    for result in results:
        failed = f": {'; '.join(result.failed)}" if result.failed else ""
        print(f"{result.sender} {result.name} {result.result}{failed} {result.error}".rstrip())
    if readback == "Refused" or any(result.result == "Refused" for result in results):
        return 2
    return 0 if all(result.result == "Pass" for result in results) else 1


if __name__ == "__main__":
    kubectl.enable_access()
    raise SystemExit(main())
