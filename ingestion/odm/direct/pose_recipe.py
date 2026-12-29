"""Render the pose recipe of a direct-ODM processor: heading check, offset, and gate.

Multispectral sets on the prepared-metadata path first run the opensfm stage with the
production options, incremental SfM without a prior. ``pose_gate.py --heading-check`` of the
``ihv-odm`` image then measures that reconstruction against the DJI tags. Each set takes the
recipe of the catalog pose trials: the measured heading offset of each flight in
``images.json``, a triangulation pass that holds each camera to its corrected tag rotation,
and the pose gate. ``heading_offset.py`` reads the offsets from the check record, so each
flight of a processing group takes its own. The incremental reconstruction of an oblique set
is no heading reference, so a first triangulation pass on the raw tags gives the offset of an
oblique set. An entry with ``heading_offset`` takes that offset with no measurement. An entry
with ``reviewed_heading_check`` takes the flight offsets of that check record, which an earlier
attempt left in the workspace and we reviewed after its review stop.
``pose_recipe: on`` is the same as the default. A set whose heading is not a straightforward
correction stops with a review failure before any change. So does a set whose ``images.json``
came from the stock ODM image, which stores the flight yaw. Every path then checks that the
dense stages leave the sparse reconstruction unchanged.

An entry with ``accept_heading_scatter: true`` gives ``--accept-scatter`` to each heading
check and to the gate, so the scatter about the line of each flight passes. It is our waiver
for one rerun that we review before promotion, so the entry cannot also set ``auto_promote``.

``pose_recipe: off`` keeps the script of the incremental path, as before the recipe. The
limits and the evidence are in ``tmp/tasks/map/odm-production-port-1222/README.md``.
"""

from __future__ import annotations

import math
import shlex
from collections.abc import Mapping
from dataclasses import dataclass, fields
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
# The file that holds the SfM choice of the sparse steps: incremental or triangulation.
SFM_CHOICE_FILE = "odm_sfm_algorithm"
# heading_offset.py keeps the photo list before the turn here.
TAGS_FILE = "images.tags.json"
# A later stage Job keeps the turned photo list of the sparse stage here during its checks.
TURNED_FILE = "images.turned.json"
SCRIPTS = "/opt/ihv-odm"
# The heading check records of the incremental pass and of triangulation pass A.
HEADING_CHECK_RECORDS = ("odm_heading_check.json", "odm_heading_check_triangulation.json")
GATE_FAILED_EXIT = 90
REVIEW_EXIT = 91
SPARSE_CHANGED_EXIT = 92


@dataclass(frozen=True)
class RecipeChoices:
    """The choices of an entry for the sparse steps of the pose recipe.

    Attributes:
        heading_offset: Offset in degrees that the entry sets, or None to measure it.
        accept_heading_scatter: Whether the scatter tests pass by our waiver.
        reviewed_heading_check: Name of the check record in the workspace whose flight
            offsets apply with no new measurement, or None.
    """

    heading_offset: float | None = None
    accept_heading_scatter: bool = False
    reviewed_heading_check: str | None = None


# The entry fields of RecipeChoices. A targeted retry can change only these fields.
RECIPE_CHOICE_FIELDS = tuple(field.name for field in fields(RecipeChoices))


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
            does not apply, or the entry sets a choice of :class:`RecipeChoices` and has no
            recipe, or a choice of :func:`recipe_choices_of` is not valid.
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
    choices = recipe_choices_of(entry)
    recipe = mode if applies and mode != "off" else None
    if recipe is None and choices.heading_offset is not None:
        raise ValueError("heading_offset needs the pose recipe of a multispectral set")
    if recipe is None and choices.accept_heading_scatter:
        raise ValueError("accept_heading_scatter needs the pose recipe of a multispectral set")
    if recipe is None and choices.reviewed_heading_check is not None:
        raise ValueError("reviewed_heading_check needs the pose recipe of a multispectral set")
    return recipe


def recipe_choices_of(entry: Mapping[str, Any]) -> RecipeChoices:
    """Return the sparse-step choices that an entry sets.

    We set ``heading_offset`` in degrees, or ``reviewed_heading_check`` to the record that
    the stop left, to clear a review stop of the heading check. We set
    ``accept_heading_scatter`` for a rerun whose map we review before it replaces the old one.

    Raises:
        ValueError: If ``heading_offset`` is not a finite number from -180 to 180, or
            ``accept_heading_scatter`` is not true or false, or it comes with ``auto_promote``,
            or ``reviewed_heading_check`` names no heading check record, or comes with
            ``heading_offset``.
    """
    offset = entry.get("heading_offset")
    if offset is not None and (
        type(offset) not in (int, float) or not math.isfinite(offset) or abs(offset) > 180
    ):
        raise ValueError(f"heading_offset must be degrees from -180 to 180: {offset!r}")
    accept = entry.get("accept_heading_scatter", False)
    if type(accept) is not bool:
        raise ValueError(f"accept_heading_scatter must be true or false: {accept!r}")
    if accept and entry.get("auto_promote") is True:
        raise ValueError(
            "accept_heading_scatter waits for our review of the map,"
            " so it refuses auto_promote"
        )
    reviewed = entry.get("reviewed_heading_check")
    if reviewed is not None and reviewed not in HEADING_CHECK_RECORDS:
        raise ValueError(
            f"reviewed_heading_check must be one of {HEADING_CHECK_RECORDS}: {reviewed!r}"
        )
    if reviewed is not None and offset is not None:
        raise ValueError("give heading_offset or reviewed_heading_check, not both")
    return RecipeChoices(None if offset is None else float(offset), accept, reviewed)


def sparse_steps(
    command: str, workdir: str, mode: str, choices: RecipeChoices | None = None
) -> str:
    """Return the sparse steps that run before the dense stages.

    A nadir set measures its offsets on the incremental pass. An oblique set measures them on
    a first triangulation pass with the raw tags, and a second pass then takes the offsets. A
    given ``heading_offset`` or ``reviewed_heading_check`` skips the measurement. A reviewed
    record that is not in the workspace stops the Job before any change.

    Args:
        command: ODM command of the processor, with :data:`SFM_OPTIONS` in its options.
        workdir: ODM project folder.
        mode: ``auto`` or ``on`` from :func:`pose_recipe_mode`. Both run the same steps.
        choices: The choices of the entry, from :func:`recipe_choices_of`.

    Returns:
        Bash lines that leave the chosen sparse reconstruction and record its checksum.
    """
    if SFM_OPTIONS not in command:
        raise ValueError("the ODM command has no slot for the SfM options of the recipe")
    if mode not in {"auto", "on"}:
        raise ValueError(f"pose recipe steps need mode auto or on: {mode!r}")
    choices = choices or RecipeChoices()
    waiver = " --accept-scatter" if choices.accept_heading_scatter else ""
    w = shlex.quote(workdir)
    gate = shlex.quote(f"{workdir}/odm_pose_gate.json")
    images = shlex.quote(f"{workdir}/images.json")
    tags = shlex.quote(f"{workdir}/images.tags.json")
    config = "\\n".join(OPENSFM_CONFIG)
    sparse = " ".join(SPARSE_FILES)
    triangulation = (
        f"IHV_OPENSFM_CONFIG=$'{config}' {command} --rerun-from opensfm --end-with opensfm\n"
    )
    if choices.reviewed_heading_check is not None:
        measure = _reviewed_offset(f"{workdir}/{choices.reviewed_heading_check}")
    elif choices.heading_offset is None:
        measure = _measured_offset(command, workdir, triangulation, waiver)
    else:
        measure = f"recipe={shlex.quote(repr(choices.heading_offset))}\n"
    return (
        "# An earlier attempt may have turned the headings. The check reads the tags.\n"
        f"if [ -f {tags} ]; then mv -- {tags} {images}; fi\n"
        "ODM_SFM=()\n" + measure + f'python3 {SCRIPTS}/heading_offset.py {images} "$recipe"\n'
        "ODM_SFM=(--sfm-algorithm triangulation)\n"
        + triangulation
        + f"python3 {SCRIPTS}/pose_gate.py{waiver} {w} {gate}\n"
        "if ! python3 -c 'import json, sys; "
        'sys.exit(0 if json.load(open(sys.argv[1]))["gate_pass"] else 1)\''
        f" {gate}; then\n"
        f'  echo "pose gate failed: {workdir}/odm_pose_gate.json" >&2\n'
        f"  exit {GATE_FAILED_EXIT}\n"
        "fi\n"
        'if [ "${#ODM_SFM[@]}" -eq 0 ]; then echo incremental; else echo triangulation; fi'
        f" > {shlex.quote(f'{workdir}/{SFM_CHOICE_FILE}')}\n"
        f"(cd {w} && sha256sum -- {sparse} > odm_sparse.sha256)\n"
    )


def _measured_offset(command: str, workdir: str, triangulation: str, waiver: str) -> str:
    """Return the bash lines that measure the heading offsets and set ``recipe``.

    The incremental pass gives the offsets of a nadir set. An oblique set with a good image
    database runs triangulation pass A on the raw tags, and its heading check gives the
    offsets. ``recipe`` is then the path of the check record that holds them. Every set whose
    check is not straightforward stops with the review exit.
    """
    check_path, check_a_path = (f"{workdir}/{name}" for name in HEADING_CHECK_RECORDS)
    check, check_a = shlex.quote(check_path), shlex.quote(check_a_path)
    heading_check = (
        f"python3 {SCRIPTS}/pose_gate.py --heading-check{waiver} {shlex.quote(workdir)}"
    )
    return (
        f"{command} --end-with opensfm\n"
        f"{heading_check} {check}\n"
        f"recipe=$(python3 - {check} <<'PY_ODM_POSE_RECIPE'\n"
        "import json\n"
        "import sys\n"
        "\n"
        "check = json.load(open(sys.argv[1]))\n"
        "database = [\n"
        "    test for test in check.get('tests', [])\n"
        "    if str(test.get('test', '')).startswith('image database heading')\n"
        "]\n"
        'if check["nadir"]:\n'
        '    print(sys.argv[1] if check["straightforward"] else "review")\n'
        "elif database and all(test.get('passed') is True for test in database):\n"
        '    print("oblique")\n'
        "else:\n"
        '    print("review")\n'
        "PY_ODM_POSE_RECIPE\n"
        ")\n" + _review_stop(check_path) + 'if [ "$recipe" = oblique ]; then\n'
        "  ODM_SFM=(--sfm-algorithm triangulation)\n"
        f"  {triangulation}"
        f"  {heading_check} {check_a}\n"
        "  recipe=$(python3 -c 'import json, sys; check = json.load(open(sys.argv[1])); "
        'print(sys.argv[1] if check["straightforward"] else "review")\''
        f" {check_a})\n"
        "fi\n" + _review_stop(check_a_path)
    )


def _reviewed_offset(record: str) -> str:
    """Return the bash lines that set ``recipe`` to a reviewed check record in the workspace.

    The Job stops before any change when the record is not there.
    """
    quoted = shlex.quote(record)
    return (
        f"if [ ! -f {quoted} ]; then\n"
        f'  echo "no reviewed heading check: {record}" >&2\n'
        "  exit 1\n"
        "fi\n"
        f"recipe={quoted}\n"
    )


def _review_stop(record: str) -> str:
    """Return the bash lines that end the Job with the review exit when ``recipe`` says so."""
    return (
        'if [ "$recipe" = review ]; then\n'
        f'  echo "heading check needs review: {record}" >&2\n'
        f"  exit {REVIEW_EXIT}\n"
        "fi\n"
    )


def restore_sfm_choice(workdir: str) -> str:
    """Return the bash lines that set the SfM options that the sparse steps chose.

    A stage Job runs in a new shell, so it reads the choice that :func:`sparse_steps` wrote.

    Args:
        workdir: ODM project folder.

    Returns:
        Bash lines that set ``ODM_SFM``, or fail the Job when the record is missing or holds
        another value.
    """
    choice = shlex.quote(f"{workdir}/{SFM_CHOICE_FILE}")
    return (
        f'case "$(cat -- {choice})" in\n'
        "  incremental) ODM_SFM=() ;;\n"
        "  triangulation) ODM_SFM=(--sfm-algorithm triangulation) ;;\n"
        f'  *) echo "no SfM choice of the sparse stage: {workdir}/{SFM_CHOICE_FILE}" >&2\n'
        "     exit 1 ;;\n"
        "esac\n"
    )


def restore_tag_database(workdir: str, *, keep_turned: bool) -> str:
    """Return bash that puts the photo list before the heading turn back as ``images.json``.

    Each stage Job checks the sources first, and that check needs the photo list of the
    metadata preflight. ``heading_offset.py`` of the sparse stage turned that list and kept the
    old one as ``images.tags.json``. The sparse stage measures and turns the headings again, so
    it drops the turned list. A later stage keeps it as ``images.turned.json``, and
    :func:`restore_turned_headings` brings it back after the home-shot step.

    Args:
        workdir: ODM project folder.
        keep_turned: Whether the stage Job runs ODM on the turned list of the sparse stage.

    Returns:
        Bash lines for the stage Job, before the restore of the home-shot step.
    """
    images = shlex.quote(f"{workdir}/images.json")
    tags = shlex.quote(f"{workdir}/{TAGS_FILE}")
    turned = shlex.quote(f"{workdir}/{TURNED_FILE}")
    keep = f"  mv -- {images} {turned}\n" if keep_turned else ""
    return f"if [ -f {tags} ]; then\n{keep}  mv -- {tags} {images}\nfi\n"


def restore_turned_headings(workdir: str) -> str:
    """Return bash that gives a later stage Job the turned photo list of the sparse stage.

    It runs after the home-shot step, which leaves the same photos as in the sparse stage. That
    list goes back to ``images.tags.json``, as ``heading_offset.py`` left it, and ODM gets the
    turned list. A stage Job that stopped between the two steps leaves the turned list in place
    for its retry.

    Args:
        workdir: ODM project folder.

    Returns:
        Bash lines for the stage Job, after the home-shot step and before ODM.
    """
    images = shlex.quote(f"{workdir}/images.json")
    turned = shlex.quote(f"{workdir}/{TURNED_FILE}")
    tags = shlex.quote(f"{workdir}/{TAGS_FILE}")
    return (
        f"if [ -f {turned} ]; then\n  cp -- {images} {tags}\n  mv -- {turned} {images}\nfi\n"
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
    "HEADING_CHECK_RECORDS",
    "OPENSFM_CONFIG",
    "POSE_RECIPE_MODES",
    "RECIPE_CHOICE_FIELDS",
    "RecipeChoices",
    "SFM_CHOICE_FILE",
    "SFM_OPTIONS",
    "TAGS_FILE",
    "TURNED_FILE",
    "pose_recipe_mode",
    "recipe_choices_of",
    "restore_sfm_choice",
    "restore_tag_database",
    "restore_turned_headings",
    "sparse_steps",
    "sparse_unchanged",
]
