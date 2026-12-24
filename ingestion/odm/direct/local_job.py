"""Keep download, ODM, and verified publication on one node-local workspace.

Sequential containers share a disk-backed emptyDir. The Pod reserves peak resources for
its whole lifetime. Processor and uploader logs also reach the shared claim.
Existing CephFS Jobs retain their separate legacy state transitions.
"""

from __future__ import annotations

import math
import re
import shlex
from collections.abc import Mapping
from typing import Any

from common.values.text_values import identifier_slug
from ingestion.storage.media_storage_paths import (
    ODM_ORTHOPHOTO_PATH,
    ODM_STATS_PATH,
    odm_checkpoint_key,
    odm_output_key,
)
from ingestion.odm.image import panel_factors
from ingestion.odm.direct.entry_outputs import entry_output_prefix
from ingestion.odm.direct.batch_process_job import build_direct_odm_job
from ingestion.odm.direct.batch_job_support import (
    DIRECT_ODM_SCRATCH_CLAIM,
    set_direct_odm_region,
)
from ingestion.odm.direct.metadata_job import (
    build_odm_metadata_job,
    oblique_allowed,
    odm_metadata_script,
    verify_metadata_script,
)
from ingestion.odm.sorted.rtk_summary import RTK_SUMMARY_NAME, SOURCE_MANIFEST_NAME
from ingestion.odm.direct.batch_transfer_jobs import build_direct_odm_transfer_job
from ingestion.kubernetes.kubernetes_job_identity import bounded_kubernetes_job_name
from ingestion.kubernetes.kubernetes_rclone_container import rclone_config_script
from ingestion.odm.direct.source_selection import (
    SOURCE_SELECTION_REPORT,
    native_selection_command,
)

DIRECT_ODM_DIAGNOSTIC_ROOT = (
    "IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/direct-odm-diagnostics"
)


def local_odm_job_name(dataset_id: str) -> str:
    """Return the separate identity used for a local-workspace execution."""

    return bounded_kubernetes_job_name("map-local-odm", dataset_id)


def local_retry_metadata_dir(dataset_id: str, metadata_job_name: str) -> str:
    """Locate one token-specific metadata result on the shared scratch claim."""

    return "/odm-metadata/odm-" + identifier_slug(dataset_id) + "/" + metadata_job_name


def build_local_odm_metadata_job(
    entry: Mapping[str, Any], *, batch_id: str, job_name: str
) -> dict[str, Any]:
    """Download node-local sources and persist a token-specific orientation review."""

    if entry.get("workspace_mode") != "node_local":
        raise ValueError("local metadata preflight requires a node-local entry")
    job = build_odm_metadata_job(entry, batch_id=batch_id, job_name=job_name)
    pod = job["spec"]["template"]["spec"]
    metadata = pod["containers"][0]
    transfer = build_direct_odm_transfer_job(
        entry, stage="source-download", batch_id=batch_id
    )["spec"]["template"]["spec"]
    download = transfer["containers"][0]
    size_gib = max(64, math.ceil(2 * int(entry.get("total_size") or 0) / 1024**3) + 16)
    storage = f"{size_gib}Gi"
    for container in (download, metadata):
        for role in ("requests", "limits"):
            container["resources"][role]["ephemeral-storage"] = storage
    workdir = "/workspace/odm-" + identifier_slug(str(entry["dataset_id"]))
    evidence_dir = local_retry_metadata_dir(str(entry["dataset_id"]), job_name)
    metadata["args"][0] = _persist_local_metadata_script(
        odm_metadata_script(entry),
        workdir,
        evidence_dir,
        selected_families="source_family_selection" in entry,
    )
    metadata["command"], metadata["args"] = native_selection_command(metadata["args"][0])
    metadata["volumeMounts"].append({"name": "metadata", "mountPath": "/odm-metadata"})
    pod["initContainers"] = [download]
    pod["volumes"] = [
        {"name": "workspace", "emptyDir": {"sizeLimit": storage}},
        *[v for v in transfer["volumes"] if v["name"] != "workspace"],
        {"name": "metadata", "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM}},
    ]
    return set_direct_odm_region(job)


def _persist_local_metadata_script(
    command: str, workdir: str, evidence_dir: str, *, selected_families: bool = False
) -> str:
    """Retain orientation evidence even when a selected source is ineligible."""

    program, args = native_selection_command(command)
    return (
        "set +e\n"
        + shlex.join(program + args)
        + "\nresult=$?\nset -e\n"
        + f"source_dir={shlex.quote(workdir)}\n"
        + f"evidence_dir={shlex.quote(evidence_dir)}\n"
        + 'mkdir -p "$evidence_dir"\n'
        + f"for name in images.json {SOURCE_MANIFEST_NAME} "
        "odm-input-family-review.json odm-orientation-review.json "
        f"{RTK_SUMMARY_NAME} "
        + (SOURCE_SELECTION_REPORT + " " if selected_families else "")
        + "; do\n"
        + '  if [ "$result" -eq 0 ]; then test -s "$source_dir/$name"; fi\n'
        + '  if [ -f "$source_dir/$name" ]; then\n'
        + '    cp -- "$source_dir/$name" "$evidence_dir/$name"\n'
        + "  fi\n"
        + "done\n"
        + 'exit "$result"\n'
    )


def build_local_odm_job(
    entry: Mapping[str, Any],
    *,
    batch_id: str,
    job_name: str | None = None,
    require_metadata: bool = False,
    metadata_job_name: str | None = None,
) -> dict[str, Any]:
    """Build ordered download, processing, and verified-upload containers.

    An ordinary processor exit passes control to the uploader, which preserves a separate
    failure checkpoint and then fails the Job. A shared-claim log survives when OOM,
    eviction, or node loss prevents that upload. A retry still needs a fresh source download.
    Successful publication is verified before the local workspace is removed.
    An optional ``local_workspace_gib`` integer can raise the default storage budget.
    An optional ``local_process_memory_gib`` integer can raise only the processor's
    memory reservation and limit. Invalid or reduced budgets raise ``ValueError``.
    """

    job = build_direct_odm_job(entry, batch_id=batch_id, require_metadata=require_metadata)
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
    if "local_process_memory_gib" in entry:
        memory = entry["local_process_memory_gib"]
        default_memory = process["resources"]["requests"]["memory"]
        default_gib = _memory_gib(default_memory)
        if type(memory) is not int or memory < default_gib:
            raise ValueError(
                "Local process memory must be an integer at least as large as the profile"
            )
        for role in ("requests", "limits"):
            process["resources"][role]["memory"] = f"{memory}Gi"
    storage = f"{size_gib}Gi"
    guard = (
        "filesystem=$(stat -f -c %T /workspace)\n"
        'case "$filesystem" in ext2/ext3|ext4|xfs|btrfs|zfs) ;;\n'
        '*) echo "ODM requires a local disk filesystem: $filesystem" >&2; exit 1;; esac\n'
    )
    download["args"][0] = "set -eu\n" + guard + download["args"][0]
    command = process["args"][0]
    if require_metadata:
        metadata_dir = (
            local_retry_metadata_dir(str(entry["dataset_id"]), metadata_job_name)
            if metadata_job_name is not None
            else "/odm-metadata/odm-" + identifier_slug(entry["dataset_id"])
        )
        cache_source = shlex.quote(metadata_dir + "/images.json")
        cache_target = shlex.quote(workdir + "/images.json")
        command = (
            "set -euo pipefail\n"
            f"cp -- {cache_source} {cache_target}\n"
            f"cp -- {shlex.quote(metadata_dir + '/' + SOURCE_MANIFEST_NAME)} "
            f"{shlex.quote(workdir + '/' + SOURCE_MANIFEST_NAME)}\n"
            f"cp -- {shlex.quote(metadata_dir + '/' + RTK_SUMMARY_NAME)} "
            f"{shlex.quote(workdir + '/' + RTK_SUMMARY_NAME)}\n"
            + verify_metadata_script(
                workdir,
                asset_class=str(entry["asset_class"]),
                allow_oblique=oblique_allowed(entry),
            )
            + command
        )
        if "source_family_selection" in entry:
            command = (
                "set -euo pipefail\n"
                + f"cp -- {shlex.quote(metadata_dir + '/' + SOURCE_SELECTION_REPORT)} "
                + f"{shlex.quote(workdir + '/' + SOURCE_SELECTION_REPORT)}\n"
                + command
            )
        process["volumeMounts"].append(
            {"name": "diagnostics", "mountPath": "/odm-metadata", "readOnly": True}
        )
    # The final transfer container must run even when ODM exits unsuccessfully.
    diagnostics_dir = "/odm-diagnostics/local-process-logs/" + name
    process["args"][0] = _local_process_script(command, workdir, guard, diagnostics_dir)
    if "source_family_selection" in entry:
        process["command"], process["args"] = native_selection_command(process["args"][0])
    process["volumeMounts"].append({"name": "diagnostics", "mountPath": "/odm-diagnostics"})
    prefix = str(entry["set_prefix"]).strip("/")
    if not prefix.startswith(("IHV/SORTED/", "IHV_UPLOAD/_unsorted/M3M/")):
        raise ValueError("local ODM publication requires an approved source prefix")
    if ".." in prefix.split("/"):
        raise ValueError("local ODM publication prefix contains traversal")
    upload["args"][0] = _local_upload_script(
        _upload_script(workdir, entry_output_prefix(entry), name), diagnostics_dir
    )
    upload["volumeMounts"].append({"name": "diagnostics", "mountPath": "/odm-diagnostics"})
    for container in (download, process, upload):
        for role in ("requests", "limits"):
            container["resources"][role]["ephemeral-storage"] = storage
    pod["initContainers"] = [download, process]
    pod["containers"] = [upload]
    pod["volumes"] = [
        {"name": "workspace", "emptyDir": {"sizeLimit": storage}},
        *[v for v in transfer_pod["volumes"] if v["name"] != "workspace"],
        {
            "name": "diagnostics",
            "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
        },
    ]
    job["metadata"]["name"] = name
    return set_direct_odm_region(job)


def build_local_odm_diagnostic_job(
    entry: Mapping[str, Any], *, job_name: str, metadata_job_name: str
) -> dict[str, Any]:
    """Run a reviewed local source without publishing its output as a derivative."""

    if entry.get("workspace_mode") != "node_local":
        raise ValueError("isolated ODM diagnostics require a node-local entry")
    if re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", job_name) is None:
        raise ValueError("diagnostic Job name must be a Kubernetes-safe name")
    job = build_local_odm_job(
        entry,
        batch_id="direct-odm-diagnostic",
        job_name=job_name,
        require_metadata=True,
        metadata_job_name=metadata_job_name,
    )
    workdir = "/workspace/odm-" + identifier_slug(str(entry["dataset_id"]))
    root = f"s3:ihv-cenic/{DIRECT_ODM_DIAGNOSTIC_ROOT}/{job_name}/"
    job["spec"]["template"]["spec"]["containers"][0]["args"][0] = _local_upload_script(
        _upload_result_script(workdir, root + "output/", root + "checkpoint/"),
        "/odm-diagnostics/local-process-logs/" + job_name,
    )
    for labels in (job["metadata"]["labels"], job["spec"]["template"]["metadata"]["labels"]):
        labels["ihv.cenic/diagnostic"] = "true"
    return job


def _local_process_script(command: str, workdir: str, guard: str, diagnostics_dir: str) -> str:
    """Stream ODM output to local and shared logs and retain its exit status."""

    exit_path = shlex.quote(workdir + "/local-process.exit")
    local_log = shlex.quote(workdir + "/local-process.log")
    durable_log = shlex.quote(diagnostics_dir + "/local-process.log")
    program, args = native_selection_command("set -euo pipefail\n" + guard + command)
    return (
        "set +e\n"
        + f"mkdir -p -- {shlex.quote(diagnostics_dir)} 2>&1 | tee {local_log}\n"
        + 'setup_statuses=("${PIPESTATUS[@]}")\n'
        + "result=${setup_statuses[0]}\n"
        + 'if [ "$result" -eq 0 ] && [ "${setup_statuses[1]}" -ne 0 ]; then\n'
        + "  result=${setup_statuses[1]}\n"
        + "fi\n"
        + 'if [ "$result" -ne 0 ]; then\n'
        + f"  printf '%s\\n' \"$result\" > {exit_path}\n"
        + "  exit 0\n"
        + "fi\n"
        + shlex.join(program + args)
        + f" 2>&1 | tee -a {local_log} {durable_log}\n"
        + 'statuses=("${PIPESTATUS[@]}")\n'
        + "result=${statuses[0]}\n"
        + 'if [ "$result" -eq 0 ] && [ "${statuses[1]}" -ne 0 ]; then\n'
        + "  result=${statuses[1]}\n"
        + "fi\n"
        + f"printf '%s\\n' \"$result\" > {exit_path}\n"
        + "exit 0\n"
    )


def _memory_gib(quantity: str) -> int:
    """Convert one of the direct-ODM profile memory quantities to GiB."""

    if quantity.endswith("Gi"):
        return int(quantity[:-2])
    if quantity.endswith("Ti"):
        return 1024 * int(quantity[:-2])
    raise ValueError(f"unsupported ODM memory quantity: {quantity}")


def _local_upload_script(command: str, diagnostics_dir: str) -> str:
    """Capture both output channels without hiding upload or log-write failures.

    Use POSIX shell tools available in the rclone image. The command runs in the
    foreground while tee streams to the shared claim and container stdout. Both
    Upload and diagnostic exit codes remain separate. Log or receipt failures
    cannot replace an upload failure or permit a successful container exit.
    """

    directory = shlex.quote(diagnostics_dir)
    return (
        "set -eu\numask 077\n"
        + f"mkdir -p -- {directory} /config/rclone\n"
        + "capture=$(mktemp -d /config/rclone/upload-log.XXXXXX)\n"
        + "trap 'rm -rf -- \"$capture\" || :' EXIT\n"
        + 'mkfifo "$capture/output"\n'
        + f'tee {directory}/local-upload.log < "$capture/output" &\n'
        + "logger=$!\nresult=0\n"
        + f'/bin/sh -c {shlex.quote(command)} > "$capture/output" 2>&1 || result=$?\n'
        + 'log_result=0\nwait "$logger" || log_result=$?\n'
        + "receipt_result=0\n"
        + f"printf '%s\\n' \"$result\" > {directory}/local-upload.exit || receipt_result=$?\n"
        + 'if [ "$log_result" -eq 0 ]; then log_result=$receipt_result; fi\n'
        + "receipt_result=0\n"
        + f"printf '%s\\n' \"$log_result\" > {directory}/local-upload-capture.exit "
        + "|| receipt_result=$?\n"
        + 'if [ "$result" -ne 0 ]; then exit "$result"; fi\n'
        + 'if [ "$log_result" -ne 0 ]; then exit "$log_result"; fi\n'
        + 'exit "$receipt_result"\n'
    )


def _upload_script(workdir: str, output_prefix: str, job_name: str) -> str:
    """Verify outputs below an entry's output prefix or keep a failed processor checkpoint."""

    return _upload_result_script(
        workdir,
        f"s3:ihv-cenic/{odm_output_key(output_prefix)}/",
        f"s3:ihv-cenic/{odm_checkpoint_key(output_prefix, job_name)}/",
    )


def _upload_verification_script(options: str) -> str:
    """Retry rclone's temporary verification status and retain each attempt.

    Rclone check does not run its high-level retry loop. Its exit status 5 marks
    temporary errors. Other statuses must stop without guessing from log text.
    """

    return (
        "verify_upload() (\n"
        "  stage=$1\n  shift\n  attempt=1\n"
        "  while :; do\n"
        "    status=0\n"
        + f'    rclone check "$@" {options} --retries 1 --one-way --download '
        + "|| status=$?\n"
        + "    printf 'upload stage=%s attempt=%s exit=%s\\n' "
        + '"$stage" "$attempt" "$status"\n'
        + '    if [ "$status" -eq 0 ]; then exit 0; fi\n'
        + '    if [ "$status" -ne 5 ] || [ "$attempt" -ge 3 ]; then\n'
        + '      exit "$status"\n'
        + "    fi\n"
        + "    delay=$((15 * attempt))\n"
        + "    printf 'upload stage=%s action=retry delay_seconds=%s\\n' "
        + '"$stage" "$delay"\n'
        + '    sleep "$delay"\n'
        + "    attempt=$((attempt + 1))\n"
        + "  done\n)\n"
    )


def _upload_result_script(workdir: str, output: str, checkpoint: str) -> str:
    """Verify deliverables before bulk transfer and preserve ordinary failures."""

    source = shlex.quote(workdir)
    output = shlex.quote(output)
    checkpoint = shlex.quote(checkpoint)
    options = (
        "--config /config/rclone/rclone.conf --low-level-retries 5 "
        "--contimeout 10s --timeout 60s --log-level INFO --stats 1m --stats-one-line"
    )
    copy_options = options + " --retries 3 --retries-sleep 15s"
    priority_paths = (
        ODM_ORTHOPHOTO_PATH,
        ODM_STATS_PATH,
        "odm_geometry_guard.json",
        panel_factors.FACTORS_NAME,
        SOURCE_SELECTION_REPORT,
        "odm-input-family-review.json",
        "odm-orientation-review.json",
        RTK_SUMMARY_NAME,
        SOURCE_MANIFEST_NAME,
        "local-process.exit",
    )
    priority_args = " ".join(shlex.quote(path) for path in priority_paths)
    priority_list = "/config/rclone/odm-priority-files"
    receipt_name = "odm-priority-artifacts.sha256"
    receipt = shlex.quote(workdir + "/" + receipt_name)
    return (
        rclone_config_script()
        + _upload_verification_script(options)
        + f"result=$(cat {shlex.quote(workdir + '/local-process.exit')})\n"
        + f"destination={output}\n"
        + f'if [ "$result" -ne 0 ]; then destination={checkpoint}; fi\n'
        + 'if [ "$result" -eq 0 ]; then\n'
        + f"  test -s {shlex.quote(workdir + '/' + ODM_ORTHOPHOTO_PATH)}\n"
        + f"  (cd {source}\n"
        + f"    for file in {priority_args}; do\n"
        + '      if [ -f "$file" ]; then printf \'%s\\n\' "$file"; fi\n'
        + f"    done) > {priority_list}\n"
        + f"  (cd {source}\n"
        + '    while IFS= read -r file; do sha256sum "$file"; done\n'
        + f"  ) < {priority_list} > {receipt}\n"
        + f"  printf '%s\\n' {receipt_name} >> {priority_list}\n"
        + f'rclone copy {source} "$destination" {copy_options} '
        + f"--files-from-raw {priority_list}\n"
        + f'verify_upload priority {source} "$destination" '
        + f"--files-from-raw {priority_list}\nfi\n"
        + f'rclone copy {source} "$destination" {copy_options} --exclude "/images/**"\n'
        + f'verify_upload bulk {source} "$destination" --exclude "/images/**"\n'
        + 'if [ "$result" -ne 0 ]; then exit "$result"; fi\n'
        + f"rm -rf {source}\n"
    )


__all__ = [
    "build_local_odm_job",
    "build_local_odm_metadata_job",
    "local_odm_job_name",
    "local_retry_metadata_dir",
]
