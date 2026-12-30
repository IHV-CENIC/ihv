"""Apply the reflectance-factor edit to ODM 3.6.2 in the layer image build.

The edit goes into ``opendm/multispectral.py``, in ``dn_to_reflectance``, after the line that
divides the radiance by the sunlight reading. It multiplies the photo by the factor of its
flight from ``opendm/ihv_reflectance.py``, before ODM clips the result to 0 to 1. Without a
factor file the factor is 1, so ODM runs as before.

The edit keeps to its own file so that it merges apart from the edits of ``patch_odm.py``. It
uses the ``Edit`` and ``apply_edits`` of ``patch_odm.py``, so the same rule holds: the anchor
line must occur once, and a file that already holds the edit stops the build. The build copies
``patch_odm.py`` to ``ingestion/odm/image/`` under the folder of this script, where its import
finds it.

Usage: python3 patch_reflectance.py [ROOT]
"""

from __future__ import annotations

import sys
from pathlib import Path

from ingestion.odm.image.patch_odm import MARKER, Edit, apply_edits

PATH = "code/opendm/multispectral.py"
ANCHOR = "    reflectance = radiance * math.pi / irradiance\n"
TEXT = (
    f"    # {MARKER}: our panel factor of the flight of this photo, 1 without a factor file.\n"
    "    from opendm.ihv_reflectance import photo_factor as _ihv_photo_factor\n"
    "    reflectance *= _ihv_photo_factor(photo)\n"
)
EDIT = Edit(PATH, ANCHOR, TEXT)


if __name__ == "__main__":
    sys.exit(apply_edits(Path(sys.argv[1] if len(sys.argv) > 1 else "/"), (EDIT,)))
