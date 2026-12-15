"""Decode native sensor rows into canonical channels with explicit quality flags.

The cache calls this owner for each complete UTC-day partition. Direct analysis
callers can decode an unpartitioned selection through the same interface.
Source selection and statistical summaries belong to ``sensor_csv_analysis``.
"""

from functools import lru_cache
import re

import numpy as np
import pandas as pd
import polars as pl

from sensors.influxdb.matric_response import decode_response, has_early_cc_pair_shape
from sensors.influxdb.sensor_notebook_sources import ATMOS41_DEVICE, decode_atmos41_response
from sensors.influxdb.sensor_csv_analysis import (
    RAW,
    DIRECT,
    FLAG,
    SOIL,
    MATRIC_DEVICES,
    NUMERIC,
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


def _weather_fields(raw: str) -> dict[str, float | None]:
    """Decode one ATMOS response and select canonical CSV weather channels.

    Missing and rejected fields remain null. Channel order follows ``WEATHER_CHANNELS``.
    """
    decoded = decode_atmos41_response(raw)
    return {name: decoded.get(name) for name in WEATHER_CHANNELS}


def _matric_fields(raw: str, device: str, time: pd.Timestamp) -> dict[str, object]:
    """Decode one matric response while retaining raw values and temperature limits.

    Early Cc integer temperatures remain unit-unconfirmed estimates. Complete
    fractional temperatures use a separate channel. Rejected responses retain
    parse-rejected quality flags and missing numeric values.

    Args:
        raw: Native response text, including framing and checksum characters.
        device: Device name used to identify the historical Cc format.
        time: Observation timestamp used to select the historical scale assumption.

    Returns:
        Potential, complete and estimated temperature, raw second field, and
        quality and checksum fields. The dictionary is fresh for each call.
    """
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
    early = device == "SDI-12-LS-US915-2" and has_early_cc_pair_shape(raw)
    if early:
        result["potential_quality"] = "early_first_field_assumed_kpa"
        token = reading.temperature_text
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
    """Reuse decoded fields for one response, device, and historical scale period.

    Args:
        raw: Native matric response text.
        device: Device name used to select the historical format.
        before_scale_change: Whether the observation precedes the recorded scale change.

    Returns:
        Cached matric fields. Callers must read this shared dictionary without mutation.
    """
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
    Conflicting values or location metadata have no accepted value. Numeric faults
    and rejected response fields remain available with quality flags.

    Args:
        raw: Normalized source rows with UTC time, device name, measurement, value,
            block, and slope. Input must contain complete exact-time groups and
            matching status rows. UTC-day partitions preserve those groups.

    Returns:
        Lazy canonical channel rows with source counts, raw values, units, quality,
        checksum status, accepted values, and ``device_name::channel`` series names.
        Collection evaluates the query. This function writes no source or cache files.

    Examples:
        >>> observations = decode_observations(dataset.raw)
        >>> hourly, daily, coverage, metadata = analysis.aggregate_channels(
        ...     observations, selection
        ... )
    """
    if "_public_reading" not in raw.collect_schema().names():
        raw = raw.with_columns(pl.lit(False).alias("_public_reading"))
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
            pl.col("_public_reading").all(),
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
            | pl.col("_public_reading")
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
                _weather_fields,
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
