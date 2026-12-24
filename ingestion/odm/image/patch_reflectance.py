"""Apply the reflectance-factor edit to ODM 3.6.2 in the layer image build.

The edit goes into ``opendm/multispectral.py``, in ``dn_to_reflectance``, after the line that
divides the radiance by the sunlight reading. It multiplies the photo by the factor of its
flight from ``opendm/ihv_reflectance.py``, before ODM clips the result to 0 to 1. Without a
factor file the factor is 1, so ODM runs as before.

The edit keeps to its own file so that it merges apart from the edits of ``patch_odm.py``. It
follows the same rule: the anchor line must occur once, and a file that already holds the edit
stops the build.

Usage: python3 patch_reflectance.py [ROOT]
"""

from __future__ import annotations

import sys
from pathlib import Path

MARKER = "IHV layer image"
PATH = "code/opendm/multispectral.py"
ANCHOR = "    reflectance = radiance * math.pi / irradiance\n"
TEXT = (
    f"    # {MARKER}: our panel factor of the flight of this photo, 1 without a factor file.\n"
    "    from opendm.ihv_reflectance import photo_factor as _ihv_photo_factor\n"
    "    reflectance *= _ihv_photo_factor(photo)\n"
)


def apply(source: str) -> str:
    """Return the source with the edit after its anchor, or raise on an unexpected source."""

    if TEXT.strip() in source:
        raise ValueError(f"{PATH} already holds this IHV edit")
    lines = source.splitlines(keepends=True)
    hits = [index for index, line in enumerate(lines) if line == ANCHOR]
    if len(hits) != 1:
        raise ValueError(f"{PATH}: anchor found {len(hits)} times, expected once")
    lines.insert(hits[0] + 1, TEXT)
    return "".join(lines)


def main(root: Path) -> int:
    """Apply the edit under root and print one line."""

    path = root / PATH
    path.write_text(apply(path.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"patched {path} after {ANCHOR.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "/")))
