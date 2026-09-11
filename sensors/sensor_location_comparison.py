"""Compare dashboard device coordinates with canonical GIS sensor rows."""

from __future__ import annotations

from collections.abc import Sequence

from GIS.scripts.coordinate_parsing import parse_first_canonical_coordinate_pair


_Location = tuple[float | None, float | None]
_LocationMismatch = tuple[
    str,
    float | None,
    float | None,
    float | None,
    float | None,
    str,
]


def compare_locations(
    by_device: dict[str, dict[str, object]],
    csv_rows: Sequence[dict[str, str]],
) -> tuple[list[str], list[_LocationMismatch]]:
    """Compare canonical locations by device name first and immutable dev-eui second.

    Args:
        by_device: Dashboard location records keyed by canonical device name.
        csv_rows: GIS sensor-sheet rows containing names, EUIs, and PostGIS coordinates.

    Returns:
        Device names absent from the GIS sheet and coordinate mismatch records in dashboard
        order.
    """

    csv_by_name, csv_by_eui = _csv_locations_by_identity(csv_rows)
    mismatches: list[_LocationMismatch] = []
    missing_in_csv: list[str] = []
    for dev_name, info in by_device.items():
        csv_location = _resolve_csv_location(
            dev_name,
            info,
            csv_by_name=csv_by_name,
            csv_by_eui=csv_by_eui,
        )
        if csv_location is None:
            missing_in_csv.append(dev_name)
            continue
        mismatch = _location_mismatch(dev_name, info, csv_location)
        if mismatch is not None:
            mismatches.append(mismatch)
    return missing_in_csv, mismatches


def _csv_locations_by_identity(
    csv_rows: Sequence[dict[str, str]],
) -> tuple[dict[str, _Location], dict[str, _Location]]:
    """Index GIS coordinates by canonical name and first-seen immutable EUI.

    Args:
        csv_rows: GIS sensor-sheet rows to index.

    Returns:
        Name and normalized EUI indexes preserving the established duplicate precedence.
    """

    csv_by_name: dict[str, _Location] = {}
    csv_by_eui: dict[str, _Location] = {}
    for row in csv_rows:
        name = row.get("Device Name", "").strip()
        dev_eui = row.get("euid", "").strip().lower()
        coordinates = parse_first_canonical_coordinate_pair(row.get("PostGIS coords", ""))
        location = coordinates if coordinates is not None else (None, None)
        if name:
            csv_by_name[name] = location
        if dev_eui:
            csv_by_eui.setdefault(dev_eui, location)
    return csv_by_name, csv_by_eui


def _resolve_csv_location(
    dev_name: str,
    info: dict[str, object],
    *,
    csv_by_name: dict[str, _Location],
    csv_by_eui: dict[str, _Location],
) -> _Location | None:
    """Resolve one dashboard device by canonical name, then immutable EUI.

    Args:
        dev_name: Dashboard device name.
        info: Dashboard device record containing its optional EUI.
        csv_by_name: GIS locations keyed by canonical device name.
        csv_by_eui: GIS locations keyed by normalized immutable EUI.

    Returns:
        Matching GIS location, or ``None`` when the device is absent from both indexes.
    """

    csv_location = csv_by_name.get(dev_name)
    if csv_location is not None:
        return csv_location
    dev_eui = str(info.get("dev_eui") or "").strip().lower()
    return csv_by_eui.get(dev_eui) if dev_eui else None


def _location_mismatch(
    dev_name: str,
    info: dict[str, object],
    csv_location: _Location,
) -> _LocationMismatch | None:
    """Describe one coordinate disagreement without coercing arbitrary values.

    Args:
        dev_name: Dashboard device name used in the mismatch record.
        info: Dashboard location record.
        csv_location: Resolved GIS latitude and longitude.

    Returns:
        Stable mismatch tuple, or ``None`` when both sources agree or both omit coordinates.
    """

    csv_lat, csv_lon = csv_location
    lat = _optional_float(info.get("latitude"))
    lon = _optional_float(info.get("longitude"))
    if csv_lat is None or csv_lon is None:
        if lat is not None or lon is not None:
            return dev_name, lat, lon, csv_lat, csv_lon, "CSV missing coords"
        return None
    if lat is None or lon is None:
        return dev_name, lat, lon, csv_lat, csv_lon, "Block map missing coords"
    if abs(lat - csv_lat) > 1e-6 or abs(lon - csv_lon) > 1e-6:
        return dev_name, lat, lon, csv_lat, csv_lon, "Mismatch"
    return None


def _optional_float(value: object) -> float | None:
    """Return numeric coordinates without accepting arbitrary object coercion."""

    return float(value) if isinstance(value, (int, float)) else None


__all__ = ["compare_locations"]
