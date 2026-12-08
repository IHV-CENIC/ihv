"""Validate the reviewed survey records in the activation policy."""

from __future__ import annotations

from datetime import date
import re
from typing import Any

from ingestion.workflows.survey_source_inventory import is_physical_source_prefix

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


def _bound_capture(prefix: object, digest: object) -> str | None:
    """Return the capture name of a valid physical prefix and inventory hash, else None."""
    if (
        not isinstance(prefix, str)
        or not is_physical_source_prefix(prefix)
        or not prefix.endswith("/")
        or "//" in prefix
        or not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
    ):
        return None
    return prefix.rstrip("/").rsplit("/", 1)[-1]


def parse_launch_exclusions(value: object) -> dict[str, dict[str, Any]]:
    """Validate the activation record and index exact launch decisions by capture name.

    Args:
        value: The `launch_exclusions` list from the survey activation policy.

    Returns:
        Each binding, keyed by the capture name at the end of its prefix.

    Raises:
        ValueError: If a binding is malformed, or two bindings name one capture.
    """
    if not isinstance(value, list):
        raise ValueError("Survey launch exclusions require a list of reviewed bindings")
    exclusions: dict[str, dict[str, Any]] = {}
    for binding in value:
        if not isinstance(binding, dict) or set(binding) != {
            "prefix",
            "inventory_sha256",
            "capture_uuids",
        }:
            raise ValueError("Survey launch exclusion binding is invalid")
        capture = _bound_capture(binding["prefix"], binding["inventory_sha256"])
        ids = binding["capture_uuids"]
        if (
            capture is None
            or not isinstance(ids, list)
            or not ids
            or not all(
                isinstance(uid, str) and re.fullmatch(r"[0-9a-f]{32}", uid) for uid in ids
            )
            or len(ids) != len(set(ids))
        ):
            raise ValueError("Survey launch exclusion binding is invalid")
        if capture in exclusions:
            raise ValueError("Survey launch exclusion repeats a capture")
        exclusions[capture] = binding
    return exclusions


def _is_iso_date(value: object) -> bool:
    """Return whether a value is a real calendar date written as YYYY-MM-DD."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def parse_source_selections(value: object) -> dict[tuple[str, str], dict[str, Any]]:
    """Validate reviewed source choices and index each one by capture date and survey area.

    A choice binds every qualified capture of its date by prefix and inventory hash. Its
    `use` list names the captures that the area's product uses. The area is one Big route or
    a route group, and a Big route is in at most one choice for a date.

    Args:
        value: The `source_selections` list from the survey activation policy.

    Returns:
        Each choice, keyed by its capture date and survey area name.

    Raises:
        ValueError: If a choice is malformed, or two choices name one Big route on a date.
    """
    if not isinstance(value, list):
        raise ValueError("Survey source selections require a list of reviewed choices")
    selections: dict[tuple[str, str], dict[str, Any]] = {}
    claimed: set[tuple[str, str]] = set()
    for choice in value:
        if not isinstance(choice, dict) or set(choice) != {
            "capture_date",
            "area_name",
            "sources",
            "use",
        }:
            raise ValueError("Survey source selection is invalid")
        day, area, bound, use = (
            choice["capture_date"],
            choice["area_name"],
            choice["sources"],
            choice["use"],
        )
        captures = [
            _bound_capture(b.get("prefix"), b.get("inventory_sha256"))
            if isinstance(b, dict) and set(b) == {"prefix", "inventory_sha256"}
            else None
            for b in (bound if isinstance(bound, list) else [])
        ]
        routes = survey_area_routes(area)
        if (
            not _is_iso_date(day)
            or not routes
            or not captures
            or None in captures
            or len(captures) != len(set(captures))
            or not isinstance(use, list)
            or not use
            or not all(isinstance(name, str) for name in use)
            or len(use) != len(set(use))
            or not set(use) <= set(captures)
        ):
            raise ValueError("Survey source selection is invalid")
        claims = {(day, route) for route in routes}
        if claims & claimed:
            raise ValueError("Survey source selection repeats a date and area")
        claimed |= claims
        selections[(day, area)] = choice
    return selections


__all__ = [
    "BIG_AREA_NAME",
    "parse_launch_exclusions",
    "parse_source_selections",
    "survey_area_routes",
]
