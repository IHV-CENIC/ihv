"""Define verified sensor source contracts for the public InfluxDB notebooks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal


ATMOS41_DEVICE = "SDI-12-LS-US915-3"
ATMOS41_RAW_MEASUREMENT = "device_frmpayload_data_data_sum"
ATMOS41_ERROR_CODES = frozenset({-9999.0, -9992.0, -9991.0, -9990.0})
_SIGNED_NUMBER_PATTERN = re.compile(r"[+-](?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
SensorNotebookKind = Literal["em500", "se01", "se0x", "sensecap", "atmos41"]

_SE0X_MEASUREMENT_LABELS = tuple(
    pair
    for index in range(1, 5)
    for pair in (
        (
            f"device_frmpayload_data_conduct_SOIL{index}",
            f"probe_{index}_conductivity_us_cm",
        ),
        (
            f"device_frmpayload_data_temp_SOIL{index}",
            f"probe_{index}_soil_temperature_c",
        ),
        (
            f"device_frmpayload_data_water_SOIL{index}",
            f"probe_{index}_soil_water_content_percent",
        ),
    )
)
_MEASUREMENT_LABELS_BY_KIND: dict[SensorNotebookKind, tuple[tuple[str, str], ...]] = {
    "em500": (
        ("device_frmpayload_data_co2", "co2_ppm"),
        ("device_frmpayload_data_humidity", "relative_humidity_percent"),
        ("device_frmpayload_data_pressure", "pressure_hpa"),
        ("device_frmpayload_data_temperature", "air_temperature_c"),
    ),
    "se01": (
        ("device_frmpayload_data_conduct_SOIL", "conductivity_us_cm"),
        ("device_frmpayload_data_temp_SOIL", "soil_temperature_c"),
        ("device_frmpayload_data_water_SOIL", "soil_water_content_percent"),
    ),
    "se0x": _SE0X_MEASUREMENT_LABELS,
    "sensecap": (
        ("device_frmpayload_data_messages_0_measurementValue", "air_temperature_c"),
        (
            "device_frmpayload_data_messages_1_measurementValue",
            "relative_humidity_percent",
        ),
        ("device_frmpayload_data_messages_2_measurementValue", "co2_ppm"),
    ),
    "atmos41": ((ATMOS41_RAW_MEASUREMENT, "raw_response"),),
}


@dataclass(frozen=True)
class SensorNotebookSpec:
    """Describe one notebook's verified InfluxDB source contract.

    Args:
        title: Human-readable chart title.
        device_names: Exact ``device_name`` tag values to query.
        measurement_labels: Pairs of source measurement and display column names.
    """

    title: str
    device_names: tuple[str, ...]
    measurement_labels: tuple[tuple[str, str], ...]

    @property
    def measurements(self) -> tuple[str, ...]:
        """Return exact source measurement names in query order."""
        return tuple(measurement for measurement, _label in self.measurement_labels)

    @property
    def labels(self) -> tuple[str, ...]:
        """Return notebook-facing display columns in query order."""
        return tuple(label for _measurement, label in self.measurement_labels)


def decode_atmos41_response(raw_response: object) -> dict[str, float]:
    """Decode the canonical ATMOS 41 Gen2 ``aR0!`` response fields.

    The field order and error-code handling match the deployed ThingsBoard
    normalizer. The Gen1 compatibility null value at position 14 is omitted.

    Args:
        raw_response: Raw ``data_data_sum`` value from InfluxDB.

    Returns:
        Parsed numeric measurements. Invalid or incomplete responses return an
        empty mapping.
    """
    tokens = _SIGNED_NUMBER_PATTERN.findall(str(raw_response))
    if len(tokens) < 17:
        return {}
    values = [float(token) for token in tokens]
    fields = {
        "solar_w_m2": values[0],
        "precipitation_mm": values[1],
        "lightning_strikes": values[2],
        "strike_distance_km": values[3],
        "wind_speed_m_s": values[4],
        "wind_direction_degrees": values[5],
        "gust_speed_m_s": values[6],
        "air_temperature_c": values[7],
        "vapor_pressure_kpa": values[8],
        "atmospheric_pressure_kpa": values[9],
        "humidity_sensor_temperature_c": values[11],
        "x_orientation_degrees": values[12],
        "y_orientation_degrees": values[13],
        "north_wind_speed_m_s": values[15],
        "east_wind_speed_m_s": values[16],
    }
    decoded = {
        name: value for name, value in fields.items() if value not in ATMOS41_ERROR_CODES
    }
    if values[10] not in ATMOS41_ERROR_CODES:
        decoded["relative_humidity_percent"] = round(values[10] * 100, 2)
    return decoded


def expand_atmos41_frame(frame: Any, *, raw_column: str = "raw_response") -> Any:
    """Append decoded ATMOS columns while retaining the raw evidence column."""
    import pandas as pd  # pyright: ignore[reportMissingImports]

    decoded = pd.DataFrame(frame[raw_column].map(decode_atmos41_response).tolist())
    return pd.concat([frame.reset_index(drop=True), decoded], axis=1)


def sensor_notebook_spec(
    kind: SensorNotebookKind,
    *device_names: str,
) -> SensorNotebookSpec:
    """Return one verified sensor-kind source contract.

    Args:
        kind: Supported sensor family whose measurements and labels should be selected.
        *device_names: Exact InfluxDB device tags. EM500 accepts any count; SE01, SE0X, and
            SenseCAP require one. SE0X defaults to ``SE0X-LS-1`` when omitted, while ATMOS 41
            owns its deployed block-I identity and accepts none.

    Returns:
        Source contract with stable title, device order, measurements, and display labels.

    Raises:
        ValueError: If the kind is unsupported or its device-name cardinality is invalid.

    Examples:
        >>> sensor_notebook_spec("se01", "SE01-LS-4").title
        'SE01-LS-4'
    """

    try:
        measurement_labels = _MEASUREMENT_LABELS_BY_KIND[kind]
    except KeyError as error:
        raise ValueError(f"unsupported sensor notebook kind: {kind}") from error

    resolved_device_names = tuple(device_names)
    if kind == "atmos41":
        if resolved_device_names:
            raise ValueError("atmos41 sensor notebook kind owns its device identity")
        resolved_device_names = (ATMOS41_DEVICE,)
        title = "ATMOS 41 at block I"
    elif kind == "em500":
        title = "EM500 CO2 sensors"
    else:
        if kind == "se0x" and not resolved_device_names:
            resolved_device_names = ("SE0X-LS-1",)
        if len(resolved_device_names) != 1:
            raise ValueError(f"{kind} sensor notebook kind requires one device name")
        title = resolved_device_names[0]

    return SensorNotebookSpec(
        title=title,
        device_names=resolved_device_names,
        measurement_labels=measurement_labels,
    )


__all__ = [
    "ATMOS41_DEVICE",
    "ATMOS41_RAW_MEASUREMENT",
    "SensorNotebookKind",
    "SensorNotebookSpec",
    "decode_atmos41_response",
    "expand_atmos41_frame",
    "sensor_notebook_spec",
]
