"""Harden live Dragino decoders against invalid ports and sentinel telemetry.

Soil profiles pair their exact source anchor with the JavaScript object that owns
DS18B20 readings. Both use the same idempotent sentinel guard.
"""

from __future__ import annotations


_SDI_PROFILE_NAMES = {"SDI-12-LS", "SDI-12-LS-Apogee"}
_DECODE_UPLINK_OPEN = "function decodeUplink(input) {"
_SDI_PORT_GUARD_MARKER = "// IHV: only decode documented live-data and status ports."
_SDI_PORT_GUARD = f"""{_DECODE_UPLINK_OPEN}
    {_SDI_PORT_GUARD_MARKER}
    if (input.fPort !== 2 && input.fPort !== 5 && input.fPort !== 100) {{
        return {{ data: {{}} }};
    }}"""
_SDI_BATTERY_ASSIGNMENT = "decode.BatV= ((bytes[0]<<8 | bytes[1])&0x7FFF)/1000;"
_SDI_BATTERY_ASSIGNMENT_COMPACT = "decode.BatV=((bytes[0]<<8 | bytes[1])&0x7FFF)/1000;"
_SDI_BATTERY_GUARD_MARKER = "// IHV: 7.2 V is an observed invalid battery sentinel."
_SOIL_SENTINEL_MARKER = "// IHV: omit the disconnected DS18B20 sentinel at the source."
_SOIL_TEMPERATURE_PROFILES = {
    "SE01-LS": (
        "decode",
        "decode.temp_DS18B20=Number((value/10).toFixed(2));//DS18B20,temperature",
    ),
    "SE0X-LS": (
        "data",
        "data.temp_DS18B20=Number((value/10).toFixed(2));//DS18B20,temperature",
    ),
}


def harden_dragino_codec(profile_name: str, script: str) -> tuple[str, tuple[str, ...]]:
    """Return a profile decoder with idempotent source-level telemetry guards.

    Args:
        profile_name: Exact live ChirpStack profile name.
        script: Current complete JavaScript codec source.

    Returns:
        Patched source and stable names of newly applied guards.

    Raises:
        ValueError: If the profile or one of its reviewed source anchors changed.
    """

    if profile_name in _SDI_PROFILE_NAMES:
        return _harden_sdi12(script)
    soil_profile = _SOIL_TEMPERATURE_PROFILES.get(profile_name)
    if soil_profile is not None:
        target, assignment = soil_profile
        return _harden_soil_temperature(script, assignment=assignment, target=target)
    raise ValueError(f"unsupported Dragino profile: {profile_name}")


def _harden_sdi12(script: str) -> tuple[str, tuple[str, ...]]:
    """Add the SDI-12 decoder guards, leaving guards already present alone.

    Each guard is detected by its own marker, so running the hardening twice is safe
    and an operator can apply a later guard without reverting an earlier one. A missing
    or repeated insertion point fails, because the vendor decoder changed shape and a
    blind edit could break decoding for the live fleet.

    Args:
        script: Vendor decoder source.

    Returns:
        The hardened decoder and the names of the guards this call added.

    Raises:
        ValueError: If an expected insertion point is absent or not unique.
    """

    changes: list[str] = []
    hardened = script
    if _SDI_PORT_GUARD_MARKER not in hardened:
        if hardened.count(_DECODE_UPLINK_OPEN) != 1:
            raise ValueError("SDI-12 decodeUplink boundary changed")
        hardened = hardened.replace(_DECODE_UPLINK_OPEN, _SDI_PORT_GUARD, 1)
        changes.append("documented-fport-allowlist")

    if _SDI_BATTERY_GUARD_MARKER not in hardened:
        assignment = next(
            (
                candidate
                for candidate in (
                    _SDI_BATTERY_ASSIGNMENT,
                    _SDI_BATTERY_ASSIGNMENT_COMPACT,
                )
                if candidate in hardened
            ),
            None,
        )
        if assignment is None:
            raise ValueError("SDI-12 BatV decoder boundary changed")
        guard = f"""{assignment}
      {_SDI_BATTERY_GUARD_MARKER}
      if (decode.BatV === 7.2) {{
        delete decode.BatV;
      }}"""
        hardened = hardened.replace(assignment, guard, 1)
        changes.append("batv-7.2-sentinel")
    return hardened, tuple(changes)


def _harden_soil_temperature(
    script: str,
    *,
    assignment: str,
    target: str,
) -> tuple[str, tuple[str, ...]]:
    """Replace the DS18B20 disconnected sentinel with an availability flag.

    The vendor decoder reports a disconnected probe as a real temperature, which reads
    downstream as a valid observation. The guard reports availability instead.

    Args:
        script: Vendor decoder source.
        assignment: Exact assignment statement the guard replaces.
        target: Replacement statement.

    Returns:
        The hardened decoder and the names of the guards this call added.

    Raises:
        ValueError: If the assignment is absent or not unique.
    """

    if _SOIL_SENTINEL_MARKER in script:
        return script, ()
    if script.count(assignment) != 1:
        raise ValueError("Dragino DS18B20 decoder boundary changed")
    guard = f"""{assignment}
  {_SOIL_SENTINEL_MARKER}
  if ({target}.temp_DS18B20 === 327.6) {{
    delete {target}.temp_DS18B20;
    {target}.externalTemperatureSensorAvailable = false;
  }} else {{
    {target}.externalTemperatureSensorAvailable = true;
  }}"""
    return script.replace(assignment, guard, 1), ("ds18b20-327.6-sentinel",)


__all__ = ["harden_dragino_codec"]
