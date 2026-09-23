"""Keep download, ODM, and verified publication on one node-local workspace.

Sequential containers share a disk-backed emptyDir. The Pod reserves peak resources for
its whole lifetime. Existing CephFS Jobs retain their separate legacy state transitions.
"""

from __future__ import annotations

import math
import shlex
from collections.abc import Mapping
from typing import Any

from common.text_values import identifier_slug
from ingestion.media_storage_paths import published_set_prefix
from ingestion.direct_odm_batch_process_job import build_direct_odm_job
from ingestion.direct_odm_batch_transfer_jobs import build_direct_odm_transfer_job
from ingestion.kubernetes_job_identity import bounded_kubernetes_job_name
from ingestion.kubernetes_rclone_container import rclone_config_script


def local_odm_job_name(dataset_id: str) -> str:
    """Return the separate identity used for a local-workspace execution."""

    return bounded_kubernetes_job_name("map-local-odm", dataset_id)


def build_local_odm_job(
    entry: Mapping[str, Any], *, batch_id: str, job_name: str | None = None
) -> dict[str, Any]:
    """Build ordered download, processing, and verified-upload containers.

    An ordinary processor exit passes control to the uploader, which preserves a separate
    failure checkpoint and then fails the Job. OOM, eviction, or node loss can prevent
    upload and require a fresh source download.
    Successful publication is verified before the local workspace is removed.
    An optional ``local_workspace_gib`` integer can raise the default storage budget.
    Invalid values or budgets below the default raise ``ValueError``.
    """

    job = build_direct_odm_job(entry, batch_id=batch_id)
    pod = job["spec"]["template"]["spec"]
    process = pod["containers"][0]
    download_job = build_direct_odm_transfer_job(
        entry, stage="source-download", batch_id=batch_id
    )
    transfer_pod = download_job["spec"]["template"]["spec"]
    download = transfer_pod["containers"][0]
    upload = build_direct_odm_transfer_job(entry, stage="workspace-upload", batch_id=batch_id)[
        "spec"
    ]["template"]["spec"]["containers"][0]
    workdir = "/workspace/odm-" + identifier_slug(entry["dataset_id"])
    name = job_name or local_odm_job_name(str(entry["dataset_id"]))
    size_gib = max(64, math.ceil(10 * int(entry.get("total_size") or 0) / 1024**3))
    if "local_workspace_gib" in entry:
        override = entry["local_workspace_gib"]
        if type(override) is not int or override < size_gib:
            raise ValueError(
                "Local workspace size must be an integer at least as large as the default"
            )
        size_gib = override
    storage = f"{size_gib}Gi"
    guard = (
        "filesystem=$(stat -f -c %T /workspace)\n"
        'case "$filesystem" in ext2/ext3|ext4|xfs|btrfs|zfs) ;;\n'
        '*) echo "ODM requires a local disk filesystem: $filesystem" >&2; exit 1;; esac\n'
    )
    download["args"][0] = "set -eu\n" + guard + download["args"][0]
    command = process["args"][0]
    exit_path = shlex.quote(workdir + "/local-process.exit")
    # The final transfer container must run even when ODM exits unsuccessfully.
    process["args"][0] = (
        "set -eu\n"
        + guard
        + "set +e\n/bin/bash -c "
        + shlex.quote(command)
        + f" > {shlex.quote(workdir + '/local-process.log')} 2>&1\n"
        + f"result=$?\nprintf '%s\\n' \"$result\" > {exit_path}\n"
        + "exit 0\n"
    )
    prefix = str(entry["set_prefix"]).strip("/")
    if not prefix.startswith(("IHV/SORTED/", "IHV_UPLOAD/_unsorted/M3M/")):
        raise ValueError("local ODM publication requires an approved source prefix")
    if ".." in prefix.split("/"):
        raise ValueError("local ODM publication prefix contains traversal")
    upload["args"][0] = _upload_script(workdir, prefix, name)
    for container in (download, process, upload):
        for role in ("requests", "limits"):
            container["resources"][role]["ephemeral-storage"] = storage
    pod["initContainers"] = [download, process]
    pod["containers"] = [upload]
    pod["volumes"] = [
        {"name": "workspace", "emptyDir": {"sizeLimit": storage}},
        *[v for v in transfer_pod["volumes"] if v["name"] != "workspace"],
    ]
    job["metadata"]["name"] = name
    job["spec"]["activeDeadlineSeconds"] = 216000
    return job


def _upload_script(workdir: str, prefix: str, job_name: str) -> str:
    """Verify canonical outputs or preserve a failed processor's checkpoint."""

    source = shlex.quote(workdir)
    prefix = published_set_prefix(prefix)
    output = shlex.quote(f"s3:ihv-cenic/{prefix}/derivatives/odm/")
    checkpoint = shlex.quote(f"s3:ihv-cenic/{prefix}/derivatives/odm-checkpoints/{job_name}/")
    config = "--config /config/rclone/rclone.conf"
    return (
        rclone_config_script()
        + f"result=$(cat {shlex.quote(workdir + '/local-process.exit')})\n"
        + f"destination={output}\n"
        + f'if [ "$result" -ne 0 ]; then destination={checkpoint}; fi\n'
        + 'if [ "$result" -eq 0 ]; then\n'
        + f"  test -s {shlex.quote(workdir + '/odm_orthophoto/odm_orthophoto.tif')}\nfi\n"
        + f'rclone copy {source} "$destination" {config} --exclude "images/**"\n'
        + f'rclone check {source} "$destination" {config} '
        + '--exclude "images/**" --one-way --download\n'
        + 'if [ "$result" -ne 0 ]; then exit "$result"; fi\n'
        + f"rm -rf {source}\n"
    )


__all__ = ["build_local_odm_job", "local_odm_job_name"]
