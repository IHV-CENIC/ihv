"""Start a rerun at the products stage from the uploaded workspace of an earlier run.

A rerun request with ``reuse_workspace_of`` names a completed entry of the same set. The rerun
takes the pose choices of that entry and runs as stage Jobs on the West claim. Its download Job
fetches the photos, then copies the workspace upload of that entry back from S3 without the
orthophoto, the textures, and the depth maps, and checks the files that the products stage
reads. The batch tick then skips the metadata Job, because the restored workspace holds the
metadata records of the reused run, and starts the stage Jobs at ``products``. So the rerun
keeps the poses and the dense cloud of the reused run, and changes only what the products
stage makes, such as the mesh size.

The NVM files of the texturing and the sparse checksum file give their paths relative to the
workspace. Only ``opensfm/image_list.txt`` and some records of the reused run give its
absolute workspace path, so the restore rewrites that list
(tmp/tasks/map/mesh-size-0101/README.md).
"""

from __future__ import annotations

import shlex
from collections.abc import Mapping, Sequence
from typing import Any

from common.values.text_values import identifier_slug
from ingestion.kubernetes.kubernetes_job_manifest import (
    kubernetes_job_resources,
    volume_mounts,
)
from ingestion.kubernetes.kubernetes_rclone_container import build_rclone_container
from ingestion.odm.direct.metadata_job import ORIENTATION_PREFLIGHT_VERSION
from ingestion.odm.direct.pose_recipe import RECIPE_CHOICE_FIELDS, pose_recipe_mode
from ingestion.odm.direct.processor_stages import PROCESSOR_STAGES, STAGED_WORKSPACE_MODE

REUSE_FIELD = "reuse_workspace_of"
REUSE_URI_FIELD = "reuse_workspace_uri"
# The fields that select the photos of a run. A reuse refuses a set whose fields changed.
_PHOTO_FIELDS = (
    "asset_class",
    "set_prefix",
    "source_inputs",
    "source_image_selection",
    "source_image_scope",
    "file_count",
    "excluded_native_image_names",
)
# The choices that shaped the poses of the reused run. The rerun takes them from that run.
_POSE_FIELDS = ("pose_recipe", "allow_oblique", *RECIPE_CHOICE_FIELDS)
# The products stage makes these folders again, and it does not read the depth maps.
_RESTORE_EXCLUDES = (
    "/images/**",
    "/odm_orthophoto/**",
    "/odm_texturing_25d/**",
    "/opensfm/undistorted/openmvs/depthmaps/**",
)


def reuses_workspace(entry: Mapping[str, Any]) -> bool:
    """Return whether an entry starts at the products stage from an uploaded workspace."""

    return bool(entry.get(REUSE_FIELD))


def first_stage(entry: Mapping[str, Any]) -> str:
    """Return the first stage of a staged entry: ``products`` for a reuse, else ``sparse``."""

    return "products" if reuses_workspace(entry) else PROCESSOR_STAGES[0]


def reused_entry(candidates: Sequence[Any], reuse_id: str) -> Mapping[str, Any]:
    """Return the one manifest entry that a rerun reuses.

    Raises:
        ValueError: If the manifest has no entry or more than one entry ``reuse_id``.
    """

    found = [
        item
        for item in candidates
        if isinstance(item, Mapping) and item.get("dataset_id") == reuse_id
    ]
    if len(found) != 1:
        raise ValueError(f"the manifest needs one entry to reuse: {reuse_id}")
    return found[0]


def with_reused_workspace(
    entry: Mapping[str, Any],
    reused: Mapping[str, Any],
    *,
    overrides: Mapping[str, Any],
    workspace_uri: str,
) -> dict[str, Any]:
    """Return the fields of a new rerun entry that reuses the workspace of a completed run.

    The new entry keeps the photo fields of its set, and takes the pose choices of the reused
    run in place of its own, so the products stage reads the poses that it expects.

    Args:
        entry: Fields of the new rerun: its set in the current folder, its overrides with
            :data:`REUSE_FIELD`, and its ``rerun_of``.
        reused: Entry of the run to reuse, from :func:`reused_entry`.
        overrides: Checked overrides of the request.
        workspace_uri: S3 prefix, as an rclone path, of the workspace upload of the reused run.

    Returns:
        The fields with the pose choices of the reused run, the staged workspace mode, and
        :data:`REUSE_URI_FIELD`.

    Raises:
        ValueError: If the reused entry is not a completed multispectral run of the same set
            with the current metadata preflight, the photo fields of the set changed since
            that run, or the request also sets a pose choice or another workspace mode.
    """

    reuse_id = str(entry[REUSE_FIELD])
    execution = dict(reused.get("execution") or {})
    if execution.get("state") != "completed":
        raise ValueError(f"a reused run must be completed: {reuse_id}")
    if (reused.get("rerun_of") or reused.get("dataset_id")) != entry.get("rerun_of"):
        raise ValueError(f"a reused run must be a run of the same set: {reuse_id}")
    if reused.get("asset_class") != "drone_multispectral":
        raise ValueError("a workspace reuse runs stage Jobs, which need a multispectral set")
    if execution.get("odm_metadata_orientation_version") != ORIENTATION_PREFLIGHT_VERSION:
        raise ValueError(f"the reused run has an older metadata preflight: {reuse_id}")
    changed = [name for name in _PHOTO_FIELDS if entry.get(name) != reused.get(name)]
    if changed:
        raise ValueError(f"the set changed since the reused run: {', '.join(changed)}")
    fixed = sorted(name for name in _POSE_FIELDS if name in overrides)
    if fixed:
        raise ValueError(
            f"a workspace reuse keeps the pose choices of the reused run: {', '.join(fixed)}"
        )
    if overrides.get("workspace_mode", STAGED_WORKSPACE_MODE) != STAGED_WORKSPACE_MODE:
        raise ValueError(f"a workspace reuse runs as {STAGED_WORKSPACE_MODE} stage Jobs")
    fields = {name: value for name, value in entry.items() if name not in _POSE_FIELDS}
    return fields | {
        **{name: reused[name] for name in _POSE_FIELDS if name in reused},
        "workspace_mode": STAGED_WORKSPACE_MODE,
        REUSE_URI_FIELD: workspace_uri,
    }


def restore_container(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Build the container that restores the reused workspace after the photo download.

    It copies the workspace upload into the workspace of the entry, rewrites the old workspace
    path in ``opensfm/image_list.txt``, and checks the inputs of the products stage: the
    filtered point cloud, the texturing NVM with relative image paths, the undistorted photos,
    the photo database, and the sparse checksum file of the pose recipe when it applies.

    Args:
        entry: Rerun entry with :data:`REUSE_FIELD` and :data:`REUSE_URI_FIELD`.

    Returns:
        rclone container that runs after the download init container.
    """

    workdir = f"/workspace/odm-{identifier_slug(str(entry['dataset_id']))}"
    old = f"/workspace/odm-{identifier_slug(str(entry[REUSE_FIELD]))}"
    excludes = " ".join(f"--exclude {shlex.quote(item)}" for item in _RESTORE_EXCLUDES)
    recipe = pose_recipe_mode(entry, require_metadata=True)
    sparse = 'test -f "$W/odm_sparse.sha256"\n' if recipe is not None else ""
    script = (
        "set -eu\n"
        f"W={shlex.quote(workdir)}\n"
        f"OLD={shlex.quote(old)}\n"
        'test -d "$W/images"\n'
        f'rclone copy {shlex.quote(str(entry[REUSE_URI_FIELD]))} "$W/" '
        f"--config /config/rclone/rclone.conf --transfers 16 --checkers 16 "
        f"--stats 10m --stats-one-line {excludes}\n"
        'test -f "$W/images.json"\n'
        'test -f "$W/odm_filterpoints/point_cloud.ply"\n'
        'test -f "$W/opensfm/undistorted/reconstruction.nvm"\n'
        + sparse
        + 'for nvm in "$W"/opensfm/undistorted/*.nvm; do\n'
        '  case "$(sed -n 4p "$nvm")" in\n'
        '    /*) echo "absolute image path in $nvm" >&2; exit 1;;\n'
        "  esac\n"
        "done\n"
        'n=$(find "$W/opensfm/undistorted/images" -type f | wc -l)\n'
        'test "$n" -gt 0\n'
        'sed "s#^$OLD/#$W/#" "$W/opensfm/image_list.txt" > "$W/opensfm/image_list.txt.new"\n'
        'mv "$W/opensfm/image_list.txt.new" "$W/opensfm/image_list.txt"\n'
        'if grep -qF "$OLD/" "$W/opensfm/image_list.txt"; then\n'
        '  echo "image_list.txt keeps the old workspace path" >&2; exit 1\n'
        "fi\n"
        'echo "restored from $OLD: $n undistorted images,'
        ' $(find "$W/images" -type f | wc -l) source images"\n'
    )
    return build_rclone_container(
        name="restore",
        script=script,
        volume_mounts=volume_mounts("workspace", "/workspace"),
        resources=kubernetes_job_resources(
            cpu="1", memory="2Gi", ephemeral_request="1Gi", ephemeral_limit="4Gi"
        ),
    )


__all__ = [
    "REUSE_FIELD",
    "REUSE_URI_FIELD",
    "first_stage",
    "restore_container",
    "reused_entry",
    "reuses_workspace",
    "with_reused_workspace",
]
