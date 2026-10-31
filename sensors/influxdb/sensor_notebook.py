"""Shared, credential-safe runtime for the InfluxDB sensor notebooks."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping, Sequence
from typing import Any

from sensors.influxdb import sensor_notebook_sources as _sources


DEFAULT_URL = "https://nrp-thingsboard-influxdb.nrp-nautilus.io/primary"
DEFAULT_ORG = "Iron Horse Vineyards"
DEFAULT_BUCKET = "ihv"
_RANGE_PATTERN = re.compile(r"^-\d+[smhdw]$")


def build_flux_query(
    spec: _sources.SensorNotebookSpec,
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
    spec: _sources.SensorNotebookSpec,
    *,
    range_start: str = "-1w",
) -> Any:
    """Query one verified notebook source into a tidy Pandas DataFrame.

    Named-device observations require an explicitly supplied personal ``INFLUXDB_TOKEN``.
    Public callers use :mod:`sensors.influxdb.public_client` instead. The URL, organization,
    and bucket can be selected with the other ``INFLUXDB_*`` settings.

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

    token = os.environ.get("INFLUXDB_TOKEN")
    if not token:
        raise RuntimeError(
            "Named-device queries require a personal INFLUXDB_TOKEN. "
            "Use the public export notebook for sanitized readings."
        )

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


def describe_source(spec: _sources.SensorNotebookSpec) -> Mapping[str, object]:
    """Return the non-secret source contract for notebook display."""
    return {
        "url": os.environ.get("INFLUXDB_URL", DEFAULT_URL),
        "org": os.environ.get("INFLUXDB_ORG", DEFAULT_ORG),
        "bucket": os.environ.get("INFLUXDB_BUCKET", DEFAULT_BUCKET),
        "device_names": spec.device_names,
        "measurements": spec.measurements,
    }


__all__ = [
    "build_flux_query",
    "describe_source",
    "load_sensor_frame",
    "plot_sensor_frame",
]
