"""Start a reader Pod with a claim or the S3 keys, run scripts in it, fetch files, and stop it.

Run it from the repository root::

    python -m k8s.jobs.reader_pod start NAME --profile PROFILE --out FOLDER [-n NAMESPACE]
        [--claim CLAIM] [--mount PATH] [--writable] [--s3 [write]] [--ttl 2h] [--require-west]
        [--cpu 500m] [--memory 1Gi] [--dry-run]
    python -m k8s.jobs.reader_pod exec NAME --out FOLDER --script FILE
        [--interpreter sh] [-- ARG ...]
    python -m k8s.jobs.reader_pod fetch NAME --out FOLDER REMOTE_PATH LOCAL_PATH
    python -m k8s.jobs.reader_pod stop NAME --out FOLDER

``start`` makes one Pod whose container sleeps for ``--ttl``. Its image is the pin that a
committed file holds, as ``PROFILES`` lists, so nobody copies a digest by hand. The command
reads that file from ``HEAD`` with ``git show``. The Pod gets the node exclusions of the
``monitoring`` profile from ``k8s/config/cluster-node-exclusions.json``. It requires a North
America region and prefers ``us-west``, as ``k8s.nodes.region_rules`` sets. Give
``--require-west`` for bulk reads or writes of a West CephFS claim. A claim mounts read-only
unless ``--writable`` is given. ``--s3`` adds the read-only keys of the
Secret ``s3-readonly-credentials`` and the S3 settings of the profile. ``--s3 write`` adds the
keys of ``s3-credentials``, which can write. The command saves the rendered Pod in
``FOLDER/pod.json`` before it sends those bytes, and the reply of the server in
``created.json``. Then it waits until the Pod runs. A Pod that does not run stays, so stop
it with ``stop``: an unscheduled Pod has no start time, and its deadline never comes.
``--dry-run`` sends the Pod with ``--dry-run=server``: the admission webhooks check it, and
nothing is made.

Requests and limits are equal. NRP does not check the use of a Pod that requests at most 1 CPU
and 2 GiB. A larger reader that sleeps counts toward the NRP limit of 4 under-used Pods, and
more than 4 such Pods stop each new Pod of ours.

``exec`` sends the script on standard input. In the Pod, a fixed ``sh`` command writes the
script to a temporary file, the interpreter runs that file with the arguments, and the command
deletes the file. So a script that reads standard input gets the end of the file, not its own
text. The script never goes into a ConfigMap or onto the command line. The command prints the
output of the script through ``common.io.redaction.redact``, and exits with the status of the
script.

``fetch`` reads the size and the SHA-256 of the remote file, then reads the file in 8 MiB
pieces as base64. It makes ``LOCAL_PATH.part`` and links it to ``LOCAL_PATH`` only when the
size and the SHA-256 agree. Neither file may exist before, and a failed fetch deletes only the
part file that it made. This replaces ``kubectl cp``, which cut files short on December 15,
2026.

Give ``exec``, ``fetch``, and ``stop`` the original start folder. Each command checks the
context in ``context.json`` and the namespace, name and UID in ``created.json``. The live
Pod must have the same UID and the label ``app.kubernetes.io/managed-by`` set to
``k8s.jobs.reader_pod``. Each remote command checks the UID inside the reader again before
it runs. A rendered Pod alone cannot prove that the server accepted it.

``stop`` saves the last state of the Pod in ``FOLDER/final.json`` and its log in
``FOLDER/reader.log``. Then it deletes the Pod with its UID as a precondition, and writes a
``ReaderStopped`` event on the Pod, so that the admin change watch knows the cause of the kill.
The command never deletes a claim, an S3 object, or a file in the Pod.

Exit status: 0 for success. 1 when the Pod does not run, a file does not match, or a call
fails. 2 for a usage error or a refused create. ``exec`` exits with the status of the script.
"""

from __future__ import annotations

import argparse
import base64
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any

from common.io import kubectl
from common.io.kubectl import KubectlError
from common.io.redaction import redact
from k8s.jobs.job_evidence import (
    PROCESS_SECONDS,
    REFUSED,
    REQUEST_SECONDS,
    dns_label,
    new_folder,
    scrub,
)
from k8s.nodes.cluster_node_exclusions import constrain_job_nodes
from k8s.nodes.region_rules import set_region

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
MANAGER_LABEL = "app.kubernetes.io/managed-by"
MANAGER = "k8s.jobs.reader_pod"
# The value is reader-<profile>, so exec can find the shell of the profile.
PROFILE_LABEL = "app.kubernetes.io/name"
EXCLUSION_PROFILE = "monitoring"
CONTAINER = "reader"
# Most readers only read S3, so --s3 gives the read-only keys, and --s3 write the others.
S3_SECRETS = {"read": "s3-readonly-credentials", "write": "s3-credentials"}
DEFAULT_MOUNT = "/workspace"
DEFAULT_CPU = "500m"
DEFAULT_MEMORY = "1Gi"
WAIT_SECONDS = 600
EXEC_SECONDS = 3600
# The deadline stops a Pod whose sleep did not end, such as after a stuck exec.
DEADLINE_MARGIN_SECONDS = 600
MAX_TTL_SECONDS = 172800
CHUNK_MIB = 8
MIB = 1048576
TTL = re.compile(r"(\d+)([smhd]?)")
# An optional image tag, as the Docker reference grammar writes it.
TAG_PART = r"(?::[A-Za-z0-9_][A-Za-z0-9_.-]{0,127})?"
# The SHA-256 of a large file on CephFS takes minutes, longer than one API read.
HASH_SECONDS = 3600
TTL_UNITS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}
# A name can change hands between checking the Pod and executing in it.
CHECK_UID = (
    '[ -n "$1" ] && [ "$IHV_READER_UID" = "$1" ] || '
    '{ echo "Reader UID mismatch" >&2; exit 125; }; shift; '
)
# The script goes to a file first, so a script that reads standard input cannot read itself.
EXEC_WRAPPER = (
    'interpreter=$1; shift; script=$(mktemp) || exit 125; cat >"$script" || exit 125; '
    '"$interpreter" "$script" "$@"; status=$?; rm -f "$script"; exit "$status"'
)
STAT_SCRIPT = 'wc -c <"$1" && sha256sum <"$1"'
CHUNK_SCRIPT = f'dd if="$1" bs={MIB} skip="$2" count="$3" 2>/dev/null | base64'


@dataclass(frozen=True)
class Profile:
    """One kind of reader: the committed pin of its image, its shell, and its S3 settings.

    Attributes:
        source: Tracked file that pins the image, relative to the repository root.
        image: Repository name of the image, such as ``rclone/rclone``. The reader takes
            the tag and the digest that the source file pins, so a new pin needs no edit here.
        shell: Default interpreter of ``exec``.
        s3_env: Environment of the container with ``--s3``. ``$(NAME)`` takes a key of the
            S3 Secret when the container starts.
    """

    source: str
    image: str
    shell: str
    s3_env: tuple[tuple[str, str], ...] = ()


PROFILES = {
    "aws": Profile(
        "splat/k8s/jobs/s3-sync.job.yaml",
        "amazon/aws-cli",
        "bash",
        (("AWS_EC2_METADATA_DISABLED", "true"), ("AWS_ENDPOINT_URL", "$(S3_ENDPOINT_URL)")),
    ),
    "rclone": Profile(
        "storage/k8s/west-shared-media-stage.job.yaml",
        "rclone/rclone",
        "sh",
        (
            ("RCLONE_CONFIG_S3_TYPE", "s3"),
            ("RCLONE_CONFIG_S3_PROVIDER", "Other"),
            ("RCLONE_CONFIG_S3_ENV_AUTH", "true"),
            ("RCLONE_CONFIG_S3_ENDPOINT", "$(S3_ENDPOINT_URL)"),
            ("RCLONE_CONFIG_S3_NO_CHECK_BUCKET", "true"),
        ),
    ),
    "python": Profile("ingestion/odm/direct/batch_transfer_jobs.py", "python", "bash"),
    "odm": Profile("ingestion/odm/direct/fullres_cog_jobs.py", "opendronemap/odm", "bash"),
    "dagster": Profile(
        "ingestion/deploy/dagster/k8s/dagster.yaml",
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster",
        "bash",
    ),
}


def head_text(path: str) -> str:
    """Return the text of a tracked file at ``HEAD``, so a working edit never runs."""

    return subprocess.run(
        ["git", "-C", str(REPOSITORY_ROOT), "show", f"HEAD:{path}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def pinned_image(profile: Profile, text: str) -> str:
    """Return the one digest reference of the profile image in the text of its source.

    The reference keeps the tag that the source writes, without a ``docker.io/`` prefix.

    Raises:
        ValueError: If the text holds no digest reference of the image, or more than one.
    """

    # A Docker Hub image can be written with its registry, such as docker.io/rclone/rclone.
    # As in Docker, a first part names a registry only before a slash, and only with a dot,
    # a colon, or the name localhost.
    first, slash, _ = profile.image.partition("/")
    hub = not slash or not ("." in first or ":" in first or first == "localhost")
    registry = r"(?:docker\.io/(?:library/)?)?" if hub else ""
    reference = rf"{re.escape(profile.image)}{TAG_PART}@sha256:[0-9a-f]{{64}}"
    pattern = re.compile(rf"(?<![\w./-]){registry}(?P<ref>{reference})(?![\w.-])")
    found = sorted({match["ref"] for match in pattern.finditer(text)})
    if len(found) != 1:
        raise ValueError(
            f"{profile.source} must pin {profile.image} with one digest. It has {len(found)}."
        )
    return found[0]


def ttl_seconds(text: str) -> int:
    """Return the seconds of a time such as ``90``, ``30m``, ``2h``, or ``1d``."""

    match = TTL.fullmatch(text)
    if match is None:
        raise argparse.ArgumentTypeError(f"{text} is not a time such as 30m, 2h, or 1d.")
    seconds = int(match[1]) * TTL_UNITS[match[2]]
    if not 0 < seconds <= MAX_TTL_SECONDS:
        raise argparse.ArgumentTypeError("The time must be more than 0 and at most 48 h.")
    return seconds


@dataclass(frozen=True)
class Request:
    """The settings of one reader Pod, from the command line.

    ``s3`` is ``None``, ``"read"``, or ``"write"``, a key of ``S3_SECRETS``.
    """

    name: str
    namespace: str
    profile: str
    image: str
    ttl: int
    claim: str | None = None
    mount: str = DEFAULT_MOUNT
    writable: bool = False
    s3: str | None = None
    require_west: bool = False
    cpu: str = DEFAULT_CPU
    memory: str = DEFAULT_MEMORY


def render_pod(request: Request) -> dict[str, Any]:
    """Return the Pod of a request, with the node exclusions and the region rule."""

    amounts = {"cpu": request.cpu, "memory": request.memory}
    container: dict[str, Any] = {
        "name": CONTAINER,
        "image": request.image,
        "imagePullPolicy": "IfNotPresent",
        "command": ["sleep", str(request.ttl)],
        "env": [
            {
                "name": "IHV_READER_UID",
                "valueFrom": {"fieldRef": {"fieldPath": "metadata.uid"}},
            }
        ],
        "resources": {"requests": dict(amounts), "limits": dict(amounts)},
        "securityContext": {"allowPrivilegeEscalation": False},
    }
    spec: dict[str, Any] = {
        "restartPolicy": "Never",
        "automountServiceAccountToken": False,
        "activeDeadlineSeconds": request.ttl + DEADLINE_MARGIN_SECONDS,
        "terminationGracePeriodSeconds": 5,
        "securityContext": {"seccompProfile": {"type": "RuntimeDefault"}},
        "containers": [container],
    }
    if request.s3:
        container["envFrom"] = [{"secretRef": {"name": S3_SECRETS[request.s3]}}]
        s3_env = PROFILES[request.profile].s3_env
        container["env"].extend({"name": key, "value": value} for key, value in s3_env)
    if request.claim:
        read_only = not request.writable
        spec["volumes"] = [
            {
                "name": "claim",
                "persistentVolumeClaim": {"claimName": request.claim, "readOnly": read_only},
            }
        ]
        container["volumeMounts"] = [
            {"name": "claim", "mountPath": request.mount, "readOnly": read_only}
        ]
    labels = {
        "app.kubernetes.io/component": "reader-pod",
        PROFILE_LABEL: f"reader-{request.profile}",
        MANAGER_LABEL: MANAGER,
    }
    pod: dict[str, Any] = {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": request.name, "namespace": request.namespace, "labels": labels},
        "spec": spec,
    }
    pod = constrain_job_nodes(pod, profiles=[EXCLUSION_PROFILE])
    set_region(pod["spec"]["affinity"]["nodeAffinity"], require_west=request.require_west)
    return pod


def read_pod(namespace: str, name: str) -> dict[str, Any] | None:
    """Return the Pod, or ``None`` when it does not exist."""

    found = kubectl.run_json(
        "get",
        "pod",
        name,
        "--ignore-not-found",
        "-o",
        "json",
        namespace=namespace,
        request_timeout=REQUEST_SECONDS,
        timeout=PROCESS_SECONDS,
    )
    return found if isinstance(found, dict) else None


class PodMissing(LookupError):
    """The reader Pod does not exist."""


def owned_pod(namespace: str, name: str, out: Path) -> dict[str, Any]:
    """Check the accepted reader against the context and live Pod.

    Raises:
        PodMissing: If the original reader no longer exists.
        LookupError: If the receipt is absent, invalid or for a different reader.
    """

    target = f"Pod {namespace}/{name}"
    try:
        context = json.loads((out / "context.json").read_text())["id"]
        metadata = json.loads((out / "created.json").read_text())["metadata"]
        uid = metadata["uid"]
        identity = metadata["namespace"], metadata["name"]
    except (OSError, ValueError, TypeError, KeyError):
        raise LookupError(f"{target}: cannot verify the start receipt in {out}.") from None
    if identity != (namespace, name) or not isinstance(uid, str) or not uid.strip():
        raise LookupError(f"{target}: invalid reader identity in {out}.")
    if not context or context != kubectl.context_id():
        raise LookupError(f"{target}: use the original context recorded in {out}.")

    pod = read_pod(namespace, name)
    if pod is None:
        raise PodMissing(f"{target} does not exist.")
    live = pod.get("metadata") or {}
    labels = live.get("labels") or {}
    if labels.get(MANAGER_LABEL) != MANAGER:
        raise LookupError(f"{target} is not a reader Pod of this command.")
    if live.get("uid") != uid:
        raise LookupError(f"{target}: the UID differs from the start receipt in {out}.")
    return pod


def write_json(path: Path, value: object) -> None:
    """Write a scrubbed object, so the evidence holds no secret value."""

    path.write_text(json.dumps(scrub(value), indent=1, sort_keys=True) + "\n")


def phase_text(pod: dict[str, Any]) -> str:
    """Return the phase of a Pod, and the reason why its container waits, if any."""

    status = pod.get("status") or {}
    reasons = [
        state["waiting"].get("reason", "")
        for state in (row.get("state") or {} for row in status.get("containerStatuses") or [])
        if "waiting" in state
    ]
    return " ".join([status.get("phase", "Unknown"), *filter(None, reasons)])


def start(
    request: Request,
    out: Path,
    *,
    dry_run: bool = False,
    wait_seconds: float = WAIT_SECONDS,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Make the reader Pod, wait until it runs, and return the exit status."""

    out.mkdir(parents=True, exist_ok=True)
    context = kubectl.context_id()
    write_json(out / "context.json", {"id": context})
    text = json.dumps(render_pod(request), indent=1, sort_keys=True) + "\n"
    (out / "pod.json").write_text(text)
    target = f"Pod {request.namespace}/{request.name}"
    try:
        reply = kubectl.run(
            "create",
            *(["--dry-run=server"] if dry_run else []),
            "-f",
            "-",
            "-o",
            "json",
            namespace=request.namespace,
            input_text=text,
            request_timeout=REQUEST_SECONDS,
            timeout=PROCESS_SECONDS,
        )
    except (KubectlError, subprocess.TimeoutExpired) as error:
        print(f"{target}: the create failed: {redact(str(error))}", file=sys.stderr)
        return 2 if REFUSED.search(str(error)) else 1
    created = json.loads(reply)
    write_json(out / ("dry-run.json" if dry_run else "created.json"), created)
    if dry_run:
        print(f"{target}: the server accepts the Pod. Nothing was made.")
        return 0
    uid = created["metadata"]["uid"]
    deadline = clock() + wait_seconds
    while True:
        pod = read_pod(request.namespace, request.name)
        if pod is None or pod["metadata"]["uid"] != uid:
            print(f"{target}: the Pod is gone, or it has a new UID.", file=sys.stderr)
            return 1
        write_json(out / "started.json", pod)
        phase = (pod.get("status") or {}).get("phase")
        if phase == "Running":
            node = pod["spec"].get("nodeName", "")
            print(f"{target}: runs on {node} for {request.ttl} s. Stop it with stop.")
            return 0
        if phase in ("Succeeded", "Failed") or clock() >= deadline:
            print(
                f"{target}: does not run: {phase_text(pod)}. Delete it with: python -m "
                f"k8s.jobs.reader_pod stop {request.name} -n {request.namespace} --out {out}",
                file=sys.stderr,
            )
            return 1
        sleep(5)


def run_script(
    namespace: str,
    name: str,
    script: str,
    args: Sequence[str],
    *,
    out: Path,
    interpreter: str | None = None,
    timeout: float = EXEC_SECONDS,
) -> int:
    """Run a script in the reader, print its redacted output, and return its exit status.

    Without ``interpreter``, the shell of the profile of the Pod runs the script.
    """

    metadata = owned_pod(namespace, name, out)["metadata"]
    labels = metadata["labels"]
    profile = PROFILES.get(labels.get(PROFILE_LABEL, "").removeprefix("reader-"))
    interpreter = interpreter or (profile.shell if profile else "sh")
    try:
        output = _remote(
            namespace,
            name,
            metadata["uid"],
            EXEC_WRAPPER,
            interpreter,
            *args,
            input_text=script,
            timeout=timeout,
        )
    except KubectlError as error:
        print(redact(error.stdout or ""), end="")
        print(redact(error.stderr or ""), end="", file=sys.stderr)
        return error.returncode
    print(redact(output), end="")
    return 0


def _remote(
    namespace: str,
    name: str,
    uid: str,
    script: str,
    *args: str,
    input_text: str | None = None,
    timeout: float = PROCESS_SECONDS,
) -> str:
    """Check the UID inside the Pod before each script, size check and chunk read."""

    return kubectl.run(
        "exec",
        *(["-i"] if input_text is not None else []),
        name,
        "-c",
        CONTAINER,
        "--",
        "sh",
        "-c",
        CHECK_UID + script,
        "reader",
        uid,
        *args,
        namespace=namespace,
        input_text=input_text,
        timeout=timeout,
    )


def fetch(
    namespace: str, name: str, source: str, target: Path, *, out: Path
) -> tuple[int, str]:
    """Copy a file of the reader to ``target``, and return its size and SHA-256.

    The part file is made with exclusive create, and a link names the copy, so the fetch never
    writes over a file or deletes a file that it did not make.

    Raises:
        FileExistsError: If ``target`` or its ``.part`` file exists.
        ValueError: If a piece or the whole file does not match the remote file. A failed
            fetch deletes its ``.part`` file.
    """

    part = target.with_name(target.name + ".part")
    if target.exists():
        raise FileExistsError(f"{target} exists. Give a new local path.")
    uid = owned_pod(namespace, name, out)["metadata"]["uid"]
    stat = _remote(namespace, name, uid, STAT_SCRIPT, source, timeout=HASH_SECONDS)
    size_line, hash_line = stat.split("\n")[:2]
    size, expected = int(size_line.strip()), hash_line.split()[0]
    digest = hashlib.sha256()
    handle = part.open("xb")
    try:
        with handle:
            for offset in range(0, size, CHUNK_MIB * MIB):
                skip, count = str(offset // MIB), str(CHUNK_MIB)
                piece = base64.b64decode(
                    _remote(namespace, name, uid, CHUNK_SCRIPT, source, skip, count)
                )
                if len(piece) != min(CHUNK_MIB * MIB, size - offset):
                    raise ValueError(f"The piece at byte {offset} has {len(piece)} bytes.")
                digest.update(piece)
                handle.write(piece)
        if digest.hexdigest() != expected:
            raise ValueError(f"{source} changed during the fetch: its SHA-256 does not match.")
        os.link(part, target)
    finally:
        part.unlink(missing_ok=True)
    return size, expected


# The reason of the event that marks a stop by this tool. The admin change watch takes it as
# the cause of the kill of the Pod.
STOP_REASON = "ReaderStopped"


def stop_event(pod: dict[str, Any]) -> dict[str, Any]:
    """Return the event that names this tool as the cause of the stop of a reader Pod."""

    meta = pod["metadata"]
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "apiVersion": "v1",
        "kind": "Event",
        "metadata": {"generateName": f"{meta['name']}.", "namespace": meta["namespace"]},
        "involvedObject": {
            "apiVersion": "v1",
            "kind": "Pod",
            "name": meta["name"],
            "namespace": meta["namespace"],
            "uid": meta["uid"],
        },
        "reason": STOP_REASON,
        "message": "Stopped by k8s.jobs.reader_pod",
        "type": "Normal",
        "source": {"component": "k8s.jobs.reader_pod"},
        "firstTimestamp": stamp,
        "lastTimestamp": stamp,
        "count": 1,
    }


def stop(namespace: str, name: str, out: Path) -> int:
    """Save the last state and log of the reader, delete it, and return the exit status."""

    target = f"Pod {namespace}/{name}"
    try:
        pod = owned_pod(namespace, name, out)
    except PodMissing as error:
        print(error, file=sys.stderr)
        return 0
    except LookupError as error:
        print(error, file=sys.stderr)
        return 1
    write_json(out / "final.json", pod)
    try:
        log = kubectl.run(
            "logs", name, "-c", CONTAINER, namespace=namespace, timeout=PROCESS_SECONDS
        )
    except (KubectlError, subprocess.TimeoutExpired) as error:
        # A container that never started has no log. Its Pod must still go, because an
        # unscheduled Pod has no start time, so its deadline never stops it.
        log = f"[reader_pod: no log: {error}]\n"
    (out / "reader.log").write_text(redact(log))
    options = {
        "kind": "DeleteOptions",
        "apiVersion": "v1",
        "preconditions": {"uid": pod["metadata"]["uid"]},
    }
    try:
        kubectl.run(
            "delete",
            "--raw",
            f"/api/v1/namespaces/{namespace}/pods/{name}",
            "-f",
            "-",
            input_text=json.dumps(options),
            request_timeout=REQUEST_SECONDS,
            timeout=PROCESS_SECONDS,
        )
    except KubectlError as error:
        if re.search(r"\((?:Conflict|NotFound)\)", str(error)):
            print(f"{target}: not deleted. It is gone, or it has a new UID.", file=sys.stderr)
            return 0
        raise
    # The event comes after the delete, so it expires after the Killing event of the kubelet.
    try:
        kubectl.run(
            "create",
            "-f",
            "-",
            "-o",
            "json",
            namespace=namespace,
            input_text=json.dumps(stop_event(pod)),
            request_timeout=REQUEST_SECONDS,
            timeout=PROCESS_SECONDS,
        )
    except (KubectlError, subprocess.TimeoutExpired) as error:
        print(f"{target}: no {STOP_REASON} event: {redact(str(error))}", file=sys.stderr)
    print(f"{target}: deleted. Its last state is in {out / 'final.json'}.")
    return 0


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Return the options of the command line."""

    parser = argparse.ArgumentParser(
        prog="python -m k8s.jobs.reader_pod",
        description="Start a reader Pod, run scripts in it, fetch files, and stop it.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("start", "exec", "fetch", "stop"):
        sub = commands.add_parser(command)
        sub.add_argument("name", type=dns_label, help="Pod name")
        sub.add_argument("-n", "--namespace", default="ihv-cenic")
        if command == "start":
            sub.add_argument("--profile", choices=sorted(PROFILES), required=True)
            sub.add_argument("--out", type=new_folder, required=True, help="evidence folder")
            sub.add_argument("--claim", help="PersistentVolumeClaim to mount")
            sub.add_argument("--mount", default=DEFAULT_MOUNT, help="mount path of the claim")
            sub.add_argument(
                "--writable", action="store_true", help="mount the claim to write"
            )
            sub.add_argument(
                "--s3",
                nargs="?",
                const="read",
                choices=sorted(S3_SECRETS),
                help="add read-only S3 keys, or with write the keys that can write",
            )
            sub.add_argument("--ttl", type=ttl_seconds, default=7200, help="such as 30m or 2h")
            sub.add_argument(
                "--require-west", action="store_true", help="for bulk I/O on a West claim"
            )
            sub.add_argument("--cpu", default=DEFAULT_CPU, help="request and limit")
            sub.add_argument("--memory", default=DEFAULT_MEMORY, help="request and limit")
            sub.add_argument(
                "--wait", type=float, default=WAIT_SECONDS, help="seconds to wait to run"
            )
            sub.add_argument("--dry-run", action="store_true", help="server dry run only")
        if command == "exec":
            sub.add_argument("--script", type=Path, required=True)
            sub.add_argument("--interpreter", help="default: the shell of the profile, or sh")
            sub.add_argument("--timeout", type=float, default=EXEC_SECONDS)
            sub.add_argument("args", nargs="*", help="arguments of the script, after --")
        if command == "fetch":
            sub.add_argument("source", help="path in the Pod")
            sub.add_argument("target", type=Path, help="new local path")
        if command != "start":
            sub.add_argument("--out", type=Path, required=True, help="original start folder")
    args = parser.parse_args(argv)
    if args.command == "start" and args.writable and not args.claim:
        parser.error("--writable needs --claim.")
    return args


def main(
    argv: Sequence[str] | None = None,
    *,
    read_source: Callable[[str], str] = head_text,
) -> int:
    """Run one command of the command line, and return its exit status."""

    args = parse_args(sys.argv[1:] if argv is None else argv)
    namespace, name = args.namespace, args.name
    try:
        if args.command == "start":
            profile = PROFILES[args.profile]
            request = Request(
                name=name,
                namespace=namespace,
                profile=args.profile,
                image=pinned_image(profile, read_source(profile.source)),
                ttl=args.ttl,
                claim=args.claim,
                mount=args.mount,
                writable=args.writable,
                s3=args.s3,
                require_west=args.require_west,
                cpu=args.cpu,
                memory=args.memory,
            )
            return start(request, args.out, dry_run=args.dry_run, wait_seconds=args.wait)
        if args.command == "exec":
            script = args.script.read_text()
            return run_script(
                namespace,
                name,
                script,
                args.args,
                out=args.out,
                interpreter=args.interpreter,
                timeout=args.timeout,
            )
        if args.command == "fetch":
            size, digest = fetch(namespace, name, args.source, args.target, out=args.out)
            print(f"Fetched {args.source} to {args.target}: {size} bytes, SHA-256 {digest}.")
            return 0
        return stop(namespace, name, args.out)
    except (LookupError, ValueError, FileExistsError) as error:
        print(error, file=sys.stderr)
        return 1
    except (KubectlError, subprocess.TimeoutExpired, subprocess.CalledProcessError) as error:
        print(f"Pod {namespace}/{name}: {redact(str(error))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
