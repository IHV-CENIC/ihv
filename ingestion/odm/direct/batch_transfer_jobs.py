"""Render direct-ODM source-download and workspace-publication transfer Jobs.

One stage-parameterized owner selects the two low-resource rclone stages while retaining their
distinct containers, labels, and resource policy. The high-resource processor remains separate;
the shared namespace and scratch PVC belong to
:mod:`ingestion.odm.direct.batch_job_support`.
"""

# ruff: noqa: E501

from __future__ import annotations

import base64
import gzip
import json
import shlex
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

from common.values.text_values import identifier_slug as _identifier_slug
from ingestion.kubernetes.kubernetes_job_identity import (
    bounded_kubernetes_job_name,
    kubernetes_stage_labels,
)
from ingestion.kubernetes.kubernetes_job_manifest import (
    kubernetes_job_resources,
    volume_mounts,
)
from ingestion.kubernetes.kubernetes_rclone_container import (
    RCLONE_PROGRESS_OPTIONS,
    build_rclone_container,
    build_rclone_source_download_script,
    build_rclone_transfer_job,
    rclone_config_script,
)
from ingestion.odm.direct.batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_scratch_workspace_volume,
    place_direct_odm_job,
)
from ingestion.odm.direct.batch_profiles import (
    direct_odm_resource_profile,
)
from ingestion.odm.direct.source_selection import (
    M3M_SPECTRAL_SOURCE_PATTERNS,
    selected_source_inventory,
)
from ingestion.odm.direct.entry_outputs import entry_output_prefix
from ingestion.storage.media_storage_paths import odm_output_key

from ingestion.odm.direct import download_cache as _download_cache
from ingestion.odm.direct.workspace_reuse import restore_container, reuses_workspace

_DIRECT_ODM_SOURCE_PATTERNS = (
    "*.jpg",
    "*.jpeg",
    "*.JPG",
    "*.JPEG",
    "*.tiff",
    "*.tif",
    "*.TIFF",
    "*.TIF",
)
_M3M_RGB_SOURCE_PATTERNS = ("*_D_*.jpg", "*_D_*.JPG", "*_D_*.jpeg", "*_D_*.JPEG")
_DirectOdmTransferStage = Literal["source-download", "workspace-upload"]
_CACHE_INIT_IMAGE = "python:3.15.3-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a"  # noqa: E501
_DIRECT_ODM_TRANSFER_JOB_PREFIXES: dict[_DirectOdmTransferStage, str] = {
    "source-download": "map-download",
    "workspace-upload": "map-upload",
}


def direct_odm_transfer_job_name(
    dataset_id: str,
    *,
    stage: _DirectOdmTransferStage,
) -> str:
    """Return the bounded name for one direct-ODM transfer stage.

    Args:
        dataset_id: Stable direct-ODM dataset identifier.
        stage: Source-download or workspace-upload stage.

    Returns:
        Deterministic Kubernetes Job name no longer than 63 characters.

    Raises:
        ValueError: If ``stage`` is not a supported direct-ODM transfer stage.
    """

    try:
        prefix = _DIRECT_ODM_TRANSFER_JOB_PREFIXES[stage]
    except KeyError as error:
        raise ValueError(f"unsupported direct-ODM transfer stage: {stage}") from error
    return bounded_kubernetes_job_name(prefix, dataset_id)


def build_direct_odm_transfer_job(
    entry: Mapping[str, Any],
    *,
    stage: _DirectOdmTransferStage,
    batch_id: str,
) -> dict[str, Any]:
    """Build one direct-ODM source-download or workspace-upload Job.

    The download Job of an entry that reuses an uploaded workspace downloads the photos in an
    init container, then restores that workspace
    (:func:`~ingestion.odm.direct.workspace_reuse.restore_container`).

    Args:
        entry: Approved direct-ODM dataset entry.
        stage: Source-download or workspace-upload stage to render.
        batch_id: Durable ID of the manifest batch that owns the Job.

    Returns:
        Kubernetes Job manifest for source transfer or workspace publication.

    Raises:
        ValueError: If ``stage`` is not supported, or source exclusions use another scope.
    """

    dataset_id = str(entry["dataset_id"])
    job_id = f"odm-{_identifier_slug(dataset_id)}"
    name = direct_odm_transfer_job_name(dataset_id, stage=stage)
    resource_profile = None
    if stage == "source-download":
        selected = selected_source_inventory(entry)
        selection = entry.get("source_image_selection")
        if selection not in (None, "", "m3m_four_band", "m3m_rgb"):
            raise ValueError(f"unsupported ODM source image selection: {selection}")
        if selection == "m3m_four_band" and entry.get("asset_class") != "drone_multispectral":
            raise ValueError("M3M four-band selection requires drone_multispectral")
        scope = entry.get("source_image_scope")
        source_patterns: tuple[str, ...]
        if selection == "m3m_rgb":
            if entry.get("asset_class") != "drone_rgb_image":
                raise ValueError("M3M RGB selection requires drone_rgb_image")
            if scope != "root_native_only":
                raise ValueError("M3M RGB selection requires root_native_only download scope")
            if entry.get("excluded_native_image_names"):
                raise ValueError("M3M RGB selection cannot exclude native images")
            source_patterns = _M3M_RGB_SOURCE_PATTERNS
        elif selection == "m3m_four_band":
            source_patterns = M3M_SPECTRAL_SOURCE_PATTERNS
        else:
            source_patterns = _DIRECT_ODM_SOURCE_PATTERNS
        if selection in ("m3m_four_band", "m3m_rgb"):
            selected_count = entry.get("processing_file_count")
            if (
                not isinstance(selected_count, int)
                or isinstance(selected_count, bool)
                or selected_count <= 0
            ):
                label = "M3M RGB" if selection == "m3m_rgb" else "M3M four-band"
                raise ValueError(f"{label} selection requires processing_file_count")
        if entry.get("excluded_native_image_names") and scope != "root_native_only":
            raise ValueError("Excluded native images require root_native_only download scope")
        if scope not in (None, "", "recursive", "root_native_only"):
            raise ValueError(f"unsupported ODM source image scope: {scope}")
        max_depth = 1 if scope == "root_native_only" else None
        profile = direct_odm_resource_profile(entry)
        resource_profile = profile.name
        container = _download_container(
            str(entry["set_prefix"]).strip("/"),
            f"/workspace/{job_id}",
            include_patterns=source_patterns,
            max_depth=max_depth,
        )
        if entry.get("source_inputs"):
            container["args"][0] = _group_download_script(
                entry,
                f"/workspace/{job_id}",
                include_patterns=source_patterns,
                max_depth=max_depth,
            )
        if max_depth == 1:
            script = container["args"][0]
            for image_name in entry.get("excluded_native_image_names", []):
                if (
                    not isinstance(image_name, str)
                    or not image_name
                    or "/" in image_name
                    or "\\" in image_name
                    or not image_name.lower().endswith((".jpg", ".jpeg", ".tif", ".tiff"))
                ):
                    raise ValueError("Excluded native images must be image basenames")
                image_path = shlex.quote(f"/workspace/{job_id}/images/{image_name}")
                script += f"test -f {image_path}\nrm -- {image_path}\n"
            script += (
                f'test "$(find /workspace/{job_id}/images -type f | wc -l)" '
                f"-eq {int(entry['processing_file_count'] if selection in ('m3m_four_band', 'm3m_rgb') else entry['file_count'])}\n"
            )
            container["args"][0] = script
        elif selection == "m3m_four_band":
            container["args"][0] += (
                f'test "$(find /workspace/{job_id}/images -type f | wc -l)" '
                f"-eq {selected_count}\n"
            )
    else:
        container = _workspace_upload_container(
            direct_odm_workspace_output(entry), f"/workspace/{job_id}"
        )
    job = build_rclone_transfer_job(
        name=name,
        namespace=DIRECT_ODM_JOB_NAMESPACE,
        labels=kubernetes_stage_labels(
            "map-direct-odm-batch",
            batch_id,
            dataset_id,
            stage,
            resource_profile=resource_profile,
        ),
        container=container,
        workspace_volume=direct_odm_scratch_workspace_volume(),
    )
    if stage == "source-download":
        pod = job["spec"]["template"]["spec"]
        pod["automountServiceAccountToken"] = False
        if selected is not None:
            members = {member["source"]: i for i, member in enumerate(entry["source_inputs"])}
            mapping = {
                Path(row["key"]).name: members[row["source_id"]] for row in selected.images
            }
            if len(mapping) != len(selected.images):
                raise ValueError("Selected download image names must be unique")
            payload = base64.b64encode(
                gzip.compress(json.dumps(mapping, sort_keys=True).encode(), mtime=0)
            ).decode()
            if len(payload) > 1024 * 1024:
                raise ValueError("The selected cache mapping exceeds the payload bound")
            pod["initContainers"] = [
                {
                    "name": "normalize-selected-cache",
                    "image": _CACHE_INIT_IMAGE,
                    "command": ["python", "-c", Path(_download_cache.__file__).read_text()],
                    "args": [f"/cache/{job_id}", f"/cache/.download-cache-recovery/{job_id}"]
                    + [payload[i : i + 60000] for i in range(0, len(payload), 60000)],
                    "env": [
                        {
                            "name": "POD_UID",
                            "valueFrom": {"fieldRef": {"fieldPath": "metadata.uid"}},
                        }
                    ],
                    "resources": _source_download_resources(),
                    "volumeMounts": volume_mounts("workspace", "/cache"),
                }
            ]
        if reuses_workspace(entry):
            # The photos download first, then the workspace of the reused run comes back.
            pod["initContainers"] = [*pod.get("initContainers", []), *pod["containers"]]
            pod["containers"] = [restore_container(entry)]
    return place_direct_odm_job(job)


def _same_day_m3m_folder(prefix: str, date: str) -> bool:
    """Return whether a prefix without edge slashes is a same-day M3M capture folder."""
    sorted_source = prefix.startswith("IHV/SORTED/") and f"/{date}/m3m/" in prefix
    raw_source = prefix.startswith("IHV_UPLOAD/_unsorted/M3M/DJI_" + date.replace("-", ""))
    return (
        (sorted_source or raw_source)
        and ".." not in prefix.split("/")
        and "/derivatives/" not in prefix
    )


def _selected_folders(
    images: tuple[dict[str, Any], ...],
    member: Mapping[str, Any],
    prefix: str,
    date: str,
    locations: Mapping[str, Any],
) -> dict[str, list[str]]:
    """Group a member's selected image names by the folder that holds each image now.

    ``locations`` maps a first-seen key to its current key after a verified move or split.
    A current key must keep the image name, the capture folder name, and the capture date.
    """
    folders: dict[str, list[str]] = {}
    for row in images:
        if row["source_id"] != member["source"]:
            continue
        name = row["key"].removeprefix(prefix + "/")
        folder = prefix
        if row["key"] in locations:
            current = str(locations[row["key"]])
            folder = current.removesuffix("/" + name)
            if (
                folder == current
                or folder.rsplit("/", 1)[-1] != prefix.rsplit("/", 1)[-1]
                or not _same_day_m3m_folder(folder, date)
            ):
                raise ValueError(
                    "A relocated image must keep its name in a same-day folder of its capture"
                )
        folders.setdefault(folder, []).append(name)
    return folders


def _group_download_script(
    entry: Mapping[str, Any],
    workdir: str,
    *,
    include_patterns: tuple[str, ...] = _DIRECT_ODM_SOURCE_PATTERNS,
    max_depth: int | None = None,
) -> str:
    """Download same-day group members without overwriting colliding image names.

    Args:
        entry: Approved group with source prefixes and capture dates. An optional
            ``source_locations`` maps first-seen keys of relocated images to current keys.
        workdir: Isolated group workspace on the scratch volume.
        max_depth: Optional source recursion limit for each group member.

    Returns:
        Shell script that preserves member downloads and flattens unique image names.

    Raises:
        ValueError: If a member has a different date or an unsafe source prefix, or if a
            relocated image is not in a same-day folder of its capture.
    """

    date = str(entry["path_metadata"]["capture_date"])
    selected = selected_source_inventory(entry)
    script = (
        rclone_config_script()
        + (f"rm -rf {shlex.quote(workdir)}\n" if selected is None else "")
        + f"mkdir -p {shlex.quote(workdir + '/images')}\n"
    )
    for index, member in enumerate(entry["source_inputs"]):
        prefix = str(member["set_prefix"]).strip("/")
        if member.get("capture_date") != date or not _same_day_m3m_folder(prefix, date):
            raise ValueError("ODM group members must be same-day M3M sources")
        member_dir = f"{workdir}/member-{index}"
        if selected is None:
            script += build_rclone_source_download_script(
                source_prefix=prefix,
                workdir=member_dir,
                destination_name="images",
                include_patterns=include_patterns,
                max_depth=max_depth,
            )
        else:
            folders = _selected_folders(
                selected.images, member, prefix, date, entry.get("source_locations") or {}
            )
            destination = shlex.quote(member_dir + "/images")
            script += f"mkdir -p {destination}\n"
            for number, folder in enumerate(sorted(folders)):
                encoded = base64.b64encode(
                    gzip.compress(("\n".join(folders[folder]) + "\n").encode(), mtime=0)
                ).decode()
                suffix = f"-{number}" if number else ""
                file_list = shlex.quote(f"{member_dir}/selected-images{suffix}.txt")
                script += (
                    f"printf '%s' {shlex.quote(encoded)} | base64 -d | gzip -d > {file_list}\n"
                    f"rclone copy {shlex.quote('s3:ihv-cenic/' + folder + '/')} {destination} "
                    f"--files-from-raw {file_list} --config /config/rclone/rclone.conf "
                    f"{RCLONE_PROGRESS_OPTIONS}\n"
                )
        script += (
            f"find {shlex.quote(member_dir + '/images')} -type f -exec sh -c '"
            'for source do target="$1/$(basename "$source")"; '
            'if [ "$source" = "$1" ]; then continue; fi; '
            'test ! -e "$target" || exit 1; mv "$source" "$target" || exit 1; '
            "done' sh " + shlex.quote(workdir + "/images") + " {} +\n"
        )
        script += f"rm -rf {shlex.quote(member_dir)}\n"
    return script


def _download_container(
    source_prefix: str,
    workdir: str,
    *,
    include_patterns: tuple[str, ...] = _DIRECT_ODM_SOURCE_PATTERNS,
    max_depth: int | None = None,
) -> dict[str, Any]:
    """Build the rclone container that copies supported source imagery.

    Args:
        source_prefix: Canonical S3 prefix containing the approved source set.
        workdir: Batch-isolated CephFS workspace for downloaded imagery.
        max_depth: Optional source recursion limit.

    Returns:
        Low-resource rclone container with image-only filters and a nonempty-source guard.
    """

    return build_rclone_container(
        name="download",
        script=build_rclone_source_download_script(
            source_prefix=source_prefix,
            workdir=workdir,
            destination_name="images",
            include_patterns=include_patterns,
            max_depth=max_depth,
        ),
        resources=_source_download_resources(),
        volume_mounts=volume_mounts("workspace", "/workspace"),
    )


def _source_download_resources() -> dict[str, dict[str, str]]:
    """Reserve measured transfer resources independently of processor size."""
    return kubernetes_job_resources(
        cpu="250m", memory="1Gi", ephemeral_request="128Mi", ephemeral_limit="128Mi"
    )


def direct_odm_workspace_output(entry: Mapping[str, Any]) -> str:
    """Return the S3 prefix, as an rclone path, that the workspace upload of an entry fills.

    The prefix comes from :func:`entry_output_prefix`, so a rerun entry uploads to its own run
    folder. The workspace cleanup checks the same prefix before it removes the folder.
    """

    return f"s3:ihv-cenic/{odm_output_key(entry_output_prefix(entry))}/"


def _workspace_upload_container(output: str, workdir: str) -> dict[str, Any]:
    """Build the rclone container that copies a completed workspace and keeps it.

    The folder stays on the claim, so a run whose publication fails can resume there. The
    workspace cleanup of :mod:`ingestion.odm.direct.workspace_cleanup` removes it after the
    entry is complete.

    Args:
        output: S3 prefix from :func:`direct_odm_workspace_output`.
        workdir: Completed CephFS workspace to copy.

    Returns:
        Low-resource rclone container that copies every file except the source images.
    """

    return build_rclone_container(
        name="upload",
        script=(
            f"test -d '{workdir}'\n"
            + f"rclone copy '{workdir}' '{output}' \\\n  --config /config/rclone/rclone.conf \\\n  --exclude '/images/**'\n"
        ),
        volume_mounts=volume_mounts("workspace", "/workspace"),
    )


__all__ = [
    "build_direct_odm_transfer_job",
    "direct_odm_transfer_job_name",
    "direct_odm_workspace_output",
]
