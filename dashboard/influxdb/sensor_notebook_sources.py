"""Define verified sensor source contracts for the public InfluxDB notebooks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


ATMOS41_DEVICE = "SDI-12-LS-US915-3"
ATMOS41_RAW_MEASUREMENT = "device_frmpayload_data_data_sum"
ATMOS41_ERROR_CODES = frozenset({-9999.0, -9992.0, -9991.0, -9990.0})
_SIGNED_NUMBER_PATTERN = re.compile(r"[+-](?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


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


def em500_spec(*device_names: str) -> SensorNotebookSpec:
    """Return the verified Milesight EM500 CO2 notebook contract."""
    return SensorNotebookSpec(
        title="EM500 CO2 sensors",
        device_names=tuple(device_names),
        measurement_labels=(
            ("device_frmpayload_data_co2", "co2_ppm"),
            ("device_frmpayload_data_humidity", "relative_humidity_percent"),
            ("device_frmpayload_data_pressure", "pressure_hpa"),
            ("device_frmpayload_data_temperature", "air_temperature_c"),
        ),
    )


def se01_spec(device_name: str) -> SensorNotebookSpec:
    """Return the verified single-probe Dragino SE01 notebook contract."""
    return SensorNotebookSpec(
        title=device_name,
        device_names=(device_name,),
        measurement_labels=(
            ("device_frmpayload_data_conduct_SOIL", "conductivity_us_cm"),
            ("device_frmpayload_data_temp_SOIL", "soil_temperature_c"),
            ("device_frmpayload_data_water_SOIL", "soil_water_content_percent"),
        ),
    )


def se0x_spec(device_name: str = "SE0X-LS-1") -> SensorNotebookSpec:
    """Return the verified four-probe Dragino SE0X notebook contract."""
    labels: list[tuple[str, str]] = []
    for index in range(1, 5):
        labels.extend(
            (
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
    return SensorNotebookSpec(
        title=device_name,
        device_names=(device_name,),
        measurement_labels=tuple(labels),
    )


def sensecap_spec(device_name: str) -> SensorNotebookSpec:
    """Return the verified SenseCAP S2103 measurement-ID mapping."""
    return SensorNotebookSpec(
        title=device_name,
        device_names=(device_name,),
        measurement_labels=(
            ("device_frmpayload_data_messages_0_measurementValue", "air_temperature_c"),
            (
                "device_frmpayload_data_messages_1_measurementValue",
                "relative_humidity_percent",
            ),
            ("device_frmpayload_data_messages_2_measurementValue", "co2_ppm"),
        ),
    )


def atmos41_spec() -> SensorNotebookSpec:
    """Return the verified block-I ATMOS 41 raw-series contract."""
    return SensorNotebookSpec(
        title="ATMOS 41 at block I",
        device_names=(ATMOS41_DEVICE,),
        measurement_labels=((ATMOS41_RAW_MEASUREMENT, "raw_response"),),
    )


__all__ = [
    "ATMOS41_DEVICE",
    "ATMOS41_RAW_MEASUREMENT",
    "SensorNotebookSpec",
    "atmos41_spec",
    "decode_atmos41_response",
    "em500_spec",
    "expand_atmos41_frame",
    "se01_spec",
    "se0x_spec",
    "sensecap_spec",
]
