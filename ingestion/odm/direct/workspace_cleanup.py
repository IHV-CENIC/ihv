"""Remove the claim workspace of a direct-ODM entry after its product is confirmed.

The workspace upload copies the outputs of a claim workspace to S3 and keeps the folder, so a
failed or unfinished run can resume there. When the entry reaches ``completed``, which needs a
verified public COG and one catalog record, the batch tick submits a small cleanup Job on the
West claim. The Job refuses a folder that is a symbolic link, that resolves to another path, or
whose path is not the workspace of the entry. It then compares each file that the upload copies
with S3 by size, with a read-only ``rclone check``, and only then removes the folder. It never
writes to or deletes from S3.

Only claim workspaces get a cleanup. ``keep_workspace: true`` on an entry keeps its folder.
``execution.workspace_cleanup`` records each step: ``pending`` and ``submitted``, then
``removed`` with the folder, bytes, files, and time, ``absent`` when the folder was already
gone, ``kept`` with a reason, or ``failed`` after the third attempt. Each attempt has its own
Job name. An upload that does not
match keeps the folder and sets ``workspace_upload_mismatch`` on the execution.
"""

from __future__ import annotations

import json
import shlex
from collections.abc import Mapping, MutableMapping
from datetime import UTC, datetime
from typing import Any

from common.values.text_values import identifier_slug
from ingestion.kubernetes.kubernetes_job_identity import (
    bounded_kubernetes_job_name,
    kubernetes_stage_labels,
)
from ingestion.kubernetes.kubernetes_job_manifest import volume_mounts
from ingestion.kubernetes.kubernetes_rclone_container import (
    build_rclone_container,
    build_rclone_transfer_job,
)
from ingestion.odm.direct import batch_kubernetes as _kubernetes
from ingestion.odm.direct.batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_scratch_workspace_volume,
    place_direct_odm_job,
)
from ingestion.odm.direct.batch_transfer_jobs import direct_odm_workspace_output

WORKSPACE_ROOT = "/workspace"
TERMINATION_LOG = "/dev/termination-log"
MISMATCH_EXIT = 3
REFUSED_EXIT = 4
CLEANUP_STAGE: _kubernetes.DirectOdmJobStage = "workspace_cleanup"
_CONTAINER = "cleanup"
_MAX_ATTEMPTS = 3


def claim_workspace_folder(entry: Mapping[str, Any]) -> str:
    """Return the claim workspace folder of an entry, the one folder its cleanup may remove.

    Raises:
        ValueError: If the entry runs on a node-local disk, or its dataset ID gives no folder
            name.
    """

    if entry.get("workspace_mode") == "node_local":
        raise ValueError("a node-local entry has no claim workspace")
    slug = identifier_slug(entry.get("dataset_id"))
    if not slug:
        raise ValueError("the dataset ID gives no workspace folder name")
    return checked_workspace_folder(f"{WORKSPACE_ROOT}/odm-{slug}", entry)


def checked_workspace_folder(folder: str, entry: Mapping[str, Any]) -> str:
    """Return folder when it is the workspace of the entry, directly under the scratch root.

    Raises:
        ValueError: If folder is outside the root, holds a relative part, or has another name.
    """

    parts = folder.split("/")
    expected = f"odm-{identifier_slug(entry.get('dataset_id'))}"
    if (
        not folder.startswith(WORKSPACE_ROOT + "/")
        or any(part in {"", ".", ".."} for part in parts[1:])
        or "/".join(parts[:-1]) != WORKSPACE_ROOT
        or parts[-1] != expected
    ):
        raise ValueError(
            f"refused workspace folder {folder!r}: not {WORKSPACE_ROOT}/{expected}"
        )
    return folder


def plan_workspace_cleanup(
    entry: Mapping[str, Any], execution: MutableMapping[str, Any]
) -> None:
    """Record the cleanup of a completed entry: pending, or kept when the entry opts out.

    A node-local entry has no claim workspace, so it gets no record.
    """

    if entry.get("workspace_mode") == "node_local" or "workspace_cleanup" in execution:
        return
    if entry.get("keep_workspace", False) is not False:
        execution["workspace_cleanup"] = {"state": "kept", "reason": "keep_workspace"}
        return
    execution["workspace_cleanup"] = {
        "state": "pending",
        "folder": claim_workspace_folder(entry),
        "attempts": 0,
    }


def cleanup_in_progress(execution: Mapping[str, Any]) -> bool:
    """Return whether the cleanup of a completed entry still has a step to take."""

    record = execution.get("workspace_cleanup")
    return isinstance(record, Mapping) and record.get("state") in {"pending", "submitted"}


def advance_workspace_cleanup(
    entry: Mapping[str, Any],
    execution: MutableMapping[str, Any],
    *,
    batch_id: str,
    submit: bool,
    batch_api: Any,
) -> None:
    """Submit the cleanup Job of a completed entry, or record the result of that Job.

    Args:
        entry: Completed approval-manifest candidate on a claim workspace.
        execution: Mutable execution record of the entry, with a pending or submitted cleanup.
        batch_id: Durable ID of the manifest batch that owns the Job.
        submit: Whether this tick may create Kubernetes Jobs.
        batch_api: Kubernetes BatchV1 API-compatible client.
    """

    record = execution["workspace_cleanup"]
    if record["state"] == "pending":
        if entry.get("keep_workspace", False) is not False:
            execution["workspace_cleanup"] = {"state": "kept", "reason": "keep_workspace"}
        elif submit:
            attempt = int(record.get("attempts", 0)) + 1
            job = build_workspace_cleanup_job(entry, batch_id=batch_id, attempt=attempt)
            _kubernetes.submit_job(batch_api, job, execution, stage=CLEANUP_STAGE)
            record.update(state="submitted", attempts=attempt)
        return
    attempts = int(record.get("attempts", 0))
    observation = _kubernetes.observe_job(
        batch_api,
        execution,
        stage=CLEANUP_STAGE,
        default_name=workspace_cleanup_job_name(str(entry["dataset_id"]), attempts),
    )
    if observation.state == "succeeded":
        _record_success(record, cleanup_message(batch_api, observation.identity))
        return
    if observation.state == "running":
        return
    code = None
    if observation.state == "failed":
        code = _kubernetes.job_failure_exit_code(
            batch_api, observation.identity.name, namespace=observation.identity.namespace
        )
    if code == MISMATCH_EXIT:
        record.update(state="kept", reason="upload_mismatch")
        execution["workspace_upload_mismatch"] = True
    elif code == REFUSED_EXIT:
        record.update(state="kept", reason="folder_refused")
    elif attempts < _MAX_ATTEMPTS:
        record["state"] = "pending"
    else:
        record.update(state="failed", reason=f"cleanup_job_{observation.state}")


def _record_success(
    record: MutableMapping[str, Any], message: Mapping[str, Any] | None
) -> None:
    """Record a removed or absent folder from the termination message of the cleanup Job."""

    if message is not None and message.get("folder") != record.get("folder"):
        message = None
    if message is not None and message.get("absent") is True:
        record["state"] = "absent"
        return
    record["state"] = "removed"
    if message is None:
        record["observed_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        record["detail"] = "the Job succeeded, its termination message is gone"
        return
    for field in ("bytes", "files", "checked_files", "removed_at"):
        if field in message:
            record[field] = message[field]


def cleanup_message(
    batch_api: Any, identity: _kubernetes.DirectOdmJobIdentity
) -> dict[str, Any] | None:
    """Return the JSON termination message of the cleanup Pod, or None when it is gone.

    NRP removes finished Pods within hours, so the batch tick reads the message at the first
    observation of the finished Job. A client without ``api_client`` reads no Pods.
    """

    api_client = getattr(batch_api, "api_client", None)
    if api_client is None:
        return None
    try:
        from kubernetes import client

        pods = client.CoreV1Api(api_client).list_namespaced_pod(
            identity.namespace,
            label_selector=f"job-name={identity.name}",
            _request_timeout=(5, 15),
        )
    except Exception:  # Kubernetes errors only lose the details of the record.
        return None
    for pod in pods.items or []:
        for status in (pod.status and pod.status.container_statuses) or []:
            terminated = status.state and status.state.terminated
            if not terminated or not terminated.message:
                continue
            try:
                message = json.loads(terminated.message)
            except ValueError:
                continue
            if isinstance(message, dict):
                return message
    return None


def workspace_cleanup_job_name(dataset_id: str, attempt: int = 1) -> str:
    """Return the bounded name of one attempt of the cleanup Job of a dataset.

    Each later attempt gets its own name, so it never adopts the failed Job of an earlier one.
    """

    if attempt <= 1:
        return bounded_kubernetes_job_name("map-cleanup", dataset_id)
    return bounded_kubernetes_job_name("map-cleanup", f"{dataset_id}-attempt-{attempt}")


def build_workspace_cleanup_job(
    entry: Mapping[str, Any], *, batch_id: str, attempt: int = 1
) -> dict[str, Any]:
    """Build the Job that checks the upload of a claim workspace and then removes the folder.

    The Job uses the default rclone container, 1 CPU and 2 GiB, with the scratch claim. Its Pod
    failure policy keeps exit code 3, an upload that does not match, and exit code 4, a refused
    folder, in the Failed condition of the Job.

    Raises:
        ValueError: If the entry has no claim workspace.
    """

    folder = claim_workspace_folder(entry)
    dataset_id = str(entry["dataset_id"])
    container = build_rclone_container(
        name=_CONTAINER,
        script=cleanup_script(folder, direct_odm_workspace_output(entry)),
        volume_mounts=volume_mounts("workspace", WORKSPACE_ROOT),
    )
    container["terminationMessagePath"] = TERMINATION_LOG
    container["terminationMessagePolicy"] = "File"
    job = build_rclone_transfer_job(
        name=workspace_cleanup_job_name(dataset_id, attempt),
        namespace=DIRECT_ODM_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(
            "map-direct-odm-batch", batch_id, dataset_id, "workspace-cleanup"
        ),
        container=container,
        workspace_volume=direct_odm_scratch_workspace_volume(),
    )
    job["spec"]["podFailurePolicy"] = {
        "rules": [
            {
                "action": "Count",
                "onPodConditions": [{"type": "DisruptionTarget", "status": "True"}],
            },
            {
                "action": "FailJob",
                "onExitCodes": {
                    "containerName": _CONTAINER,
                    "operator": "In",
                    "values": [MISMATCH_EXIT, REFUSED_EXIT],
                },
            },
        ]
    }
    return place_direct_odm_job(job)


def cleanup_script(folder: str, output: str) -> str:
    """Return the shell lines that check the upload of folder and then remove it.

    Exit code 4 refuses a folder that is a symbolic link, is not a folder, or resolves to
    another path. Exit code 3 keeps a folder with no output file, or with a file that S3 lacks
    or holds at another size. Another rclone failure exits 1 and keeps the folder. The removal
    record goes to the termination message.

    Args:
        folder: Checked workspace folder, directly under the scratch root.
        output: S3 prefix that the workspace upload copied the folder to.
    """

    f = shlex.quote(folder)
    log = TERMINATION_LOG
    return (
        f"folder={f}\n"
        'if [ -L "$folder" ]; then echo "refused: $folder is a symbolic link" >&2; '
        f"exit {REFUSED_EXIT}; fi\n"
        'if [ ! -e "$folder" ]; then\n'
        f'  printf \'{{"folder": "%s", "absent": true}}\\n\' "$folder" > {log}\n'
        '  echo "$folder is absent"\n'
        "  exit 0\n"
        "fi\n"
        'if [ ! -d "$folder" ]; then echo "refused: $folder is not a folder" >&2; '
        f"exit {REFUSED_EXIT}; fi\n"
        'real=$(cd -P -- "$folder" && pwd)\n'
        'if [ "$real" != "$folder" ]; then echo "refused: $folder resolves to $real" >&2; '
        f"exit {REFUSED_EXIT}; fi\n"
        "status=0 missing=/tmp/missing-on-s3 differ=/tmp/other-size\n"
        'touch "$missing" "$differ"\n'
        f'rclone check "$folder" {shlex.quote(output)} --one-way --size-only \\\n'
        "  --exclude '/images/**' --config /config/rclone/rclone.conf \\\n"
        '  --missing-on-dst "$missing" --differ "$differ" || status=$?\n'
        'checked=$(find "$folder" -type f ! -path "$folder/images/*" | wc -l | tr -d " ")\n'
        'if [ -s "$missing" ] || [ -s "$differ" ] || [ "$checked" -eq 0 ]; then\n'
        '  echo "upload mismatch: $checked output files," \\\n'
        '    "$(wc -l < "$missing" | tr -d " ") missing in S3," \\\n'
        '    "$(wc -l < "$differ" | tr -d " ") of another size" >&2\n'
        '  head -n 20 "$missing" "$differ" >&2\n'
        f"  exit {MISMATCH_EXIT}\n"
        "fi\n"
        'if [ "$status" -ne 0 ]; then echo "rclone check failed with exit $status" >&2; '
        "exit 1; fi\n"
        'files=$(find "$folder" -type f | wc -l | tr -d " ")\n'
        'bytes=$(find "$folder" -type f -exec stat -c %s {} + '
        "| awk '{s += $1} END {printf \"%.0f\", s}')\n"
        'rm -rf -- "$folder"\n'
        'test ! -e "$folder"\n'
        "removed_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)\n"
        'printf \'{"folder": "%s", "bytes": %s, "files": %s, '
        '"checked_files": %s, "removed_at": "%s"}\\n\' '
        f'"$folder" "$bytes" "$files" "$checked" "$removed_at" > {log}\n'
        'echo "removed $folder: $files files, $bytes bytes, $checked checked in S3"\n'
    )


__all__ = [
    "CLEANUP_STAGE",
    "MISMATCH_EXIT",
    "REFUSED_EXIT",
    "advance_workspace_cleanup",
    "build_workspace_cleanup_job",
    "checked_workspace_folder",
    "claim_workspace_folder",
    "cleanup_in_progress",
    "cleanup_message",
    "cleanup_script",
    "plan_workspace_cleanup",
    "workspace_cleanup_job_name",
]
