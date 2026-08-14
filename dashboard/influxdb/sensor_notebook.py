"""Shared, credential-safe runtime for the InfluxDB sensor notebooks."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


DEFAULT_URL = "https://nrp-thingsboard-influxdb.nrp-nautilus.io/public"
DEFAULT_ORG = "Iron Horse Vineyards"
DEFAULT_BUCKET = "ihv"
PUBLIC_READ_TOKEN = (
    "OwCwQWpExW00qoNKaGgt6bWvjbv8-D0E4FadTOEMk1WFmxqt5wrarWr13xV0TZWmKWWQZehgExdllCMImmD1GQ=="
)
ATMOS41_DEVICE = "SDI-12-LS-US915-3"
ATMOS41_RAW_MEASUREMENT = "device_frmpayload_data_data_sum"
ATMOS41_ERROR_CODES = frozenset({-9999.0, -9992.0, -9991.0, -9990.0})
_RANGE_PATTERN = re.compile(r"^-\d+[smhdw]$")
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


def build_flux_query(
    spec: SensorNotebookSpec,
    *,
    bucket: str = DEFAULT_BUCKET,
    range_start: str = "-1w",
) -> str:
    """Build the bounded Flux query shared by every sensor notebook.

    Args:
        spec: Exact device and measurement contract.
        bucket: InfluxDB bucket name.
        range_start: Relative Flux duration such as ``-1w``.

    Returns:
        Flux source that produces one pivoted table across the requested devices.

    Raises:
        ValueError: If the range or source contract is empty or unsafe.
    """
    if not _RANGE_PATTERN.fullmatch(range_start):
        raise ValueError(f"Unsupported InfluxDB range: {range_start}")
    if not spec.device_names or not spec.measurements:
        raise ValueError("Sensor notebook queries require devices and measurements")

    devices = json.dumps(list(spec.device_names))
    measurements = json.dumps(list(spec.measurements))
    return "\n".join(
        (
            f"from(bucket: {json.dumps(bucket)})",
            f"  |> range(start: {range_start})",
            '  |> filter(fn: (r) => r["_field"] == "value")',
            f'  |> filter(fn: (r) => contains(value: r["device_name"], set: {devices}))',
            f'  |> filter(fn: (r) => contains(value: r["_measurement"], set: {measurements}))',
            '  |> keep(columns: ["_time", "_value", "_measurement", "device_name"])',
            "  |> group()",
            '  |> pivot(rowKey: ["_time", "device_name"], '
            'columnKey: ["_measurement"], valueColumn: "_value")',
            '  |> sort(columns: ["_time", "device_name"])',
        )
    )


def load_sensor_frame(
    spec: SensorNotebookSpec,
    *,
    range_start: str = "-1w",
) -> Any:
    """Query one verified notebook source into a tidy Pandas DataFrame.

    The checked-in default token has read-only access to the public ``ihv``
    query route. ``INFLUXDB_TOKEN``, ``INFLUXDB_URL``, ``INFLUXDB_ORG``, and
    ``INFLUXDB_BUCKET`` may override the public defaults.

    Args:
        spec: Exact device and measurement contract.
        range_start: Relative Flux duration such as ``-1w``.

    Returns:
        Time-ordered Pandas DataFrame with display-friendly measurement columns.

    Raises:
        RuntimeError: If the query returns no rows.
    """
    import pandas as pd  # pyright: ignore[reportMissingImports]
    from influxdb_client import InfluxDBClient  # pyright: ignore[reportMissingImports]

    token = os.environ.get("INFLUXDB_TOKEN", PUBLIC_READ_TOKEN)

    bucket = os.environ.get("INFLUXDB_BUCKET", DEFAULT_BUCKET)
    query = build_flux_query(spec, bucket=bucket, range_start=range_start)
    with InfluxDBClient(
        url=os.environ.get("INFLUXDB_URL", DEFAULT_URL),
        token=token,
        org=os.environ.get("INFLUXDB_ORG", DEFAULT_ORG),
    ) as client:
        result = client.query_api().query_data_frame(query=query)

    frames = result if isinstance(result, list) else [result]
    nonempty = [frame for frame in frames if not frame.empty]
    if not nonempty:
        raise RuntimeError(f"InfluxDB returned no rows for {spec.title}")

    frame = pd.concat(nonempty, ignore_index=True)
    metadata_columns = ["result", "table", "_start", "_stop"]
    frame = frame.drop(columns=[name for name in metadata_columns if name in frame.columns])
    frame = frame.rename(columns=dict(spec.measurement_labels))
    frame["_time"] = pd.to_datetime(frame["_time"], utc=True)
    return frame.sort_values(["_time", "device_name"], ignore_index=True)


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


def plot_sensor_frame(
    frame: Any,
    *,
    title: str,
    columns: Sequence[str] | None = None,
) -> Any:
    """Plot numeric sensor columns with one line per device when needed."""
    import matplotlib.pyplot as plt  # pyright: ignore[reportMissingImports]
    import pandas as pd  # pyright: ignore[reportMissingImports]

    excluded = {"_time", "device_name", "raw_response"}
    selected = (
        list(columns)
        if columns is not None
        else [name for name in frame.columns if name not in excluded]
    )
    if not selected:
        raise ValueError("No sensor columns are available to plot")

    figure, axes = plt.subplots(
        len(selected),
        1,
        figsize=(16, max(4, len(selected) * 2.5)),
        sharex=True,
        squeeze=False,
    )
    multiple_devices = frame["device_name"].nunique() > 1
    for axis, column in zip(axes[:, 0], selected, strict=True):
        values = pd.to_numeric(frame[column], errors="coerce")
        plot_frame = frame.assign(_plot_value=values)
        if multiple_devices:
            pivoted = plot_frame.pivot_table(
                index="_time",
                columns="device_name",
                values="_plot_value",
            )
            pivoted.plot(ax=axis, legend=True)
        else:
            axis.plot(plot_frame["_time"], plot_frame["_plot_value"])
        axis.set_title(column)
        axis.grid(alpha=0.25)
    figure.suptitle(title)
    figure.tight_layout()
    return figure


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


def describe_source(spec: SensorNotebookSpec) -> Mapping[str, object]:
    """Return the non-secret source contract for notebook display."""
    return {
        "url": os.environ.get("INFLUXDB_URL", DEFAULT_URL),
        "org": os.environ.get("INFLUXDB_ORG", DEFAULT_ORG),
        "bucket": os.environ.get("INFLUXDB_BUCKET", DEFAULT_BUCKET),
        "device_names": spec.device_names,
        "measurements": spec.measurements,
    }


__all__ = [
    "ATMOS41_DEVICE",
    "ATMOS41_RAW_MEASUREMENT",
    "PUBLIC_READ_TOKEN",
    "SensorNotebookSpec",
    "atmos41_spec",
    "build_flux_query",
    "decode_atmos41_response",
    "describe_source",
    "em500_spec",
    "expand_atmos41_frame",
    "load_sensor_frame",
    "plot_sensor_frame",
    "se01_spec",
    "se0x_spec",
    "sensecap_spec",
]
