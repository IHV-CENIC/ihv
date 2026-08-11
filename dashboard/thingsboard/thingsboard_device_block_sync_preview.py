"""Render pure operator previews for ThingsBoard device-block sync plans."""

from __future__ import annotations

from collections.abc import Sequence

from dashboard.thingsboard.thingsboard_device_block_sync_plan import DeviceBlockUpdate


def render_device_block_sync_plan(
    updates: Sequence[DeviceBlockUpdate],
    unmatched_devices: Sequence[str],
) -> list[str]:
    """Render a stable line-oriented preview of one device-block sync plan.

    Args:
        updates: Typed GIS-backed device updates in execution order.
        unmatched_devices: Live device names absent from the checked-in mapping.

    Returns:
        Human-readable preview lines, including cleanup keys and unmatched devices when
        present.
    """

    lines = [
        f"Matched devices: {len(updates)}",
        f"Unmatched live devices: {len(unmatched_devices)}",
    ]
    cleanup_summary = _cleanup_summary(updates)
    if cleanup_summary is not None:
        lines.append(cleanup_summary)
    lines.extend(_render_update(update) for update in updates)
    if unmatched_devices:
        lines.append("Unmatched live devices:")
        lines.extend(f"- {name}" for name in unmatched_devices)
    return lines


def _cleanup_summary(updates: Sequence[DeviceBlockUpdate]) -> str | None:
    """Render the shared pre-write cleanup keys from the first planned update."""

    if not updates or not updates[0].attribute_delete_keys:
        return None
    return "SERVER_SCOPE keys to delete before write: " + ", ".join(
        str(key) for key in updates[0].attribute_delete_keys
    )


def _render_update(update: DeviceBlockUpdate) -> str:
    """Render one typed update with only its present optional metadata."""

    attrs = update.attributes
    details: list[str] = []
    if update.entity_label:
        details.append(f"entity_label={update.entity_label!r}")
    if update.entity_description:
        details.append(f"entity_description={update.entity_description!r}")
    if attrs.get("slope"):
        details.append(f"slope={attrs['slope']!r}")
    if attrs.get("fix"):
        details.append(f"fix={attrs['fix']!r}")
    if attrs.get("latitude") is not None and attrs.get("longitude") is not None:
        details.append(f"latitude={attrs['latitude']!r}")
        details.append(f"longitude={attrs['longitude']!r}")
    if attrs.get("altitude_asl_m") is not None:
        details.append(f"altitude_asl_m={attrs['altitude_asl_m']!r}")
    suffix = "" if not details else ", " + ", ".join(details)
    return f"- {update.device_name}: block={attrs.get('block')!r}{suffix}"


__all__ = ["render_device_block_sync_plan"]
