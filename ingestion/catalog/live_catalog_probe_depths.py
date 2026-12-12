"""Load soil probe depth changes into the live catalog with one audit row per write.

Each row starts one installed depth of a probe at ``effective_from``, and the depth lasts
until the next row of that probe. The start of a probe's history is ``-infinity``, so a SQL
lookup at a time takes the latest row with ``effective_from <= time``.

The load inserts new changes and updates changed depths. It never deletes a row. A row that
only the catalog has stays, and the load reports it for a person to examine. A table lock
lets only one load run at a time, so each audit row matches the write that it records.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from common.values.time_helpers import format_aware_rfc3339
from ingestion.catalog.live_catalog_audit import write_audit as _write_audit

if TYPE_CHECKING:
    from sensors.inventory.probe_depths import ProbeDepths

_Key = tuple[str, int, datetime | None]

# This mode conflicts with itself and allows readers, so concurrent loads wait in turn.
_LOCK_QUERY = "lock table {schema}.map_catalog_probe_depths in share row exclusive mode"

_SELECT_QUERY = """
    select dev_eui, probe_channel, nullif(effective_from, '-infinity'), depth_cm, source_uri
    from {schema}.map_catalog_probe_depths
"""

_UPSERT_QUERY = """
    insert into {schema}.map_catalog_probe_depths (
        dev_eui, probe_channel, effective_from, depth_cm, source_uri, created_at, updated_at
    )
    values (%s, %s, coalesce(%s::timestamptz, '-infinity'), %s, %s, now(), now())
    on conflict (dev_eui, probe_channel, effective_from) do update set
        depth_cm = excluded.depth_cm,
        source_uri = excluded.source_uri,
        updated_at = now()
"""


def _start_text(when: datetime | None) -> str | None:
    """Return a change time as UTC text with a ``Z`` suffix, or ``None`` for the start."""
    if when is None:
        return None
    return format_aware_rfc3339(when.astimezone(timezone.utc))


def _record_id(key: _Key) -> str:
    """Return the audit identity ``<DevEUI>/<channel>/<start>``."""
    dev_eui, channel, when = key
    return f"{dev_eui}/{channel}/{_start_text(when) or 'start'}"


def _state(key: _Key, depth_cm: float, source_uri: str) -> dict[str, Any]:
    """Return the JSON audit state of one depth row."""
    dev_eui, channel, when = key
    return {
        "dev_eui": dev_eui,
        "probe_channel": channel,
        "effective_from": _start_text(when),
        "depth_cm": depth_cm,
        "source_uri": source_uri,
    }


def sync_probe_depths(
    connection: Any, schema: str, depths: ProbeDepths, *, source_uri: str
) -> dict[str, Any]:
    """Insert new changes and update changed depths in one transaction.

    Args:
        connection: Open psycopg2-compatible connection.
        schema: Trusted live catalog schema name.
        depths: Validated depth record, normally from ``sensors/data/probe_depths.json``.
        source_uri: Name of the depth record, stored on each written row.

    Returns:
        Counts of inserted, updated, and unchanged changes, and the audit identities of
        rows that only the catalog has.
    """
    wanted = {
        (dev_eui, channel, when): cm for dev_eui, channel, when, cm in depths.change_rows()
    }
    inserted = updated = 0
    with connection, connection.cursor() as cursor:
        cursor.execute(_LOCK_QUERY.format(schema=schema))
        cursor.execute(_SELECT_QUERY.format(schema=schema))
        stored: dict[_Key, tuple[float, str]] = {
            (dev_eui, channel, when): (cm, source)
            for dev_eui, channel, when, cm, source in cursor.fetchall()
        }
        for key, depth_cm in wanted.items():
            previous = stored.get(key)
            if previous is not None and previous[0] == depth_cm:
                continue
            dev_eui, channel, when = key
            cursor.execute(
                _UPSERT_QUERY.format(schema=schema),
                (dev_eui, channel, when, depth_cm, source_uri),
            )
            _write_audit(
                cursor,
                schema,
                "probe_depth",
                _record_id(key),
                "probe_depth_inserted" if previous is None else "probe_depth_updated",
                _state(key, depth_cm, source_uri),
                None if previous is None else _state(key, *previous),
            )
            if previous is None:
                inserted += 1
            else:
                updated += 1
    return {
        "inserted": inserted,
        "updated": updated,
        "unchanged": len(wanted) - inserted - updated,
        "catalog_only": sorted(_record_id(key) for key in stored.keys() - wanted.keys()),
    }


__all__ = ["sync_probe_depths"]
