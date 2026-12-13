"""Name the Big survey routes that survey records and published direct-ODM products carry.

The survey planner checks reviewed records against these names, and the direct-ODM COG
review checks the survey identity of a published product. Both read the rule from here, so
``direct/`` never imports ``survey/``.
"""

from __future__ import annotations

import re

BIG_AREA_NAME = re.compile(r"Big [1-4]/Still boundary")


def survey_area_routes(area_name: object) -> tuple[str, ...]:
    """Return the Big routes of one survey area.

    A survey area is one Big route, such as ``Big 3/Still boundary``. A reviewed source
    choice can also name a route group. A route group joins distinct Big routes in name
    order with ``+``, such as ``Big 3/Still boundary+Big 4/Still boundary``.

    Args:
        area_name: The survey area name from a reviewed record.

    Returns:
        The routes of the area in name order, or an empty tuple for any other name.
    """
    if not isinstance(area_name, str):
        return ()
    routes = tuple(area_name.split("+"))
    if list(routes) != sorted(set(routes)) or not all(map(BIG_AREA_NAME.fullmatch, routes)):
        return ()
    return routes


__all__ = ["BIG_AREA_NAME", "survey_area_routes"]
