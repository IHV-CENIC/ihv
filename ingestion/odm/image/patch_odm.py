"""Apply the IHV edits to the ODM 3.6.2 source in the layer image build.

Each edit inserts text after one anchor line, or at the end of a file. An anchor that is
missing or that occurs more than once stops the build, because the source then differs from
the ODM 3.6.2 that we checked. An edit that is already present also stops it.

The edits:

- ``opendm/photo.py``: ODM takes the DJI ``FlightYawDegree`` as the heading and then applies
  ``GimbalRollDegree``. On a return leg DJI writes the nadir gimbal as roll 180, but the
  flight yaw already holds that turn, so ODM turned the camera upside down. The edit drops
  a roll near 180 on a nadir DJI shot.
- ``opendm/osfm.py``: each nonblank line of ``IHV_OPENSFM_CONFIG`` goes last in the
  OpenSfM ``config.yaml``, so a Job sets OpenSfM options that ODM has no flag for.
- ``opensfm/reconstruction.py``: ``bundle`` becomes the wrapper of ``ihv_rotation_prior``,
  which adds a camera rotation prior when the OpenSfM config asks for one.

Usage: python3 patch_odm.py [ROOT]
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

MARKER = "IHV layer image"


@dataclass(frozen=True)
class Edit:
    """Insert text after the one line that equals anchor, or at the end when anchor is None."""

    path: str
    anchor: str | None
    text: str


EDITS = (
    Edit(
        "code/opendm/photo.py",
        "                            self.pitch = 90 + self.pitch\n",
        f"                            # {MARKER}: drop the double-counted DJI roll.\n"
        "                            if self.roll is not None and abs(self.roll) > 90 "
        "and abs(self.pitch) < 10:\n"
        "                                self.roll -= 180 if self.roll > 0 else -180\n",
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
)


def apply(source: str, edit: Edit) -> str:
    """Return the source with the edit in place, or raise when it is not as expected."""
    if MARKER in source:
        raise ValueError(f"{edit.path} already holds an IHV edit")
    if edit.anchor is None:
        return source + edit.text
    lines = source.splitlines(keepends=True)
    hits = [index for index, line in enumerate(lines) if line == edit.anchor]
    if len(hits) != 1:
        raise ValueError(f"{edit.path}: anchor found {len(hits)} times, expected once")
    lines.insert(hits[0] + 1, edit.text)
    return "".join(lines)


def main(root: Path) -> int:
    """Apply every edit under root and print one line for each file."""
    for edit in EDITS:
        path = root / edit.path
        path.write_text(apply(path.read_text(encoding="utf-8"), edit), encoding="utf-8")
        print(f"patched {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "/")))
