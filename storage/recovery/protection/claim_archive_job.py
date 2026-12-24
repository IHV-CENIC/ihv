"""Run a Job that archives retained claims to West S3, and keep its receipts.

Run it from the repository root::

    python3 -m storage.recovery.protection.claim_archive_job --namespace NS --claim CLAIM
        [--claim CLAIM ...] --prefix _backups/OWNER --set NAME --run-as UID[:GID]
        --out FOLDER [--image REF] [--deadline SECONDS] [--render-only | --dry-run]

The command reads each claim and refuses one that is absent, not ``Bound``, or mounted by a Pod
of the namespace that runs, because it archives retained claims only: a live writer gives a
copy that does not restore. Then it renders one Job, saves it in ``FOLDER/job.json``, and runs
and follows it with ``k8s/jobs/derived_job.py`` into ``FOLDER/follow``. ``--render-only``
stops after the save. ``--dry-run`` sends the Job with ``--dry-run=server`` and makes nothing.
After the follow, the command copies the receipt of each claim from the log to
``FOLDER/receipts.jsonl``.

The Job runs ``storage/recovery/protection/claim_archive.py`` in the image
``ihv-alert-audit-backup``, which has age and boto3. The image and the age recipient of the
recovery key come from ``k8s/monitoring/alert-audit-backup.yaml`` at ``HEAD``, so nobody copies
a digest or a key by hand. ``--image`` takes another digest of the same image, such as a build
that waits for its rollout. The Pod mounts each claim read-only at ``/claims/CLAIM`` and runs
as ``--run-as``, the owner of the files of the claims. No storage class limits where its claims
mount, so the region sets only the speed. When each claim is in a West pool, the Pod requires
``us-west``, because a bulk read of a West claim from another region runs slower. Else it
prefers ``us-west``, the region of the archive bucket. The S3 keys come from the Secret of the
namespace in ``S3_SECRETS`` by ``secretKeyRef``. The command never deletes a claim, a Job, or
an S3 object.

Exit status: 0 when the Job passes with a passed receipt of each claim, or for a rendered Job
or an accepted dry run. 1 when the Job ends without a passed receipt of each claim. 2 for a
usage error or a refused claim. Else the class of ``k8s/jobs/follow_job.py``.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

import yaml

from common.io import kubectl
from common.io.kubectl import KubectlError
from common.io.redaction import redact
from k8s.jobs import derived_job
from k8s.jobs.job_evidence import PROCESS_SECONDS, REQUEST_SECONDS, dns_label, new_folder
from k8s.jobs.reader_pod import US_WEST, Profile, head_text, pinned_image
from k8s.nodes.cluster_node_exclusions import constrain_job_nodes
from storage.recovery.protection.claim_archive import CLAIMS_ROOT, MODULE, RECEIPT_MARK, prefix

MANAGER = "storage.recovery.protection.claim_archive_job"
MANAGER_LABEL = "app.kubernetes.io/managed-by"
# The committed file that pins the image and holds the recovery recipient.
SOURCE = "k8s/monitoring/alert-audit-backup.yaml"
IMAGE = Profile(
    SOURCE, "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-alert-audit-backup", "sh"
)
RECIPIENT_CONFIGMAP = "ihv-alert-audit-backup-recipient"
# The Secret in each namespace whose keys can write the archive bucket.
S3_SECRETS = {"ihv-cenic": "s3-credentials", "nrp-thingsboard": "ihv-monitoring-log-s3"}
S3_KEYS = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "S3_ENDPOINT_URL")
EXCLUSION_PROFILE = "monitoring"
# The storage classes of the West pools. The other classes name their region.
WEST_CLASSES = frozenset({"rook-ceph-block", "rook-cephfs"})
# Requests equal limits. NRP does not check the use of a Pod of at most 1 CPU and 2 GiB.
RESOURCES = {"cpu": "1", "memory": "1Gi"}
DEADLINE_SECONDS = 14400
TTL_SECONDS = 172800
# The follow waits this much longer than the Job deadline, to save the last log.
FOLLOW_MARGIN_SECONDS = 900
DIGEST = re.compile(rf"{re.escape(IMAGE.image)}(:[\w][\w.-]{{0,127}})?@sha256:[0-9a-f]{{64}}")
ENDED = {"Succeeded", "Failed"}


@dataclass(frozen=True)
class Plan:
    """The settings of one archive Job, from the command line and the cluster.

    Attributes:
        namespace: Namespace of the claims and the Job.
        name: Job name.
        claim_uids: UID of each claim, by claim name, in the order of the command line.
        prefix: S3 prefix below the bucket.
        set_name: Folder below the prefix.
        image: Digest reference of the archive image.
        recipient: age recipient of the recovery key.
        run_as: User and group of the Pod.
        require_west: Whether the Pod requires ``us-west``, else it prefers it.
        deadline: Seconds before the Job ends.
    """

    namespace: str
    name: str
    claim_uids: dict[str, str]
    prefix: str
    set_name: str
    image: str
    recipient: str
    run_as: tuple[int, int]
    require_west: bool = True
    deadline: int = DEADLINE_SECONDS


def render_job(plan: Plan) -> dict[str, Any]:
    """Return the archive Job of a plan, with the node exclusions and the region rule."""

    command = ["python3", "-m", MODULE, "--set", plan.set_name, "--prefix", plan.prefix]
    command += [f"--claim={claim}={uid}" for claim, uid in plan.claim_uids.items()]
    secret = S3_SECRETS[plan.namespace]
    env: list[dict[str, Any]] = [
        {"name": "RECIPIENT", "value": plan.recipient},
        {"name": "AWS_EC2_METADATA_DISABLED", "value": "true"},
        {"name": "AWS_DEFAULT_REGION", "value": "us-east-1"},
        {"name": "HOME", "value": "/work"},
    ]
    env += [
        {"name": key, "valueFrom": {"secretKeyRef": {"name": secret, "key": key}}}
        for key in S3_KEYS
    ]
    env += [
        {"name": name, "valueFrom": {"fieldRef": {"fieldPath": path}}}
        for name, path in (("POD_NAME", "metadata.name"), ("NODE_NAME", "spec.nodeName"))
    ]
    mounts = [
        {"name": f"claim-{index}", "mountPath": f"{CLAIMS_ROOT}/{claim}", "readOnly": True}
        for index, claim in enumerate(plan.claim_uids)
    ]
    volumes: list[dict[str, Any]] = [
        {
            "name": f"claim-{index}",
            "persistentVolumeClaim": {"claimName": claim, "readOnly": True},
        }
        for index, claim in enumerate(plan.claim_uids)
    ]
    volumes.append({"name": "work", "emptyDir": {"medium": "Memory", "sizeLimit": "16Mi"}})
    container = {
        "name": "archive",
        "image": plan.image,
        "imagePullPolicy": "IfNotPresent",
        "command": command,
        "env": env,
        "resources": {"requests": dict(RESOURCES), "limits": dict(RESOURCES)},
        "securityContext": {
            "allowPrivilegeEscalation": False,
            "capabilities": {"drop": ["ALL"]},
        },
        "volumeMounts": [*mounts, {"name": "work", "mountPath": "/work"}],
    }
    labels = {
        "app.kubernetes.io/name": "claim-archive",
        "app.kubernetes.io/part-of": "ihv-data-protection",
        MANAGER_LABEL: MANAGER,
    }
    user, group = plan.run_as
    job: dict[str, Any] = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {"name": plan.name, "namespace": plan.namespace, "labels": labels},
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": plan.deadline,
            "ttlSecondsAfterFinished": TTL_SECONDS,
            "template": {
                "metadata": {"labels": dict(labels)},
                "spec": {
                    "restartPolicy": "Never",
                    "automountServiceAccountToken": False,
                    "activeDeadlineSeconds": plan.deadline
                    - derived_job.POD_DEADLINE_MARGIN_SECONDS,
                    "securityContext": {
                        "runAsUser": user,
                        "runAsGroup": group,
                        "runAsNonRoot": True,
                        "seccompProfile": {"type": "RuntimeDefault"},
                    },
                    "containers": [container],
                    "volumes": volumes,
                },
            },
        },
    }
    job = constrain_job_nodes(job, profiles=[EXCLUSION_PROFILE])
    affinity = job["spec"]["template"]["spec"].setdefault("affinity", {})
    nodes = affinity.setdefault("nodeAffinity", {})
    if not plan.require_west:
        nodes["preferredDuringSchedulingIgnoredDuringExecution"] = [
            {"weight": 100, "preference": {"matchExpressions": [deepcopy(US_WEST)]}}
        ]
        return job
    required = nodes.setdefault(
        "requiredDuringSchedulingIgnoredDuringExecution", {"nodeSelectorTerms": [{}]}
    )
    for term in required["nodeSelectorTerms"]:
        term.setdefault("matchExpressions", []).append(deepcopy(US_WEST))
    return job


def committed_settings(text: str) -> tuple[str, str]:
    """Return the image pin and the recovery recipient of the committed source manifest.

    Raises:
        ValueError: If the text pins no image or more than one, or has no recipient.
    """

    image = pinned_image(IMAGE, text)
    for document in yaml.safe_load_all(text):
        if (
            isinstance(document, dict)
            and document.get("kind") == "ConfigMap"
            and document.get("metadata", {}).get("name") == RECIPIENT_CONFIGMAP
        ):
            recipient = str(document.get("data", {}).get("recipient.txt", "")).strip()
            if recipient.startswith("age1") and len(recipient.split()) == 1:
                return image, recipient
    raise ValueError(f"{SOURCE} holds no age recipient in ConfigMap {RECIPIENT_CONFIGMAP}.")


def claim_uids(namespace: str, claims: Sequence[str]) -> tuple[dict[str, str], bool]:
    """Return the UID of each claim and whether each claim is in a West pool.

    The command refuses a claim that is absent, unbound, or in use.

    Raises:
        LookupError: If a claim is absent, not ``Bound``, or mounted by a Pod that runs.
    """

    pods = kubectl.run_json(
        "get",
        "pods",
        "-o",
        "json",
        namespace=namespace,
        request_timeout=REQUEST_SECONDS,
        timeout=PROCESS_SECONDS,
    )
    users: dict[str, list[str]] = {}
    for pod in (pods or {}).get("items", []):
        if pod.get("status", {}).get("phase") in ENDED:
            continue
        for volume in pod.get("spec", {}).get("volumes", []):
            claim = (volume.get("persistentVolumeClaim") or {}).get("claimName")
            if claim:
                users.setdefault(claim, []).append(pod["metadata"]["name"])
    found: dict[str, str] = {}
    west = True
    for claim in claims:
        item = kubectl.run_json(
            "get",
            "pvc",
            claim,
            "--ignore-not-found",
            "-o",
            "json",
            namespace=namespace,
            request_timeout=REQUEST_SECONDS,
            timeout=PROCESS_SECONDS,
        )
        if not item:
            raise LookupError(f"Claim {namespace}/{claim} does not exist.")
        phase = item.get("status", {}).get("phase")
        if phase != "Bound":
            raise LookupError(f"Claim {namespace}/{claim} is {phase}, not Bound.")
        if claim in users:
            pods_text = ", ".join(users[claim])
            raise LookupError(
                f"Claim {namespace}/{claim} is in use by {pods_text}. Archive only a "
                "retained claim."
            )
        found[claim] = item["metadata"]["uid"]
        west = west and item.get("spec", {}).get("storageClassName") in WEST_CLASSES
    return found, west


def receipts_of(folder: Path) -> list[dict[str, Any]]:
    """Return the receipt of each ``RECEIPT`` line in the logs below ``folder``."""

    found = []
    for path in sorted(folder.rglob("*.log")):
        for line in path.read_text(errors="replace").splitlines():
            if line.startswith(RECEIPT_MARK):
                try:
                    receipt = json.loads(line.removeprefix(RECEIPT_MARK))
                except ValueError:
                    continue
                if isinstance(receipt, dict):
                    found.append(receipt)
    return found


def job_main(
    args: argparse.Namespace,
    *,
    read: Callable[[str], str] = head_text,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    runner: Callable[..., int] = derived_job.run,
) -> int:
    """Render, run, and follow the archive Job, and save the receipts."""

    try:
        image, recipient = committed_settings(read(SOURCE))
        image = args.image or image
        uids, west = claim_uids(args.namespace, args.claim)
        name = dns_label(f"claim-archive-{args.set_name}-{now():%m%d%H%M}")
    except (KubectlError, subprocess.SubprocessError, LookupError, ValueError) as error:
        print(redact(str(error)), file=sys.stderr)
        return 2
    except argparse.ArgumentTypeError as error:
        print(f"Give a shorter --set: {error}", file=sys.stderr)
        return 2
    plan = Plan(
        namespace=args.namespace,
        name=name,
        claim_uids=uids,
        prefix=args.prefix,
        set_name=args.set_name,
        image=image,
        recipient=recipient,
        run_as=args.run_as,
        require_west=west,
        deadline=args.deadline,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(render_job(plan), indent=1, sort_keys=True) + "\n"
    (args.out / "job.json").write_text(text)
    claims_text = ", ".join(f"{claim} ({uid})" for claim, uid in uids.items())
    region = "requires" if west else "prefers"
    print(f"Job {args.namespace}/{name} archives {claims_text}, and {region} us-west.")
    print(f"Job: {args.out / 'job.json'}")
    if args.render_only:
        return 0
    status = runner(
        text, args.out, dry_run=args.dry_run, timeout=args.deadline + FOLLOW_MARGIN_SECONDS
    )
    if args.dry_run:
        return status
    receipts = receipts_of(args.out / "follow")
    with (args.out / "receipts.jsonl").open("w") as handle:
        for receipt in receipts:
            handle.write(json.dumps(receipt, sort_keys=True) + "\n")
    for receipt in receipts:
        verdict = "passed" if receipt.get("passed") else "FAILED"
        print(f"{receipt.get('claim')}: {verdict} {receipt.get('key')}")
    passed = {receipt.get("claim") for receipt in receipts if receipt.get("passed") is True}
    if status == 0 and passed != set(uids):
        print("The Job ended without a passed receipt of each claim.", file=sys.stderr)
        return 1
    return status


def run_as(text: str) -> tuple[int, int]:
    """Return the user and the group of a ``UID`` or ``UID:GID`` option, neither of them 0."""

    user, _, group = text.partition(":")
    try:
        pair = int(user), int(group or user)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text} is not UID or UID:GID.") from None
    if min(pair) < 1:
        raise argparse.ArgumentTypeError("The Pod runs as a user and a group other than 0.")
    return pair


def image(text: str) -> str:
    """Return a digest reference of the archive image."""

    if DIGEST.fullmatch(text) is None:
        raise argparse.ArgumentTypeError(f"{text} is not a digest of {IMAGE.image}.")
    return text


def deadline(text: str) -> int:
    """Return a Job deadline of 10 minutes to 24 hours, in seconds."""

    seconds = int(text)
    if not 600 <= seconds <= 86400:
        raise argparse.ArgumentTypeError("The deadline must be 600 to 86400 seconds.")
    return seconds


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse the command line."""

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--namespace", "-n", required=True, choices=sorted(S3_SECRETS))
    parser.add_argument("--claim", action="append", required=True, type=dns_label)
    parser.add_argument("--prefix", required=True, type=prefix)
    parser.add_argument("--set", dest="set_name", required=True, type=dns_label)
    parser.add_argument(
        "--run-as",
        required=True,
        type=run_as,
        help="Owner of the files: 101 for Spilo, 26 for CloudNativePG, 70 for PostGIS "
        "Alpine, 1001 for Bitnami.",
    )
    parser.add_argument("--out", required=True, type=new_folder)
    parser.add_argument("--image", type=image)
    parser.add_argument("--deadline", type=deadline, default=DEADLINE_SECONDS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--render-only", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if len(set(args.claim)) != len(args.claim):
        parser.error("Give each claim once.")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Run the archive Job of the command line, and return the exit status."""

    return job_main(parse_args(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    raise SystemExit(main())
