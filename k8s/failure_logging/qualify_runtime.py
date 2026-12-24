"""Qualify a new failure runtime image with probe Pods before its rollout.

Run it from the repository root, after CI publishes the image::

    python3 -m k8s.failure_logging.qualify_runtime render|run --image REF --out FOLDER
        [-n NAMESPACE] [--senders python,rclone] [--hold SECONDS] [--dry-run]

REF is the new image, ``NAME/ihv-failure-runtime@sha256:<64 hex>``. For each sender, the
command makes one probe Pod. Its init container copies the scripts of REF, as each CronJob of
ours does. Its main container runs the wrapper of the sender around
``k8s/failure_logging/probe_command.sh`` of REF. That script prints whether the command sees
the S3 keys, then waits for TERM. The main image of each probe is the pin of a committed file:
the base image of ``k8s/images/Dockerfile.failure-runtime`` for ``python``, and the rclone pin
of ``k8s.jobs.reader_pod`` for ``rclone``. The probe gets the node exclusions of the
``monitoring`` profile, and it prefers ``us-west``.

The sender path is on and each channel is off: ``SEND_FAILURE_ALERTS=1`` with the values of
``derived_job.QUIET_ENV`` for the rest. So the sender runs and sends no email or Slack message.
The probe writes its failure bundle to S3 with the keys of ``s3-credentials``.

``render`` writes each probe Pod to ``FOLDER/SENDER/pod.json``. ``run`` also does these steps
for each sender, one after the other:

1. Create the Pod and wait until it runs. A refused create gives the result ``Refused``. A
   Pod that does not run keeps its state and container logs in ``FOLDER/SENDER``.
2. Follow its log for ``--hold`` seconds, at most 300, then delete it with a grace period, as
   a Job deadline does. Each path that makes a Pod deletes it, also after an error.
3. Read its newest bundle back from S3 in one reader Pod of ``k8s.jobs.reader_pod``. A bundle
   from more than 5 minutes before the create belongs to an older probe of the same name.

The build of the runtime image copies only listed files, so
``k8s/images/failure-runtime-sources.list`` lists the probe command. Only an image built with
that list can pass. ``run`` writes ``FOLDER/summary.json`` with each failed check of each
sender, and deletes only its own Pods. ``--dry-run`` sends each probe with ``--dry-run=server``
only. Exit status: 0 when each sender passes, 1 when a check fails, and 2 for a usage error or
when the server refuses a probe or the reader.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import contextlib
from copy import deepcopy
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
from common.io.kubectl import KubectlError
from common.io.redaction import redact
from k8s.jobs import reader_pod
from k8s.jobs.derived_job import QUIET_ENV
from k8s.jobs.job_evidence import PROCESS_SECONDS, REFUSED, REQUEST_SECONDS, new_folder, scrub
from k8s.nodes.cluster_node_exclusions import constrain_job_nodes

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


def probe_pod(
    sender_name: str, name: str, namespace: str, runtime: str, image: str
) -> dict[str, Any]:
    """Return the probe Pod of a sender, with the node exclusions and the region preference.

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
    pod["spec"]["affinity"]["nodeAffinity"][
        "preferredDuringSchedulingIgnoredDuringExecution"
    ] = [{"weight": 100, "preference": {"matchExpressions": [deepcopy(reader_pod.US_WEST)]}}]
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

    def delete(self, namespace: str, name: str) -> float:
        """Delete the Pod with its grace period, and return the seconds that it took."""

    def save(self, namespace: str, name: str, folder: Path) -> None:
        """Save the state of the Pod and the log of each container in the folder."""

    def readback(self, namespace: str, names: Sequence[str], out: Path) -> str:
        """Return the files of the newest bundle of each probe, as one text."""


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
        return dict(json.loads(reply))

    def wait_running(self, namespace: str, name: str) -> dict[str, Any] | None:
        """Return the Pod when it runs, else ``None`` after ``WAIT_SECONDS``."""

        deadline = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < deadline:
            pod = reader_pod.read_pod(namespace, name)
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

        handle = path.open("w")
        process = subprocess.Popen(
            ["kubectl", "-n", namespace, "logs", "-f", name, "-c", container],
            stdout=handle,
            stderr=subprocess.STDOUT,
            text=True,
        )

        def end() -> str:
            """Wait for the end of the log, save it redacted, and return it."""

            try:
                process.wait(timeout=GRACE_SECONDS + 30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            handle.close()
            text = redact(path.read_text())
            path.write_text(text)
            return text

        return end

    def delete(self, namespace: str, name: str) -> float:
        """Delete the Pod with its grace period, and return the seconds that it took."""

        started = time.monotonic()
        kubectl.run(
            "delete",
            "pod",
            name,
            "--ignore-not-found",
            "--wait=true",
            f"--timeout={DELETE_SECONDS}s",
            namespace=namespace,
            timeout=DELETE_SECONDS + PROCESS_SECONDS,
        )
        return round(time.monotonic() - started, 1)

    def save(self, namespace: str, name: str, folder: Path) -> None:
        """Save the state of the Pod and the log of each container, without secrets."""

        pod = kubectl.run_json(
            "get",
            "pod",
            name,
            "-o",
            "json",
            "--ignore-not-found",
            namespace=namespace,
            request_timeout=REQUEST_SECONDS,
            timeout=PROCESS_SECONDS,
        )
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
        started = reader_pod.start(request, folder)
        if started == 2:
            raise ReaderRefused(f"The server refused the reader {reader}. See {folder}.")
        if started != 0:
            # A reader that does not run stays until something deletes it.
            reader_pod.stop(namespace, reader, folder)
            raise RuntimeError(f"The reader {reader} did not start. See {folder}.")
        base = f"s3:{LOG_BUCKET}/{LOG_PREFIX}/job/{namespace}"
        printed = io.StringIO()
        try:
            with contextlib.redirect_stdout(printed):
                status = reader_pod.run_script(
                    namespace, reader, READBACK_SCRIPT, [base, *names]
                )
        finally:
            reader_pod.stop(namespace, reader, folder)
        (out / "readback.txt").write_text(printed.getvalue())
        if status != 0:
            raise RuntimeError(f"The readback script exited with {status}.")
        return printed.getvalue()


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


def sender_list(text: str) -> list[str]:
    """Return the senders of a comma list, such as ``python,rclone``.

    Raises:
        argparse.ArgumentTypeError: If a sender is unknown or appears twice.
    """

    names = text.split(",")
    unknown = [name for name in names if name not in SENDERS]
    if unknown or len(set(names)) != len(names):
        raise argparse.ArgumentTypeError(
            f"Senders are a list of {', '.join(SENDERS)}, once each."
        )
    return names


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
    parser.add_argument(
        "--hold", type=hold_seconds, default=HOLD_SECONDS, help="seconds before the delete"
    )
    parser.add_argument("--dry-run", action="store_true", help="with run: server dry run only")
    args = parser.parse_args(list(argv))
    if args.dry_run and args.action != "run":
        parser.error("--dry-run needs run.")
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

    Each path that makes the Pod deletes it, also after an error or an interrupt. A probe that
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
    try:
        cluster.create(pod, dry_run=False)
    except KubectlError as error:
        result.result = "Refused" if REFUSED.search(str(error)) else "Fail"
        result.error = error_text(error)
        return result, ""
    except subprocess.TimeoutExpired as error:
        # The server can make the Pod after the time of kubectl ran out.
        result.fail("create")
        result.error = error_text(error)
        delete_probe(cluster, result)
        return result, ""
    end: Callable[[], str] | None = None
    log = ""
    try:
        running = cluster.wait_running(namespace, name)
        if running is None:
            result.fail("running")
            cluster.save(namespace, name, folder)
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
        result.delete_seconds = cluster.delete(result.namespace, result.name)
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
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Run the command, and return its exit status.

    Args:
        argv: Arguments of the command line, else those of the process.
        cluster: Cluster calls, else the real ones.
        now: Call that returns the time.
        text_of: Call that returns the committed text of a file.
        sleep: Call that waits.
    """

    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        pods = render(args, now(), text_of)
    except (ValueError, subprocess.CalledProcessError) as error:
        print(redact(str(error)), file=sys.stderr)
        return 2
    for name, pod in pods.items():
        print(f"{name}: {args.out / name / 'pod.json'}")
    if args.action == "render":
        return 0
    cluster = cluster or Kubectl(sleep)
    if args.dry_run:
        status = 0
        for name, pod in pods.items():
            try:
                cluster.create(pod, dry_run=True)
                print(f"{name}: the server accepts the probe. Nothing was made.")
            except (KubectlError, subprocess.TimeoutExpired) as error:
                print(f"{name}: {redact(str(error))}", file=sys.stderr)
                status = 2
        return status
    results, logs = [], {}
    for name, pod in pods.items():
        result, log = run_probe(cluster, name, pod, args.out / name, args.hold, sleep, now)
        results.append(result)
        logs[result.name] = log
    # Only a probe that ran and got deleted has a bundle to check.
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
    raise SystemExit(main())
