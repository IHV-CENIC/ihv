"""Inspect local sensor exports without changing source files or filling gaps.

The notebook calls this owner for chunked reads, quality flags, aggregation,
paired comparisons, and figures. UTC hours precede local daily aggregation.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from functools import lru_cache
import hashlib
import re

import numpy as np
import pandas as pd
import polars as pl

from .matric_response import decode_response
from .sensor_notebook_sources import (
    ATMOS41_DEVICE,
    decode_atmos41_response,
    sensor_notebook_spec,
)

TZ = "America/Los_Angeles"
RAW = "device_frmpayload_data_data_sum"
DIRECT = "device_frmpayload_data_datas_sum"
FLAG = "device_frmpayload_data_s_flag"
SOIL = re.compile(r"^device_frmpayload_data_(water|temp|conduct)_SOIL([1-4]?)$")
MATRIC_DEVICES = (
    "SDI-12-LS-US915-1",
    "SDI-12-LS-US915-2",
    "SDI-12-LS-US915-4",
    "SDI-12-LS-US915-5",
)
CC_SCALE_CHANGE = pd.Timestamp("2026-03-21T14:52:24.985849Z")
NUMERIC_ERRORS = {-9999.0, -9992.0, -327.68, 655.35}
WEATHER_CHANNELS = (
    "air_temperature_c",
    "relative_humidity_percent",
    "solar_w_m2",
    "wind_speed_m_s",
    "precipitation_mm",
)
REQUIRED = ("timestamp", "device_name", "measurement", "value")


@dataclass(frozen=True)
class CsvSelection:
    """Use inclusive start, exclusive stop, and AND-combined optional filters.

    An empty tuple includes all values. Dates must include a UTC offset.
    Polars streams selected rows to a new Parquet working file.
    """

    start: str = "2026-01-01T00:00:00-08:00"
    stop: str = "2026-09-01T00:00:00-07:00"
    blocks: tuple[str, ...] = ()
    devices: tuple[str, ...] = ()
    measurements: tuple[str, ...] = ()
    analysis_channels_only: bool = True

    def bounds(self) -> tuple[pd.Timestamp, pd.Timestamp]:
        """Validate the selection and return UTC endpoints."""
        start, stop = pd.Timestamp(self.start), pd.Timestamp(self.stop)
        if start.tzinfo is None or stop.tzinfo is None or stop <= start:
            raise ValueError("Use offset-aware dates with stop after start.")
        return start.tz_convert("UTC"), stop.tz_convert("UTC")


@dataclass
class CsvDataset:
    """Retain selected source rows, full-file channel counts, and a read receipt."""

    raw: pl.LazyFrame
    inventory: pd.DataFrame
    receipt: dict[str, object]


def sha256_file(path: Path) -> str:
    """Hash file bytes in bounded blocks. This performs a separate full-file read."""
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def _numeric_contracts() -> dict[str, tuple[str, str]]:
    contracts = {}
    for kind in ("em500", "sensecap"):
        for measurement, label in sensor_notebook_spec(kind, "unused").measurement_labels:
            unit = (
                "C"
                if label.endswith("temperature_c")
                else {
                    "co2_ppm": "ppm",
                    "relative_humidity_percent": "%",
                    "pressure_hpa": "hPa",
                }[label]
            )
            contracts[measurement] = (label, unit)
    return contracts


NUMERIC = _numeric_contracts()


def to_pandas(frame: pl.LazyFrame, *, limit: int | None = 200) -> pd.DataFrame:
    """Collect a bounded preview, or a small aggregate with explicit limit=None."""
    data = (frame.limit(limit) if limit is not None else frame).collect(engine="streaming")
    return pd.DataFrame(data.to_dict(as_series=False))


def scan_sensor_csv(path: Path) -> pl.LazyFrame:
    """Normalize native CSV rows lazily, retaining raw values and timestamp text."""
    raw = pl.scan_csv(path, infer_schema_length=0)
    columns = raw.collect_schema().names()
    if not set(REQUIRED).issubset(columns):
        raise ValueError(f"CSV must contain columns: {', '.join(REQUIRED)}")
    for name in ("block", "slope", "source_tags_json", "value_type"):
        if name not in columns:
            raw = raw.with_columns(pl.lit("").alias(name))
        else:
            raw = raw.with_columns(pl.col(name).fill_null(""))
    raw = raw.with_columns(
        pl.col("timestamp")
        .str.to_datetime(time_zone="UTC", time_unit="ns", strict=False)
        .alias("time")
    )
    return raw


def inventory_sensor_rows(raw: pl.LazyFrame) -> pd.DataFrame:
    """Count every native source channel before applying analysis filters."""
    return to_pandas(
        raw.group_by("device_name", "measurement", "block", "slope")
        .agg(
            pl.len().alias("rows"),
            pl.col("time").min().alias("first_utc"),
            pl.col("time").max().alias("last_utc"),
            pl.col("time").null_count().alias("invalid_timestamps"),
        )
        .sort("device_name", "measurement"),
        limit=None,
    )


def select_sensor_rows(raw: pl.LazyFrame, selection: CsvSelection) -> pl.LazyFrame:
    """Apply date and channel contracts identically to CSV and Parquet inputs."""
    start, stop = selection.bounds()
    mask = (pl.col("time") >= start.to_pydatetime()) & (pl.col("time") < stop.to_pydatetime())
    for column, values in (
        ("block", selection.blocks),
        ("device_name", selection.devices),
        ("measurement", selection.measurements),
    ):
        if values:
            mask &= pl.col(column).is_in(values)
    if selection.analysis_channels_only:
        supported = (
            pl.col("measurement").str.contains(SOIL.pattern)
            | (pl.col("measurement") == FLAG)
            | pl.col("measurement").is_in(list(NUMERIC))
        )
        supported |= pl.col("device_name").is_in(MATRIC_DEVICES) & pl.col("measurement").is_in(
            [RAW, DIRECT]
        )
        supported |= (pl.col("device_name") == ATMOS41_DEVICE) & (pl.col("measurement") == RAW)
        mask &= supported
    return raw.filter(mask)


def read_sensor_csv(path: Path, selection: CsvSelection, *, working_path: Path) -> CsvDataset:
    """Inventory the full CSV and stream a filtered copy to a new working file.

    Existing files are never replaced. Native values and tags remain in the copy.
    The read requires two scans. No database connection or credentials are used.
    """
    path = path.expanduser().resolve()
    start, stop = selection.bounds()
    before = path.stat()
    if working_path.exists() or working_path.resolve() == path:
        raise FileExistsError("Choose a new working file. Existing files cannot be replaced.")
    raw = scan_sensor_csv(path)
    inventory = inventory_sensor_rows(raw)
    working_path.parent.mkdir(parents=True, exist_ok=True)
    select_sensor_rows(raw, selection).sink_parquet(
        working_path, compression="zstd", engine="streaming"
    )
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise RuntimeError(
            "Source CSV changed during the read. Discard the working file and run again."
        )
    selected = pl.scan_parquet(working_path)
    count = selected.select(pl.len()).collect().item()
    if not count:
        raise ValueError("No selected observations. Check dates and filters.")
    return CsvDataset(
        selected,
        inventory,
        {
            "source": str(path),
            "bytes": before.st_size,
            "mtime_ns": before.st_mtime_ns,
            "rows_scanned": int(inventory.rows.sum()),
            "rows_selected": count,
            "invalid_timestamps": int(inventory.invalid_timestamps.sum()),
            "source_stat_unchanged": True,
            "start_utc": start.isoformat(),
            "stop_utc": stop.isoformat(),
            "working_file": str(working_path.resolve()),
        },
    )


def _matric_fields(raw: str, device: str, time: pd.Timestamp) -> dict[str, object]:
    reading = decode_response(raw)
    result: dict[str, object] = {
        "matric_potential_kpa": np.nan,
        "matric_temperature_c": np.nan,
        "matric_temperature_estimate_c": np.nan,
        "temperature_second_field_raw": np.nan,
        "potential_quality": "parse_rejected",
        "temperature_quality": "parse_rejected",
        "checksum_status": "unavailable",
    }
    if reading is None:
        return result
    result.update(
        matric_potential_kpa=reading.potential_kpa,
        temperature_second_field_raw=reading.temperature_raw,
        potential_quality="reported_kpa_calibration_unverified",
        checksum_status=reading.checksum_status,
    )
    # Historic Cc fields are unit-unconfirmed and lack fractional temperature digits.
    early = device == "SDI-12-LS-US915-2" and bool(
        re.fullmatch(r"-?\d+\.\d{4} \d+", raw.strip())
    )
    if early:
        result["potential_quality"] = "early_first_field_assumed_kpa"
        token = raw.strip().split()[-1]
        result["temperature_quality"] = (
            "F_like_unconfirmed" if time < CC_SCALE_CHANGE else "C_like_unconfirmed"
        )
        if len(token) > 1:
            result["matric_temperature_estimate_c"] = (
                (reading.temperature_raw - 32) * 5 / 9
                if time < CC_SCALE_CHANGE
                else reading.temperature_raw
            )
        return result
    # Only a fractional numeric second field supplies a complete temperature.
    token = reading.temperature_text
    if re.fullmatch(r"\d", token):
        result["temperature_quality"] = "one_digit_prefix_unrecoverable"
    elif "." not in token or token.endswith("."):
        result["temperature_quality"] = "numeric_prefix_fraction_missing"
        result["matric_temperature_estimate_c"] = reading.temperature_raw
    else:
        result["temperature_quality"] = "complete_numeric_C_supported"
        result["matric_temperature_c"] = reading.temperature_raw
        result["matric_temperature_estimate_c"] = reading.temperature_raw
    return result


@lru_cache(maxsize=100_000)
def _cached_matric(raw: str, device: str, before_scale_change: bool) -> dict[str, object]:
    time = (
        CC_SCALE_CHANGE - pd.Timedelta(seconds=1) if before_scale_change else CC_SCALE_CHANGE
    )
    return _matric_fields(raw, device, time)


CORE = [
    "time",
    "device_name",
    "block",
    "slope",
    "measurement",
    "value",
    "source_rows",
    "valid_key",
    "channel",
    "unit",
    "number",
    "quality",
    "checksum_status",
    "accepted_value",
]


def decode_observations(raw: pl.LazyFrame) -> pl.LazyFrame:
    """Decode channels and flag faults without loading all observations into Pandas.

    Response aliases and native tag copies collapse to an exact logical key.
    Conflicting values or location metadata have no accepted value.
    """
    logical = raw.with_columns(
        pl.when(
            pl.col("device_name").is_in(MATRIC_DEVICES) & (pl.col("measurement") == DIRECT)
        )
        .then(pl.lit(RAW))
        .otherwise(pl.col("measurement"))
        .alias("measurement")
    )
    logical = (
        logical.group_by("device_name", "measurement", "time")
        .agg(
            pl.col("value").first(),
            pl.col("block").first(),
            pl.col("slope").first(),
            pl.col("value").n_unique().alias("value_versions"),
            pl.col("block").n_unique().alias("block_versions"),
            pl.col("slope").n_unique().alias("slope_versions"),
            pl.len().alias("source_rows"),
        )
        .with_columns(
            (
                (pl.col("value_versions") == 1)
                & (pl.col("block_versions") == 1)
                & (pl.col("slope_versions") == 1)
            ).alias("valid_key")
        )
    )
    bad = (
        logical.filter(
            (pl.col("measurement") == FLAG)
            & (~pl.col("valid_key") | (pl.col("value").cast(pl.Float64, strict=False) == 0))
        )
        .select("device_name", "time")
        .with_columns(pl.lit(True).alias("sensor_fault"))
    )
    numeric = (
        logical.filter(
            pl.col("measurement").str.contains(SOIL.pattern)
            | pl.col("measurement").is_in(list(NUMERIC))
        )
        .join(bad, on=["device_name", "time"], how="left")
        .with_columns(pl.col("value").cast(pl.Float64, strict=False).alias("number"))
    )
    # Exact contracts make units explicit. Soil probe suffixes stay separate.
    channel = pl.col("measurement").replace_strict(
        {m: c for m, (c, _) in NUMERIC.items()}, default=pl.col("measurement")
    )
    unit = pl.col("measurement").replace_strict(
        {m: u for m, (_, u) in NUMERIC.items()}, default=pl.lit("")
    )
    for kind, label, soil_unit in (
        ("water", "soil_water", "% VWC"),
        ("temp", "soil_temperature", "C"),
        ("conduct", "soil_conductivity", "uS/cm"),
    ):
        match = pl.col("measurement").str.contains(
            rf"^device_frmpayload_data_{kind}_SOIL[1-4]?$"
        )
        probe = pl.col("measurement").str.extract(r"SOIL([1-4])$", 1).fill_null("1")
        channel = (
            pl.when(match)
            .then(pl.concat_str([pl.lit(label + "_probe"), probe]))
            .otherwise(channel)
        )
        unit = pl.when(match).then(pl.lit(soil_unit)).otherwise(unit)
    numeric = numeric.with_columns(channel.alias("channel"), unit.alias("unit"))
    valid = (
        pl.col("number").is_finite()
        & ~pl.col("number").is_in(list(NUMERIC_ERRORS))
        & pl.col("sensor_fault").is_null()
        & (
            ~pl.col("channel").str.starts_with("soil_water")
            | pl.col("number").is_between(0, 100)
        )
    ).fill_null(False)
    numeric = numeric.with_columns(
        pl.when(valid)
        .then(pl.lit("reported_numeric"))
        .otherwise(pl.lit("invalid_numeric_or_fault"))
        .alias("quality"),
        pl.lit("not_applicable").alias("checksum_status"),
        pl.when(valid & pl.col("valid_key"))
        .then(pl.col("number"))
        .otherwise(None)
        .alias("accepted_value"),
    )
    frames = [numeric.select(CORE)]
    fields = {
        "matric_potential_kpa": pl.Float64,
        "matric_temperature_c": pl.Float64,
        "matric_temperature_estimate_c": pl.Float64,
        "temperature_second_field_raw": pl.Float64,
        "potential_quality": pl.String,
        "temperature_quality": pl.String,
        "checksum_status": pl.String,
    }
    matric = (
        logical.filter(
            pl.col("device_name").is_in(MATRIC_DEVICES) & (pl.col("measurement") == RAW)
        )
        .with_columns(
            pl.struct("value", "device_name", "time")
            .map_elements(
                lambda row: _cached_matric(
                    row["value"],
                    row["device_name"],
                    row["time"] < CC_SCALE_CHANGE.to_pydatetime(),
                ),
                return_dtype=pl.Struct(fields),
            )
            .alias("decoded")
        )
        .unnest("decoded")
    )
    for name in (
        "matric_potential_kpa",
        "matric_temperature_c",
        "matric_temperature_estimate_c",
        "temperature_second_field_raw",
    ):
        quality = "potential_quality" if name.endswith("kpa") else "temperature_quality"
        frame = matric.with_columns(
            pl.lit(name).alias("channel"),
            pl.lit(
                "kPa" if name.endswith("kpa") else ("raw" if name.endswith("raw") else "C")
            ).alias("unit"),
            pl.col(name).alias("number"),
            pl.col(quality).alias("quality"),
            pl.when(pl.col("valid_key") & pl.col(name).is_finite())
            .then(pl.col(name))
            .otherwise(None)
            .alias("accepted_value"),
        )
        frames.append(frame.select(CORE))
    weather = (
        logical.filter(
            (pl.col("device_name") == ATMOS41_DEVICE) & (pl.col("measurement") == RAW)
        )
        .with_columns(
            pl.col("value")
            .map_elements(
                lambda value: {
                    name: decode_atmos41_response(value).get(name) for name in WEATHER_CHANNELS
                },
                return_dtype=pl.Struct({name: pl.Float64 for name in WEATHER_CHANNELS}),
            )
            .alias("decoded")
        )
        .unnest("decoded")
    )
    for name, weather_unit in zip(WEATHER_CHANNELS, ("C", "%", "W/m2", "m/s", "mm")):
        frame = weather.with_columns(
            pl.lit(name).alias("channel"),
            pl.lit(weather_unit).alias("unit"),
            pl.col(name).alias("number"),
            pl.lit("decoded_ATMOS_or_missing_field").alias("quality"),
            pl.lit("not_applicable").alias("checksum_status"),
            pl.when(pl.col("valid_key") & pl.col(name).is_finite())
            .then(pl.col(name))
            .otherwise(None)
            .alias("accepted_value"),
        )
        frames.append(frame.select(CORE))
    return pl.concat(frames).with_columns(
        pl.when(~pl.col("valid_key"))
        .then(pl.lit("conflicting_exact_key"))
        .otherwise(pl.col("quality"))
        .alias("quality"),
        pl.concat_str("device_name", "channel", separator="::").alias("series"),
    )


def _join_metadata(values: pd.Series) -> str:
    """Retain every metadata value for one channel in sorted order."""
    return " | ".join(sorted(set(values)))


def aggregate_channels(
    observations: pl.LazyFrame, selection: CsvSelection, *, minimum_daily_hours: int = 18
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return hourly values, daily values, daily observed hours, and series metadata.

    Clock-hour bins are [h, h+1h). Daily values use local calendar dates.
    Rainfall sums unique accepted interval reports. Other channels use medians.
    """
    if not 1 <= minimum_daily_hours <= 24:
        raise ValueError("Minimum daily hours must be between 1 and 24.")
    work = observations.with_columns(pl.col("time").dt.truncate("1h").alias("hour"))
    grouped = work.group_by("hour", "series").agg(
        pl.when(pl.col("channel").first() == "precipitation_mm")
        .then(
            pl.when(pl.col("accepted_value").count() > 0)
            .then(pl.col("accepted_value").sum())
            .otherwise(None)
        )
        .otherwise(pl.col("accepted_value").median())
        .alias("number")
    )
    values = to_pandas(grouped, limit=None)
    if values.empty:
        raise ValueError("No supported channels. Check the selection.")
    values["hour"] = pd.to_datetime(values.hour, utc=True)
    hourly = values.pivot(index="hour", columns="series", values="number").sort_index()
    start, stop = selection.bounds()
    # Include boundary hours for partial-hour selections and retain empty interior bins.
    grid = pd.date_range(start.floor("h"), stop.ceil("h"), freq="h", inclusive="left")
    hourly = hourly.reindex(grid).tz_convert(TZ)
    coverage = hourly.resample("D").count()
    daily = hourly.resample("D").median()
    rain_columns = [str(c) for c in hourly if str(c).endswith("::precipitation_mm")]
    if rain_columns:
        daily[rain_columns] = hourly[rain_columns].resample("D").sum(min_count=1)
    daily = daily.where(coverage >= minimum_daily_hours)
    metadata = to_pandas(
        observations.select(
            "series", "device_name", "channel", "unit", "block", "slope"
        ).unique(),
        limit=None,
    )
    # Conflicting metadata remains visible rather than silently choosing a block.
    metadata = metadata.groupby("series").agg(_join_metadata).reindex(hourly.columns)
    return hourly, daily, coverage, metadata


def gap_table(hourly: pd.DataFrame, *, minimum_hours: int = 2) -> pd.DataFrame:
    """List consecutive missing runs, including selection edges, for each series."""
    records = []
    for column in hourly:
        missing = hourly[column].isna()
        runs = missing.ne(missing.shift()).cumsum()
        for _, run in missing[missing].groupby(runs[missing]):
            if len(run) >= minimum_hours:
                records.append(
                    {
                        "series": column,
                        "start": run.index[0],
                        "stop_exclusive": run.index[-1] + pd.Timedelta(hours=1),
                        "missing_hours": len(run),
                    }
                )
    return pd.DataFrame(
        records, columns=["series", "start", "stop_exclusive", "missing_hours"]
    )


def paired_differences(hourly: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Compare simultaneous hours. Positive difference means A reads higher than B."""
    records = []
    for a, b in combinations(columns, 2):
        pair = hourly[[a, b]].dropna()
        difference = pair[a] - pair[b]
        records.append(
            {
                "A": a,
                "B": b,
                "paired_hours": len(pair),
                "median_A_minus_B": difference.median(),
                "median_absolute_difference": difference.abs().median(),
                "p10_difference": difference.quantile(0.1),
                "p90_difference": difference.quantile(0.9),
                "correlation": pair[a].corr(pair[b])
                if len(pair) >= 2 and pair[a].std() > 0 and pair[b].std() > 0
                else np.nan,
            }
        )
    return pd.DataFrame(records)


def drying_slopes(series: pd.Series, *, hours: int = 6, minimum_points: int = 4) -> pd.Series:
    """Fit each past-only hourly window against elapsed hours, retaining missing bins."""
    if not 2 <= minimum_points <= hours:
        raise ValueError("Use 2 <= minimum points <= window hours.")

    def slope(values: np.ndarray) -> float:
        valid = np.isfinite(values)
        x = np.arange(len(values), dtype=float)[valid]
        y = values[valid]
        return float(np.polyfit(x, y, 1)[0]) if len(y) >= minimum_points else np.nan

    return series.rolling(hours, min_periods=minimum_points).apply(slope, raw=True)


def threshold_summary(
    hourly: pd.DataFrame, thresholds: tuple[float, ...] = (-50, -150, -300, -500, -600)
) -> pd.DataFrame:
    """Count observed matric hours at or below each threshold, excluding missing hours."""
    records = []
    for column in hourly:
        if str(column).endswith("::matric_potential_kpa"):
            valid = hourly[column].dropna()
            for threshold in thresholds:
                records.append(
                    {
                        "series": column,
                        "threshold_kpa": threshold,
                        "observed_hours": len(valid),
                        "hours_at_or_below": int(valid.le(threshold).sum()),
                        "fraction_observed": valid.le(threshold).mean()
                        if len(valid)
                        else np.nan,
                        "zero_hours": int(valid.eq(0).sum()),
                    }
                )
    return pd.DataFrame(records)


def plot_channels(
    frame: pd.DataFrame, metadata: pd.DataFrame, columns: list[str], *, title: str, ylabel: str
):
    """Plot explicit series with gaps and return the figure for display or saving."""
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(12, 4), layout="constrained")
    for column in columns:
        row = metadata.loc[column]
        label = f"{row.device_name} / {row.channel} / {row.block} {row.slope}"
        ax.plot(frame.index, frame[column], label=label)
    ax.set(title=title, ylabel=ylabel, xlabel=f"Time ({TZ})")
    ax.grid(alpha=0.2)
    if columns:
        ax.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1))
    return fig


def plot_block(
    daily: pd.DataFrame, metadata: pd.DataFrame, block: str, *, threshold: float = -500
):
    """Show moisture, reported matric potential, and complete soil temperatures by block."""
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(3, 1, figsize=(13, 10), sharex=True, layout="constrained")
    specs = [
        ("soil_water", "% VWC"),
        ("matric_potential_kpa", "kPa"),
        ("soil_temperature", "C"),
    ]
    for ax, (channel, unit) in zip(axes, specs):
        chosen = metadata.index[
            metadata.block.eq(block) & metadata.channel.str.startswith(channel)
        ]
        for column in chosen:
            row = metadata.loc[column]
            label = f"{row.device_name} {row.channel} ({row.slope})"
            ax.plot(daily.index, daily[column], label=label)
        if channel == "soil_temperature" and block != "Cc":
            for name, style in (
                ("matric_temperature_estimate_c", "--"),
                ("matric_temperature_c", "-"),
            ):
                columns = metadata.index[metadata.block.eq(block) & metadata.channel.eq(name)]
                for column in columns:
                    ax.plot(
                        daily.index,
                        daily[column],
                        color="#b44335",
                        linestyle=style,
                        label=f"{metadata.loc[column, 'device_name']} {name}",
                    )
        if channel == "matric_potential_kpa" and len(chosen):
            ax.axhline(threshold, ls="--", color="grey", label=f"Reference {threshold:g} kPa")
        if not ax.lines:
            ax.text(
                0.5,
                0.5,
                "No selected channel in this block",
                transform=ax.transAxes,
                ha="center",
                va="center",
            )
            ax.set_yticks([])
        ax.set_ylabel(unit)
        ax.grid(alpha=0.2)
        if ax.lines:
            ax.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1))
    axes[0].set_title(f"{block}: daily medians of observed hourly values")
    axes[-1].set_xlabel(f"Date ({TZ}); gaps remain missing")
    return fig
