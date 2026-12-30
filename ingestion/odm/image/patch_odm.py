"""Apply the IHV edits to the ODM 3.6.2 source in the layer image build.

Each edit inserts text after one anchor line, or at the end of a file. An anchor that is
missing or that occurs more than once stops the build, because the source then differs from
the ODM 3.6.2 that we checked. An edit whose text is already present also stops it.

The edits:

- ``opendm/photo.py``, DJI heading: ODM takes the heading from ``FlightYawDegree``, the
  aircraft body, and then applies ``GimbalRollDegree``. The edit takes the camera heading from
  ``GimbalYawDegree``. DJI writes a nadir return-leg gimbal as roll 180, which equals the
  heading turned by 180 with roll 0 once ODM moves pitch to 0. Without a gimbal yaw, the
  flight yaw already holds that turn, so only the roll goes.
- ``opendm/photo.py``, OPK frame: ``compute_opk`` builds its north vector in ECEF, but
  OpenSfM reads OPK in its local east-north-up frame. That turned each heading by
  -(longitude + 90) degrees, 32.9 degrees at B North. The edit uses local north.
- ``opendm/osfm.py``: each nonblank line of ``IHV_OPENSFM_CONFIG`` goes last in the
  OpenSfM ``config.yaml``, so a Job sets OpenSfM options that ODM has no flag for.
- ``opensfm/reconstruction.py``: ``bundle`` becomes the wrapper of ``ihv_rotation_prior``,
  which adds a camera rotation prior when the OpenSfM config asks for one.
- ``stages/openmvs.py``: ``IHV_OPENMVS_PHASE`` splits the depth maps from their fusion, so
  two Jobs of different sizes can run them. ``depthmaps`` runs DensifyPointCloud with
  ``--fusion-mode 1``, which estimates and filters the depth maps and stops before the fusion.
  It then writes ``depthmaps/ihv-depthmaps-complete`` and ends the stage. ``fusion`` requires
  that file and runs DensifyPointCloud with no geometric pass and no depth-map filter, so it
  fuses the depth maps of the first phase as they are. Without the variable the stage runs as
  before. Another value stops the stage.

Usage: python3 patch_odm.py [ROOT]
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

MARKER = "IHV layer image"
_PHOTO = "code/opendm/photo.py"
_DJI = " " * 28
_OPK = " " * 12
_MVS = " " * 12
_OPENMVS = "code/stages/openmvs.py"
OPENMVS_PHASE = "IHV_OPENMVS_PHASE"
DEPTHMAPS_COMPLETE = "ihv-depthmaps-complete"


@dataclass(frozen=True)
class Edit:
    """Insert text after the one line that equals anchor, or at the end when anchor is None."""

    path: str
    anchor: str | None
    text: str


EDITS = (
    Edit(
        _PHOTO,
        f"{_DJI}self.pitch = 90 + self.pitch\n",
        f"{_DJI}# {MARKER}: the gimbal yaw is the camera heading. A nadir roll near 180\n"
        f"{_DJI}# is the heading turned by 180 with roll 0 once pitch is 0.\n"
        f"{_DJI}gimbal_yaw = self.get_xmp_tag(xtags, ['@drone-dji:GimbalYawDegree'])\n"
        f"{_DJI}flipped = self.roll is not None and abs(self.roll) > 90 "
        "and abs(self.pitch) < 10\n"
        f"{_DJI}if gimbal_yaw is not None:\n"
        f"{_DJI}    self.yaw = float(gimbal_yaw) + (180 if flipped else 0)\n"
        f"{_DJI}if flipped:\n"
        f"{_DJI}    self.roll -= 180 if self.roll > 0 else -180\n",
    ),
    Edit(
        _PHOTO,
        f"{_OPK}xnp /= m\n",
        f"{_OPK}# {MARKER}: OpenSfM reads OPK in local east-north-up, where north is +Y.\n"
        f"{_OPK}# The ECEF vector above turned each heading by -(longitude + 90) degrees.\n"
        f"{_OPK}xnp = np.array([0.0, 1.0, 0.0])\n",
    ),
    Edit(
        "code/opendm/osfm.py",
        "            config = config + append_config\n",
        f"            # {MARKER}: OpenSfM lines from the Job environment come last and win.\n"
        "            config = config + [line for line in os.environ.get("
        '"IHV_OPENSFM_CONFIG", "").splitlines() if line.strip()]\n',
    ),
    Edit(
        "code/SuperBuild/install/bin/opensfm/opensfm/reconstruction.py",
        None,
        f"\n\n# {MARKER}: bundle adds a rotation prior when the config asks for one.\n"
        "from opensfm import ihv_rotation_prior as _ihv_rotation_prior  # noqa: E402\n"
        "\n"
        "bundle = _ihv_rotation_prior.wrap_bundle(bundle)\n",
    ),
    Edit(
        _OPENMVS,
        '                f.write("Optimize = 7\\nMin Views Filter = 1\\n")\n',
        f"{_MVS}# {MARKER}: {OPENMVS_PHASE} splits the depth maps from their fusion.\n"
        f'{_MVS}ihv_phase = os.environ.get("{OPENMVS_PHASE}", "")\n'
        f'{_MVS}ihv_marker = os.path.join(depthmaps_dir, "{DEPTHMAPS_COMPLETE}")\n'
        f'{_MVS}if ihv_phase == "depthmaps":\n'
        f"{_MVS}    if io.file_exists(ihv_marker):\n"
        f'{_MVS}        log.ODM_INFO("Found complete depth maps in %s" % depthmaps_dir)\n'
        f"{_MVS}        return\n"
        f"{_MVS}    # An OOM exit stops the phase. It never starts the tiled fusion.\n"
        f"{_MVS}    pc_tile = True\n"
        f'{_MVS}    config.append("--fusion-mode 1")\n'
        f'{_MVS}elif ihv_phase == "fusion":\n'
        f"{_MVS}    if not io.file_exists(ihv_marker):\n"
        f"{_MVS}        raise system.ExitException(\n"
        f'{_MVS}            "No complete depth maps in %s" % depthmaps_dir)\n'
        f'{_MVS}    if "--geometric-iters 0" not in extra_config:\n'
        f'{_MVS}        config.append("--geometric-iters 0")\n'
        f'{_MVS}    config.append("--postprocess-dmaps 0")\n'
        f"{_MVS}elif ihv_phase:\n"
        f"{_MVS}    raise system.ExitException(\n"
        f'{_MVS}        "{OPENMVS_PHASE} must be depthmaps or fusion, not %s" % ihv_phase)\n',
    ),
    Edit(
        _OPENMVS,
        f"{_MVS}self.update_progress(85)\n",
        f"{_MVS}# {MARKER}: the depth-map phase ends after the depth maps.\n"
        f'{_MVS}if ihv_phase == "depthmaps":\n'
        f'{_MVS}    with open(ihv_marker, "w") as ihv_file:\n'
        f'{_MVS}        ihv_file.write("{OPENMVS_PHASE}=depthmaps\\n")\n'
        f'{_MVS}    log.ODM_INFO("Depth maps complete. {OPENMVS_PHASE}=fusion fuses them.")\n'
        f"{_MVS}    return\n",
    ),
)


def apply(source: str, edit: Edit) -> str:
    """Return the source with the edit in place, or raise when it is not as expected."""
    if edit.text.strip() in source:
        raise ValueError(f"{edit.path} already holds this IHV edit")
    if edit.anchor is None:
        return source + edit.text
    lines = source.splitlines(keepends=True)
    hits = [index for index, line in enumerate(lines) if line == edit.anchor]
    if len(hits) != 1:
        raise ValueError(f"{edit.path}: anchor found {len(hits)} times, expected once")
    lines.insert(hits[0] + 1, edit.text)
    return "".join(lines)


def apply_edits(root: Path, edits: Sequence[Edit] = EDITS) -> int:
    """Apply each edit under root in order and print one line for each.

    ``patch_reflectance.py`` applies its own edit with this function too.
    """
    for edit in edits:
        path = root / edit.path
        path.write_text(apply(path.read_text(encoding="utf-8"), edit), encoding="utf-8")
        print(f"patched {path} after {edit.anchor.strip() if edit.anchor else 'the end'}")
    return 0


if __name__ == "__main__":
    sys.exit(apply_edits(Path(sys.argv[1] if len(sys.argv) > 1 else "/")))
