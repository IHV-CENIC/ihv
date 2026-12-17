"""Build rclone transfer containers and common map-ingestion Kubernetes Jobs.

Transfer-stage owners supply names, labels, commands, custom resources, workspace volumes, and
scheduling choices. This module owns the shared one-container Job assembly, default
low-resource profile, rclone image, credential reference, configuration volume/mount, and
in-container IHV S3 bootstrap.
"""

from __future__ import annotations

import shlex
from collections.abc import Mapping, Sequence
from typing import Any

from ingestion.kubernetes.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
)


_RCLONE_CONFIG_VOLUME_NAME = "rclone-config"
_RCLONE_CONFIG_MOUNT_PATH = "/config/rclone"
_SOURCE_DOWNLOAD_EXCLUDES = (
    "- derivatives/**",
    "- output/**",
    "- **/output/**",
)
# One transfer line each minute and one at the end, at the default log level. Without these
# options a successful copy prints nothing, so a stopped download leaves no trace of progress.
RCLONE_PROGRESS_OPTIONS = "--stats 1m --stats-one-line --stats-log-level NOTICE"


def rclone_config_volume() -> dict[str, Any]:
    """Return the shared writable volume used for generated rclone configuration."""

    return {"name": _RCLONE_CONFIG_VOLUME_NAME, "emptyDir": {}}


def rclone_config_script() -> str:
    """Return the in-container rclone configuration bootstrap for IHV S3 storage.

    Returns:
        POSIX shell that writes the authenticated path-style rclone configuration expected by
        transfer containers.
    """

    return (
        "set -eu\nmkdir -p /config/rclone\ncat > /config/rclone/rclone.conf <<EOF\n"
        "[s3]\ntype = s3\nprovider = Other\nenv_auth = true\n"
        "region = ${AWS_DEFAULT_REGION:-us-east-1}\nendpoint = ${AWS_S3_ENDPOINT}\n"
        "force_path_style = true\nEOF\n"
    )


def build_rclone_transfer_job(
    *,
    name: str,
    namespace: str,
    labels: Mapping[str, str],
    container: Mapping[str, Any],
    workspace_volume: Mapping[str, Any],
    node_selector: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build one bounded rclone transfer Job around pipeline-owned content.

    Direct ODM and I360 transfer stages keep their names, labels, containers, workspace PVCs,
    and optional node selection. This owner supplies their common single-container Job
    envelope, 12-hour deadline, and generated rclone configuration volume.

    Args:
        name: Bounded Kubernetes Job name selected by the pipeline.
        namespace: Kubernetes namespace that owns the transfer Job.
        labels: Pipeline and stage labels copied to Job and Pod metadata.
        container: Pipeline-specific rclone container definition.
        workspace_volume: Pipeline-specific workspace volume definition.
        node_selector: Optional pipeline-selected Pod node selector.

    Returns:
        Directly applicable ``batch/v1`` Job manifest for one rclone transfer stage.
    """

    return build_kubernetes_job_manifest(
        name=name,
        namespace=namespace,
        labels=labels,
        active_deadline_seconds=43200,
        containers=[container],
        volumes=[workspace_volume, rclone_config_volume()],
        node_selector=node_selector,
    )


def build_rclone_source_download_script(
    *,
    source_prefix: str,
    workdir: str,
    destination_name: str,
    include_patterns: Sequence[str],
    required_file_pattern: str | None = None,
    max_depth: int | None = None,
) -> str:
    """Build the shared filtered source-download and nonempty-result lifecycle.

    Direct ODM and I360 both reset one batch workspace, copy an approved source prefix while
    excluding generated derivative trees, and require at least one downloaded file. Callers
    retain the source-type include patterns and can require a case-insensitive filename
    pattern.

    Args:
        source_prefix: Canonical key prefix below the ``ihv-cenic`` bucket.
        workdir: Batch-isolated workspace to replace before downloading.
        destination_name: Child directory below ``workdir`` that receives source files.
        include_patterns: Ordered rclone patterns admitted after common derivative exclusions.
        required_file_pattern: Optional case-insensitive ``find`` pattern required after copy.
        max_depth: Optional source recursion limit. One selects only root files.

    Returns:
        POSIX shell that resets the workspace, performs the filtered copy with progress lines,
        and fails when the required source file is absent.
    """

    destination = f"{workdir.rstrip('/')}/{destination_name.strip('/')}"
    if max_depth is not None and max_depth < 1:
        raise ValueError("source download max_depth must be positive")
    source = f"s3:ihv-cenic/{source_prefix.strip('/')}/"
    filter_rules = (
        *_SOURCE_DOWNLOAD_EXCLUDES,
        *(f"+ {pattern}" for pattern in include_patterns),
        "- *",
    )
    filter_options = "".join(f" \\\n  --filter {shlex.quote(rule)}" for rule in filter_rules)
    required_name = (
        f" -iname {shlex.quote(required_file_pattern)}"
        if required_file_pattern is not None
        else ""
    )
    return (
        f"rm -rf {shlex.quote(workdir)}\n"
        f"mkdir -p {shlex.quote(destination)}\n"
        f"rclone copy{' --max-depth ' + str(max_depth) if max_depth is not None else ''} "
        f"{shlex.quote(source)} "
        f"{shlex.quote(destination)} \\\n"
        f"  --config /config/rclone/rclone.conf {RCLONE_PROGRESS_OPTIONS}"
        f"{filter_options}\n"
        f'test -n "$(find {shlex.quote(destination)} -type f{required_name} -print -quit)"\n'
    )


def build_rclone_container(
    *,
    name: str,
    script: str,
    volume_mounts: Sequence[Mapping[str, str]],
    resources: Mapping[str, Mapping[str, str]] | None = None,
    bootstrap_config: bool = True,
) -> dict[str, Any]:
    """Build one rclone transfer container with the IHV storage configuration contract.

    Stage owners provide their command and mounts. Publication and upload stages share the
    default low-resource profile; download stages can supply larger reservations. The COG
    upload stage may disable configuration bootstrap because its preceding init container has
    already written the shared rclone configuration volume.

    Args:
        name: Kubernetes container name for the pipeline stage.
        script: POSIX shell command sequence owned by the calling stage.
        volume_mounts: Workspace and data mounts required by the calling stage. The canonical
            rclone configuration mount is appended automatically.
        resources: Optional Kubernetes resource requirements. Defaults to the shared
            low-resource publication and upload profile.
        bootstrap_config: Whether to write the rclone configuration before running ``script``.

    Returns:
        Kubernetes container definition using the standard rclone image and IHV credentials.
    """

    configuration = rclone_config_script() if bootstrap_config else ""
    return {
        "name": name,
        "image": "docker.io/rclone/rclone:1.75.0@sha256:b06aed988cf5967de7c25be5925240983981c757f4ed1ac9d2fa659d51d60548",  # noqa: E501
        "command": ["/bin/sh", "-c"],
        "args": [configuration + script],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": dict(resources)
        if resources is not None
        else kubernetes_job_resources(
            cpu="1",
            memory="2Gi",
            ephemeral_request="2Gi",
            ephemeral_limit="10Gi",
        ),
        "volumeMounts": [
            *volume_mounts,
            {
                "name": _RCLONE_CONFIG_VOLUME_NAME,
                "mountPath": _RCLONE_CONFIG_MOUNT_PATH,
            },
        ],
    }


__all__ = [
    "RCLONE_PROGRESS_OPTIONS",
    "build_rclone_container",
    "build_rclone_source_download_script",
    "build_rclone_transfer_job",
    "rclone_config_script",
    "rclone_config_volume",
]
