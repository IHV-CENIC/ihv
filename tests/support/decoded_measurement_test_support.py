"""Read one decoded public measurement as a bare scalar for decoder tests."""

from __future__ import annotations

from sensors.influxdb.public_api.decoded_measurements import decode_reading


def decode_value(measurement: str, raw: str) -> float | None:
    """Return the decoded value of one raw packet, or ``None`` when the API omits it.

    Args:
        measurement: Public measurement name such as ``matric_potential_kpa``.
        raw: Raw sensor response text.

    Returns:
        The finite decoded value, or ``None`` for malformed packets and sensor faults.
    """
    reading = decode_reading(measurement, raw)
    return None if reading is None else reading.value
