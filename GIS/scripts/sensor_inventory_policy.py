"""Shared policy for excluding non-IHV devices from operational sensor surfaces.

The policy covers devices that sit at another location. It also covers the EM300-DI
registration, which has no current or future IHV deployment.
"""

from __future__ import annotations

import re
from typing import Any

from common.values.text_values import collapsed_text as _collapsed_text

IGNORED_SENSOR_DEVICE_NAMES = frozenset(
    {
        "em300-di",
        "rs485-ls-us915",
        "wt201-915m",
    }
)
IGNORED_SENSOR_DEV_EUIS = frozenset(
    {
        "24e124136f206762",
        "a84041e1ad5c46f8",
        "24e124715d483200",
    }
)


def is_ignored_sensor_identity(*, device_name: Any = "", dev_eui: Any = "") -> bool:
    """Return whether an identity belongs to a device without an IHV deployment.

    Matching either the display name or immutable DevEUI is sufficient so renames in a live
    platform cannot reintroduce an excluded device into GIS, dashboard, or sync outputs.
    """

    normalized_name = _collapsed_text(device_name).casefold()
    normalized_eui = re.sub(r"[^0-9a-f]", "", _collapsed_text(dev_eui).lower())
    return (
        normalized_name in IGNORED_SENSOR_DEVICE_NAMES
        or normalized_eui in IGNORED_SENSOR_DEV_EUIS
    )


__all__ = [
    "IGNORED_SENSOR_DEVICE_NAMES",
    "IGNORED_SENSOR_DEV_EUIS",
    "is_ignored_sensor_identity",
]
