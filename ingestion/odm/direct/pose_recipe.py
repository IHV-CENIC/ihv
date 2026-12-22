"""Render the pose recipe of a direct-ODM processor: heading check, offset, and gate.

Multispectral sets on the prepared-metadata path first run the opensfm stage with the
production options, incremental SfM without a prior. ``pose_gate.py --heading-check`` of the
``ihv-odm`` image then measures that reconstruction against the DJI tags. A nadir set, or any
set whose approved entry sets ``pose_recipe: on``, takes the recipe of the catalog pose
trials: the measured heading offset in ``images.json``, a triangulation pass that holds each
camera to its corrected tag rotation, and the pose gate. A set whose heading is not a
straightforward correction stops with a review failure before any change. So does a set whose
``images.json`` came from the stock ODM image, which stores the flight yaw. Every path then
checks that the dense stages leave the sparse reconstruction unchanged.

``pose_recipe: off`` keeps the script of the incremental path, as before the recipe. The
limits and the evidence are in ``tmp/tasks/map/odm-production-port-1222/README.md``.
"""

from __future__ import annotations

import shlex
from collections.abc import Mapping
from typing import Any

POSE_RECIPE_MODES = ("auto", "on", "off")
# The array that holds --sfm-algorithm triangulation once the recipe applies.
SFM_OPTIONS = '"${ODM_SFM[@]}"'
OPENSFM_CONFIG = (
    "triangulation_min_ray_angle: 3.0",
    "triangulation_threshold: 0.06",
    "ihv_rotation_prior_sd_degrees: 2",
)
SPARSE_FILES = ("opensfm/reconstruction.json", "opensfm/reconstruction.topocentric.json")
SCRIPTS = "/opt/ihv-odm"
GATE_FAILED_EXIT = 90
REVIEW_EXIT = 91
SPARSE_CHANGED_EXIT = 92


def pose_recipe_mode(entry: Mapping[str, Any], *, require_metadata: bool) -> str | None:
    """Return the pose recipe mode of an approved entry, or None where it does not apply.

    Args:
        entry: Approved direct-ODM dataset entry with an optional ``pose_recipe`` field.
        require_metadata: Whether the processor runs on prepared ODM metadata.

    Returns:
        ``auto`` (the default) or ``on`` for a multispectral set on prepared metadata, else
        None. ``off`` also returns None, and so does an orthophoto recovery entry, which reuses
        its earlier reconstruction.

    Raises:
        ValueError: If the field holds another value, or asks for the recipe on a set where it
            does not apply.
    """
    mode = entry.get("pose_recipe", "auto")
    if mode not in POSE_RECIPE_MODES:
        raise ValueError(f"pose_recipe must be one of {POSE_RECIPE_MODES}: {mode!r}")
    applies = (
        require_metadata
        and entry.get("asset_class") == "drone_multispectral"
        and entry.get("odm_orthophoto_strategy") is None
    )
    if mode == "on" and not applies:
        raise ValueError(
            "pose_recipe on needs a multispectral set with prepared ODM metadata"
            " and no orthophoto recovery strategy"
        )
    return mode if applies and mode != "off" else None


def sparse_steps(command: str, workdir: str, mode: str) -> str:
    """Return the sparse steps that run before the dense stages.

    Args:
        command: ODM command of the processor, with :data:`SFM_OPTIONS` in its options.
        workdir: ODM project folder.
        mode: ``auto`` or ``on`` from :func:`pose_recipe_mode`.

    Returns:
        Bash lines that leave the chosen sparse reconstruction and record its checksum.
    """
    if SFM_OPTIONS not in command:
        raise ValueError("the ODM command has no slot for the SfM options of the recipe")
    if mode not in {"auto", "on"}:
        raise ValueError(f"pose recipe steps need mode auto or on: {mode!r}")
    w = shlex.quote(workdir)
    check = shlex.quote(f"{workdir}/odm_heading_check.json")
    gate = shlex.quote(f"{workdir}/odm_pose_gate.json")
    images = shlex.quote(f"{workdir}/images.json")
    tags = shlex.quote(f"{workdir}/images.tags.json")
    config = "\\n".join(OPENSFM_CONFIG)
    sparse = " ".join(SPARSE_FILES)
    return (
        "# An earlier attempt may have turned the headings. The check reads the tags.\n"
        f"if [ -f {tags} ]; then mv -- {tags} {images}; fi\n"
        "ODM_SFM=()\n"
        f"{command} --end-with opensfm\n"
        f"python3 {SCRIPTS}/pose_gate.py --heading-check {w} {check}\n"
        f"recipe=$(python3 - {check} {mode} <<'PY_ODM_POSE_RECIPE'\n"
        "import json\n"
        "import sys\n"
        "\n"
        "check = json.load(open(sys.argv[1]))\n"
        'if sys.argv[2] == "on" or check["nadir"]:\n'
        '    print(repr(float(check["offset"])) if check["straightforward"] else "review")\n'
        "else:\n"
        '    print("off")\n'
        "PY_ODM_POSE_RECIPE\n"
        ")\n"
        'if [ "$recipe" = review ]; then\n'
        f'  echo "heading check needs review: {workdir}/odm_heading_check.json" >&2\n'
        f"  exit {REVIEW_EXIT}\n"
        "fi\n"
        'if [ "$recipe" != off ]; then\n'
        f'  python3 {SCRIPTS}/heading_offset.py {images} "$recipe"\n'
        "  ODM_SFM=(--sfm-algorithm triangulation)\n"
        f"  IHV_OPENSFM_CONFIG=$'{config}' {command} --rerun-from opensfm --end-with opensfm\n"
        f"  python3 {SCRIPTS}/pose_gate.py {w} {gate}\n"
        "  if ! python3 -c 'import json, sys; "
        'sys.exit(0 if json.load(open(sys.argv[1]))["gate_pass"] else 1)\''
        f" {gate}; then\n"
        f'    echo "pose gate failed: {workdir}/odm_pose_gate.json" >&2\n'
        f"    exit {GATE_FAILED_EXIT}\n"
        "  fi\n"
        "fi\n"
        f"(cd {w} && sha256sum -- {sparse} > odm_sparse.sha256)\n"
    )


def sparse_unchanged(workdir: str) -> str:
    """Return the bash lines that fail the Job if the dense stages rewrote the sparse files."""
    w = shlex.quote(workdir)
    return (
        f"if ! (cd {w} && sha256sum --check --quiet odm_sparse.sha256); then\n"
        '  echo "ODM rewrote the sparse reconstruction" >&2\n'
        f"  exit {SPARSE_CHANGED_EXIT}\n"
        "fi\n"
    )


__all__ = [
    "OPENSFM_CONFIG",
    "POSE_RECIPE_MODES",
    "SFM_OPTIONS",
    "pose_recipe_mode",
    "sparse_steps",
    "sparse_unchanged",
]
