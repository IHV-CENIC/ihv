"""Build the ordinary processor script embedded in direct-ODM Kubernetes Jobs.

The direct processor-Job owner supplies entry metadata and resource reservations. This module
owns the standard full-workspace ODM invocation and dispatches explicitly selected orthophoto
recovery strategies to :mod:`ingestion.odm.direct.orthophoto_recovery`. On prepared metadata,
the standard script leaves the home shots out of the verified photo list after the source
checks, with the step of :mod:`ingestion.odm.direct.home_shot_step`. A multispectral script
then measures our panel in those home shots and gives each photo the reflectance factor of its
flight, with the step of :mod:`ingestion.odm.direct.reflectance_step`. This module also owns
the script of each stage Job of a staged processor, which runs one part of the same
invocation.
"""

# ruff: noqa: E501

from __future__ import annotations

import shlex
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ingestion.odm.direct import (
    home_shot_step,
    orthophoto_recovery,
    pose_recipe,
    reflectance_step,
)
from ingestion.odm.direct.batch_profiles import DirectOdmResourceProfile
from ingestion.odm.direct.gdal_preflight import gdal_tool_preflight
from ingestion.odm.direct.processor_stages import checked_stage
from ingestion.odm.image.patch_odm import OPENMVS_PHASE
from ingestion.odm.direct.source_selection import (
    selection_preflight_script,
    verify_selection_report_script,
)


def build_process_script(
    entry: Mapping[str, Any],
    *,
    job_id: str,
    workdir: str,
    odm_options: str,
    profile: DirectOdmResourceProfile,
    require_metadata: bool = False,
) -> str:
    """Build the processor command for one approved direct-ODM entry.

    With ``require_metadata``, the standard script first restores the photo list of an earlier
    attempt, checks the sources, and then leaves the home shots out before ODM runs.

    Args:
        entry: Approved manifest entry, including an optional orthophoto-recovery strategy.
        job_id: Stable ODM project name under the shared workspace.
        workdir: Absolute shared-workspace path for the project.
        odm_options: Source-class-specific ODM command options.
        profile: CPU, memory, and GDAL-cache limits for this source inventory.

    Returns:
        Bash script run by the CPU-only ODM container.

    Raises:
        ValueError: If the selected orthophoto strategy or its measured settings are invalid.
    """

    selection_guard = _selection_guard(entry, workdir, require_metadata=require_metadata)
    from ingestion.odm.direct.metadata_job import oblique_allowed

    recipe = pose_recipe.pose_recipe_mode(entry, require_metadata=require_metadata)
    if entry.get("odm_orthophoto_strategy") is None:
        restore = home_shot_step.restore_script(workdir) if require_metadata else ""
        return (
            restore
            + selection_guard
            + _standard_process_script(
                job_id,
                workdir,
                odm_options,
                profile,
                asset_class=str(entry["asset_class"]),
                require_metadata=require_metadata,
                recipe=recipe,
                heading_offset=pose_recipe.heading_offset_of(entry),
                allow_oblique=oblique_allowed(entry),
                home_shots=(
                    home_shot_step.exclusion_script(entry, workdir) if require_metadata else ""
                ),
                reflectance=reflectance_step.reflectance_applies(
                    entry, require_metadata=require_metadata
                ),
            )
        )
    return selection_guard + orthophoto_recovery.build_recovery_process_script(
        entry,
        workdir=workdir,
        profile=profile,
    )


def _standard_process_script(
    job_id: str,
    workdir: str,
    odm_options: str,
    profile: DirectOdmResourceProfile,
    *,
    asset_class: str,
    require_metadata: bool,
    recipe: str | None = None,
    heading_offset: float | None = None,
    allow_oblique: bool = False,
    home_shots: str = "",
    reflectance: bool = False,
) -> str:
    """Build the normal full-workspace ODM invocation.

    Args:
        job_id: Stable ODM project name under the shared workspace.
        workdir: Absolute shared-workspace path containing the source images.
        odm_options: Source-class-specific ODM command options.
        profile: CPU and GDAL-cache limits for the processor.
        recipe: Pose recipe mode, ``auto`` or ``on``, or None for the incremental path.
        heading_offset: Heading offset of the entry, or None to measure it.
        allow_oblique: Whether the reviewed entry admits photos more than 10 degrees off nadir.
        home_shots: Bash step that leaves the home shots out of the verified photo list.
        reflectance: Whether ODM gives each photo the panel factor of its flight.

    Returns:
        Bash script that preflights GDAL, patches bounded upstream behavior, and runs ODM.
    """

    command = _odm_command(job_id, odm_options, profile, recipe)
    guarded_process = command + "\n"
    if require_metadata:
        guarded_process = (
            command
            + " --end-with odm_filterpoints\n"
            + _geometry_guard(workdir)
            + command
            + " --rerun-from odm_meshing\n"
        )
        if recipe is not None:
            guarded_process = (
                pose_recipe.sparse_steps(
                    command, workdir, recipe, heading_offset=heading_offset
                )
                + guarded_process
                + pose_recipe.sparse_unchanged(workdir)
            )
    if reflectance:
        guarded_process = (
            reflectance_step.factor_script(workdir)
            + guarded_process
            + reflectance_step.stamp_check(workdir)
        )
    return (
        _processor_prelude(
            workdir,
            asset_class=asset_class,
            require_metadata=require_metadata,
            allow_oblique=allow_oblique,
            home_shots=home_shots,
        )
        + guarded_process
    )


def build_stage_process_script(
    entry: Mapping[str, Any],
    *,
    stage: str,
    job_id: str,
    workdir: str,
    odm_options: str,
    profile: DirectOdmResourceProfile,
) -> str:
    """Build the script of one stage Job of a staged processor.

    Each stage Job starts a new container on the shared workspace, so it repeats what the
    full script runs before ODM: it restores the photo list of an earlier attempt, checks the
    sources, leaves the home shots out again, and edits ODM. The home-shot rule gives the same
    photo list each time. Then the Job runs its part of the ODM invocation. A staged processor
    always uses prepared metadata, so a multispectral Job also takes the reflectance step.

    With the pose recipe, the source checks need the photo list from before the heading turn
    of the sparse stage. So each Job first puts that list back, and a later Job gives ODM the
    turned list again after the home-shot step, as the full script does.

    Args:
        entry: Approved manifest entry without an orthophoto-recovery strategy.
        stage: ``sparse``, ``depthmaps``, ``dense``, or ``products``.
        job_id: Stable ODM project name under the shared workspace.
        workdir: Absolute shared-workspace path for the project.
        odm_options: Source-class-specific ODM command options.
        profile: CPU and GDAL-cache limits of this stage Job.

    Returns:
        Bash script run by the CPU-only ODM container of the stage Job.

    Raises:
        ValueError: If the entry has an orthophoto-recovery strategy, the stage is unknown, or
            the source selection or pose recipe of the entry is invalid.
    """

    from ingestion.odm.direct.metadata_job import oblique_allowed

    if entry.get("odm_orthophoto_strategy") is not None:
        raise ValueError("a staged processor cannot run an orthophoto recovery strategy")
    recipe = pose_recipe.pose_recipe_mode(entry, require_metadata=True)
    command = _odm_command(job_id, odm_options, profile, recipe)
    steps = stage_odm_steps(
        stage,
        command,
        workdir,
        recipe,
        heading_offset=pose_recipe.heading_offset_of(entry),
        reflectance=reflectance_step.reflectance_applies(entry, require_metadata=True),
    )
    later = stage != "sparse"
    tags, turned = "", ""
    if recipe is not None:
        tags = pose_recipe.restore_tag_database(workdir, keep_turned=later)
        turned = pose_recipe.restore_turned_headings(workdir) if later else ""
    return (
        "set -euo pipefail\n"
        + tags
        + home_shot_step.restore_script(workdir)
        + _selection_guard(entry, workdir, require_metadata=True)
        + _processor_prelude(
            workdir,
            asset_class=str(entry["asset_class"]),
            require_metadata=True,
            allow_oblique=oblique_allowed(entry),
            home_shots=home_shot_step.exclusion_script(entry, workdir),
        )
        + turned
        + steps
    )


# The stage Jobs that split the depth maps from their fusion need the edit of the ihv-odm
# image. An older image would run the whole openmvs stage in the depthmaps Job.
_OPENMVS_PHASE_CHECK = (
    f"grep -q {OPENMVS_PHASE} /code/stages/openmvs.py || "
    f'{{ echo "the ODM image has no {OPENMVS_PHASE} edit" >&2; exit 1; }}\n'
)


def stage_odm_steps(
    stage: str,
    command: str,
    workdir: str,
    recipe: str | None,
    *,
    heading_offset: float | None = None,
    reflectance: bool = False,
) -> str:
    """Return the ODM steps of one processor stage, the part after the shared checks.

    ``sparse`` ends with the opensfm stage, after the pose recipe when it applies.
    ``depthmaps`` resumes ODM up to the openmvs stage with ``IHV_OPENMVS_PHASE=depthmaps``,
    which estimates the depth maps and stops before their fusion. ``dense`` resumes ODM with
    ``IHV_OPENMVS_PHASE=fusion`` up to odm_filterpoints and runs the geometry guard.
    ``products`` reruns ODM from odm_meshing. ``depthmaps`` and ``dense`` first check that the
    ODM image has the phase edit. With the pose recipe, the later stages restore the SfM
    choice of the sparse stage and check that the sparse reconstruction is unchanged.

    The opensfm stage of ODM undistorts the photos, so with the reflectance step the sparse
    stage writes the factor file before ODM and checks the stamp after it. Each later stage
    reads the undistorted images, so it checks the factor file and the stamp before ODM.

    Args:
        stage: ``sparse``, ``depthmaps``, ``dense``, or ``products``.
        command: ODM command of the processor, from the same options in every stage.
        workdir: ODM project folder.
        recipe: Pose recipe mode, ``auto`` or ``on``, or None for the incremental path.
        heading_offset: Heading offset of the entry for the sparse steps, or None to measure it.
        reflectance: Whether ODM gives each photo the panel factor of its flight.

    Returns:
        Bash lines of the stage.

    Raises:
        ValueError: If the stage is unknown.
    """

    stage = checked_stage(stage)
    if stage == "sparse":
        steps = (
            command + " --end-with opensfm\n"
            if recipe is None
            else pose_recipe.sparse_steps(
                command, workdir, recipe, heading_offset=heading_offset
            )
        )
        if not reflectance:
            return steps
        return (
            reflectance_step.factor_script(workdir)
            + steps
            + reflectance_step.stamp_check(workdir)
        )
    restore = (reflectance_step.reuse_script(workdir) if reflectance else "") + (
        pose_recipe.restore_sfm_choice(workdir) if recipe is not None else ""
    )
    check = pose_recipe.sparse_unchanged(workdir) if recipe is not None else ""
    if stage == "depthmaps":
        return (
            _OPENMVS_PHASE_CHECK
            + restore
            + f"{OPENMVS_PHASE}=depthmaps {command} --end-with openmvs\n"
            + check
        )
    if stage == "dense":
        return (
            _OPENMVS_PHASE_CHECK
            + restore
            + f"{OPENMVS_PHASE}=fusion {command} --end-with odm_filterpoints\n"
            + _geometry_guard(workdir)
            + check
        )
    return restore + command + " --rerun-from odm_meshing\n" + check


def _selection_guard(entry: Mapping[str, Any], workdir: str, *, require_metadata: bool) -> str:
    """Return the source-selection checks that run before a processor script, or nothing.

    Raises:
        ValueError: If the entry selects image families without the metadata preflight.
    """

    guard = verify_selection_report_script(entry, workdir)
    if guard and not require_metadata:
        raise ValueError("Selected image families require completed native metadata preflight")
    guard += selection_preflight_script(entry, workdir)
    return "set -euo pipefail\n" + guard if guard else ""


def _odm_command(
    job_id: str, odm_options: str, profile: DirectOdmResourceProfile, recipe: str | None
) -> str:
    """Return the ODM command line of a processor, with the SfM slot when the recipe applies."""

    if recipe is not None:
        odm_options = f"{odm_options} {pose_recipe.SFM_OPTIONS}"
    return (
        f"python3 run.py {odm_options} --feature-type sift --max-concurrency {profile.cpu} "
        f'\\\n  --orthophoto-resolution "$MAP_SCALEODM_ORTHOPHOTO_RESOLUTION" '
        f"\\\n  --project-path /workspace '{job_id}'"
    )


def _geometry_guard(workdir: str) -> str:
    """Return the geometry guard after odm_filterpoints and its benchmark copy."""

    source = Path(__file__).with_name("geometry_guard.py").read_text(encoding="utf-8")
    return (
        f"python3 - {shlex.quote(workdir)} <<'PY_ODM_GEOMETRY_GUARD'\n"
        + source
        + "PY_ODM_GEOMETRY_GUARD\n"
        + f"cp -- {shlex.quote(workdir + '/benchmark.txt')} "
        + f"{shlex.quote(workdir + '/benchmark-before-geometry-guard.txt')}\n"
    )


def _processor_prelude(
    workdir: str,
    *,
    asset_class: str,
    require_metadata: bool,
    allow_oblique: bool = False,
    home_shots: str = "",
) -> str:
    """Return the checks, the home-shot step, and the ODM edits that run before ODM."""

    from ingestion.odm.direct.metadata_job import verify_metadata_script

    return (
        "set -euo pipefail\n"
        + gdal_tool_preflight()
        + f"test -n \"$(find '{workdir}/images' -type f -print -quit)\"\n"
        + (
            verify_metadata_script(
                workdir, asset_class=asset_class, allow_oblique=allow_oblique
            )
            if require_metadata
            else ""
        )
        + home_shots
        + exifread_patch_script()
        + "python3 - <<'PY_ODM_GDAL_POLICY'\n"
        + "from pathlib import Path\n"
        + "path = Path('/code/run.py')\n"
        + "source = path.read_text()\n"
        + "old = 'from opendm import log\\n'\n"
        + "new = 'from osgeo import gdal\\ngdal.DontUseExceptions()\\n\\nfrom opendm import log\\n'\n"
        + "if source.count(new) == 1 and source.count(old) == 1 and source.count('gdal.DontUseExceptions()') == 1 and 'gdal.UseExceptions()' not in source:\n"
        + "    pass\n"
        + "elif source.count(old) == 1 and 'gdal.UseExceptions()' not in source and 'gdal.DontUseExceptions()' not in source:\n"
        + "    path.write_text(source.replace(old, new, 1))\n"
        + "else:\n"
        + "    raise SystemExit('expected ODM GDAL policy anchor not found')\n"
        + "PY_ODM_GDAL_POLICY\n"
        + "python3 - <<'PY'\n"
        + "from pathlib import Path\n"
        + "path = Path('/code/opendm/concurrency.py')\n"
        + "source = path.read_text()\n"
        + "old = 'return max(minimum, (virtual_memory().available / 1024 / 1024) * use_at_most)'\n"
        + "new = \"return max(minimum, min(int(os.environ.get('MAP_ODM_GDAL_CACHE_MAX_MIB', '8192')), (virtual_memory().available / 1024 / 1024) * use_at_most))\"\n"
        + "if old in source: path.write_text(source.replace(old, new, 1))\n"
        + "elif new not in source: raise SystemExit('expected ODM memory expression not found')\n"
        + "PY\n"
    )


def exifread_patch_script() -> str:
    """Apply the reviewed exifread fix in each fresh pinned ODM container."""

    return (
        "python3 - <<'PY'\n"
        "from pathlib import Path\n"
        "path = Path('/code/venv/lib/python3.12/site-packages/exifread/core/exif_header.py')\n"
        "source = path.read_text()\n"
        "old = 'printable = str(values[0])'\n"
        "new = 'printable = str(values[0]) if values else \"\"'\n"
        "if old in source: path.write_text(source.replace(old, new, 1))\n"
        "elif new not in source: raise SystemExit('expected exifread expression not found')\n"
        "PY\n"
    )


__all__ = ["build_process_script", "build_stage_process_script", "stage_odm_steps"]
