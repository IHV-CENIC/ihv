"""Render redacted InfluxDB variable inventories as Markdown."""

from __future__ import annotations

from typing import Any


def render_variables_markdown(inventory: dict[str, Any]) -> str:
    """Render the collected InfluxDB variable inventory as Markdown.

    Args:
        inventory: Redacted measurement and tag-value inventory.

    Returns:
        Human-readable Markdown with global and per-measurement tag values.
    """
    lines: list[str] = []
    lines.append("# InfluxDB Variables")
    lines.append("")
    lines.append(f"- Base URL: `{inventory['base_url']}`")
    lines.append(f"- Bucket: `{inventory['bucket']}`")
    lines.append(f"- Query window start: `{inventory['range_start']}`")
    lines.append(f"- Auth mode used for inspection: `{inventory['auth_mode']}`")
    lines.append("")
    lines.append("## Global Tag Keys")
    lines.append("")
    global_tags = inventory.get("global_tags", [])
    if not global_tags:
        lines.append("No tag keys were returned for the requested bucket and time range.")
    else:
        for record in global_tags:
            values = ", ".join(f"`{value}`" for value in record["values"])
            measurement_count = len(record["measurements"])
            lines.append(f"- `{record['name']}` ({measurement_count} measurements): {values}")
    lines.append("")
    lines.append("## Per-Measurement Variables")
    lines.append("")
    for measurement in inventory.get("measurements", []):
        lines.append(f"### `{measurement['name']}`")
        lines.append("")
        if not measurement["tags"]:
            lines.append("No tag keys returned in the requested time window.")
            lines.append("")
            continue
        for tag in measurement["tags"]:
            if tag["values"]:
                values = ", ".join(f"`{value}`" for value in tag["values"])
            else:
                values = "No values returned"
            lines.append(f"- `{tag['name']}`: {values}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


__all__ = ["render_variables_markdown"]
