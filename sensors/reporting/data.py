"""Prepare public readings for the existing notebook aggregation interface."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl

from common.io.file_hashes import sha256_file
from common.io.json_helpers import load_json_object, write_json
from sensors.influxdb.sensor_csv_analysis import CsvSelection, aggregate_channels, gap_table

TZ = "America/Los_Angeles"


def read_time(path: Path) -> pd.DataFrame:
    """Read a wide table while preserving both repeated local hours at DST fallback."""
    frame = pd.read_csv(path, index_col=0)
    frame.index = pd.to_datetime(frame.index, utc=True).tz_convert(TZ)
    return frame


def interval_windows(start: str, stop: str) -> Iterator[tuple[pd.Timestamp, pd.Timestamp]]:
    """Split an offset-aware selection into contiguous windows below the API limit."""
    left, right = pd.Timestamp(start), pd.Timestamp(stop)
    if left.tzinfo is None or right.tzinfo is None or right <= left:
        raise ValueError("Use timezone-aware timestamps with stop after start.")
    left, right = left.tz_convert("UTC"), right.tz_convert("UTC")
    while left < right:
        end = min(left + pd.Timedelta(days=30), right)
        yield left, end
        left = end


def unit_for(measurement: str) -> str:
    """Preserve documented public units, including percent-valued moisture."""
    if measurement.endswith("_f"):
        return "°F"
    if "temperature" in measurement:
        return "°C"
    if measurement.startswith("soil_water") or "humidity" in measurement:
        return "%"
    if measurement.startswith("soil_conductivity"):
        return "µS/cm"
    if measurement in {"co2", "sensecap_co2"}:
        return "ppm"
    if measurement.endswith("_kpa"):
        return "kPa"
    if measurement.endswith("_hpa") or measurement == "pressure":
        return "hPa"
    if measurement.endswith("_mm"):
        return "mm"
    if measurement.endswith("_w_m2"):
        return "W/m²"
    if measurement.endswith("_ug_m3"):
        return "µg/m³"
    if measurement.endswith("_m_s"):
        return "m/s"
    if measurement.endswith("_degrees"):
        return "degrees"
    if measurement.endswith("_km"):
        return "km"
    return "count"


def prepare_observations(source: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Keep numeric exclusions explicit and leave the frozen source unchanged."""
    d = source.copy()
    d["time"] = pd.to_datetime(d.time, utc=True, format="mixed")
    d["device_name"] = d.get("device_name", pd.Series(index=d.index, dtype=str)).astype(
        "string"
    )
    d["device_name"] = d.device_name.fillna(d.sensor)
    for field in ["block", "slope"]:
        d[field] = (
            d.get(field, pd.Series(index=d.index, dtype=str))
            .astype("string")
            .fillna("unassigned")
        )
    d["channel"] = d.measurement.replace({"atmos_precipitation_mm": "precipitation_mm"})
    d["unit"] = d.measurement.map(unit_for)
    pipe_pressure = (d.measurement == "pressure") & d.device_name.str.startswith("EM500-PP")
    # EM500-PP uplink pressure uses kPa. EM500-CO2 barometric pressure uses hPa.
    d.loc[pipe_pressure, "unit"] = "kPa"
    d["series"] = d.device_name + "::" + d.channel
    invalid = ~np.isfinite(d.value)
    soil_or_probe = d.measurement.str.startswith("soil_") | (
        d.measurement == "probe_temperature"
    )
    invalid |= soil_or_probe & d.value.isin([-9999, -9992, -327.68, 655.35])
    percentages = d.measurement.str.contains(
        "humidity|soil_water", regex=True
    ) & ~d.measurement.str.contains("temperature")
    invalid |= percentages & ~d.value.between(0, 100)
    invalid |= (d.measurement == "atmos_precipitation_mm") & (d.value < 0)
    potential = d.measurement == "matric_potential_kpa"
    complete = d.measurement == "matric_temperature_c"
    if potential.any():
        quality = d.get("potential_quality", pd.Series(index=d.index, dtype=str))
        invalid |= potential & (quality != "reported_kpa_calibration_not_validated")
    if complete.any():
        quality = d.get("temperature_quality", pd.Series(index=d.index, dtype=str))
        invalid |= complete & (quality != "numeric_field_complete")
    d["accepted_value"] = d.value.where(~invalid)
    return d, {"rows": len(d), "excluded": int(invalid.sum())}


def rain_events(
    rain: pd.DataFrame, *, dry_gap_hours: float = 6, minimum_mm: float = 0.1
) -> pd.DataFrame:
    """Cluster observed wet intervals separately for each rain gauge."""
    if dry_gap_hours <= 0 or minimum_mm <= 0:
        raise ValueError("Rain thresholds must be positive.")
    rows = []
    for series, group in rain.groupby("series"):
        wet = group[group.accepted_value > 0].sort_values("time")
        clusters = (wet.time.diff() > pd.Timedelta(hours=dry_gap_hours)).cumsum()
        for _, event in wet.groupby(clusters):
            total = event.accepted_value.sum()
            rows.append(
                dict(
                    series=series,
                    start=event.time.min(),
                    end=event.time.max(),
                    recorded_mm=total,
                    wet_records=len(event),
                    substantial=bool(total >= minimum_mm),
                )
            )
    return pd.DataFrame(
        rows, columns=["series", "start", "end", "recorded_mm", "wet_records", "substantial"]
    ).sort_values("start")


def analyze_snapshot(
    snapshot: Path,
    output: Path,
    *,
    minimum_daily_hours: int = 18,
    dry_gap_hours: float = 6,
    minimum_event_mm: float = 1,
) -> dict:
    """Aggregate every exported measurement and write transparent analysis tables."""
    manifest = load_json_object(snapshot / "manifest.json")
    if not manifest["complete"]:
        raise ValueError("Snapshot is incomplete.")
    config = manifest["config"]
    previous = output / "analysis.json"
    if previous.exists() and load_json_object(previous)[
        "source_manifest_sha256"
    ] != sha256_file(snapshot / "manifest.json"):
        raise ValueError("Use a new analysis directory when the source snapshot changes.")
    selection = CsvSelection(start=config["start"], stop=config["stop"])
    selection.bounds()
    output.mkdir(parents=True, exist_ok=True)
    hour_frames, daily_frames, hour_counts, metadata_frames, inventories, audits = (
        [],
        [],
        [],
        [],
        [],
        [],
    )
    rain = pd.DataFrame()
    quality_rows = []
    observation_counts = []
    for measurement in config["measurements"]:
        receipt = manifest["files"][measurement]
        path = snapshot / receipt["path"]
        if sha256_file(path) != receipt["sha256"]:
            raise ValueError(f"Snapshot hash mismatch: {measurement}")
        raw = pd.read_csv(path)
        if raw.empty:
            audits.append(dict(measurement=measurement, rows=0, excluded=0))
            continue
        if (
            len(raw) != receipt["rows"]
            or raw.duplicated(["sensor", "measurement", "time"]).any()
        ):
            raise ValueError(f"Invalid snapshot identity/count: {measurement}")
        obs, audit = prepare_observations(raw)
        left, right = selection.bounds()
        if not ((obs.time >= left) & (obs.time < right)).all():
            raise ValueError(f"Readings outside selection: {measurement}")
        audits.append(dict(measurement=measurement, **audit))
        for series, group in obs.groupby("series"):
            x = group.accepted_value.dropna()
            inventories.append(
                dict(
                    series=series,
                    measurement=measurement,
                    device_name=group.device_name.iloc[0],
                    block=group.block.iloc[0],
                    slope=group.slope.iloc[0],
                    unit=group.unit.iloc[0],
                    n_source=len(group),
                    n_accepted=len(x),
                    first=group.time.min(),
                    last=group.time.max(),
                    minimum=x.min(),
                    p01=x.quantile(0.01),
                    median=x.median(),
                    p99=x.quantile(0.99),
                    maximum=x.max(),
                )
            )
            if measurement.startswith("matric_"):
                for field in ["potential_quality", "temperature_quality", "checksum_status"]:
                    for flag, count in group[field].value_counts(dropna=False).items():
                        quality_rows.append(
                            dict(series=series, field=field, flag=flag, count=int(count))
                        )
        if measurement == "atmos_precipitation_mm":
            rain = obs
        columns = [
            "time",
            "series",
            "channel",
            "unit",
            "device_name",
            "block",
            "slope",
            "accepted_value",
        ]
        prepared = pl.DataFrame({column: obs[column].tolist() for column in columns})
        prepared = prepared.with_columns(
            pl.col("accepted_value").cast(pl.Float64).fill_nan(None)
        )
        hourly, daily, coverage, meta = aggregate_channels(
            prepared.lazy(),
            selection,
            minimum_daily_hours=minimum_daily_hours,
        )
        counts = (
            obs.groupby([obs.time.dt.floor("h"), "series"])
            .accepted_value.count()
            .unstack("series")
            .reindex(index=hourly.index, columns=hourly.columns)
            .fillna(0)
            .astype(int)
        )
        observation_counts.append(counts)
        hour_frames.append(hourly)
        daily_frames.append(daily)
        hour_counts.append(coverage)
        metadata_frames.append(meta)
    if not hour_frames:
        raise ValueError("Snapshot has no readings.")
    hourly = pd.concat(hour_frames, axis=1)
    daily = pd.concat(daily_frames, axis=1)
    coverage = pd.concat(hour_counts, axis=1)
    metadata = pd.concat(metadata_frames)
    rain_columns = [str(c) for c in hourly if str(c).endswith("::precipitation_mm")]
    if rain_columns:
        daily[rain_columns] = hourly[rain_columns].resample("D").sum(min_count=1)
    if not hourly.columns.is_unique:
        raise ValueError("Two public measurements map to one channel.")
    inventory = pd.DataFrame(inventories).set_index("series")
    inventory["hourly_median"] = hourly.median()
    inventory["observed_hours"] = hourly.count()
    inventory["selected_hours"] = len(hourly)
    counts = pd.concat(observation_counts, axis=1)
    inventory["accepted_per_elapsed_hour"] = inventory.n_accepted / (
        (right - left).total_seconds() / 3600
    )
    inventory["median_accepted_per_clock_hour"] = counts.median()
    counts.to_csv(output / "hourly_observation_counts.csv.gz", index_label="time")
    inventory.to_csv(output / "inventory.csv")
    hourly.to_csv(output / "hourly.csv.gz", index_label="time")
    daily.to_csv(output / "daily.csv", index_label="time")
    coverage.to_csv(output / "daily_observed_hours.csv", index_label="time")
    gap_table(hourly).to_csv(output / "gaps.csv", index=False)
    metadata.to_csv(output / "metadata.csv")
    pd.DataFrame(audits).to_csv(output / "exclusions.csv", index=False)
    pd.DataFrame(quality_rows).to_csv(output / "quality.csv", index=False)
    events = (
        rain_events(rain, dry_gap_hours=dry_gap_hours, minimum_mm=minimum_event_mm)
        if not rain.empty
        else pd.DataFrame()
    )
    events.to_csv(output / "rain_events.csv", index=False)
    if not rain.empty:
        rr = rain.set_index("time").tz_convert(TZ)
        rc = rr.accepted_value.resample("D").agg(["sum", "count"]).reindex(daily.index)
        rc["count"] = rc["count"].fillna(0)
        rc["sum"] = rc["sum"].where(rc["count"] > 0)
        # Denominator follows selection bounds, including DST and the partial final day.
        rc["selected_seconds"] = [
            max(0, (min(t + pd.DateOffset(days=1), right) - max(t, left)).total_seconds())
            for t in rc.index
        ]
        rc["approx_30s_coverage"] = rc["count"] / (rc.selected_seconds / 30)
        rc.to_csv(output / "rain_daily.csv", index_label="time")
    responses = []
    for event_id, event in events.iterrows():
        if not event.substantial:
            continue
        t = event.start.tz_convert(TZ)
        for series in map(str, hourly.columns):
            m = inventory.loc[series]
            if not (
                m.measurement.startswith("soil_") or m.measurement == "matric_potential_kpa"
            ):
                continue
            x = hourly[series]
            pre = x[(x.index >= t - pd.Timedelta(hours=24)) & (x.index < t)].dropna()
            post = x[(x.index >= t) & (x.index < t + pd.Timedelta(hours=72))].dropna()
            later = x[
                (x.index >= t + pd.Timedelta(days=6)) & (x.index < t + pd.Timedelta(days=7))
            ].dropna()
            sufficient = len(pre) >= 18 and len(post) >= 36
            responses.append(
                dict(
                    event_id=event_id,
                    start=t,
                    series=series,
                    block=m.block,
                    slope=m.slope,
                    measurement=m.measurement,
                    baseline=pre.median() if len(pre) >= 18 else np.nan,
                    peak72h=post.max() if sufficient else np.nan,
                    change72h=post.max() - pre.median() if sufficient else np.nan,
                    day7=later.median() if len(later) >= 18 else np.nan,
                    pre_hours=len(pre),
                    post_hours=len(post),
                    day7_hours=len(later),
                )
            )
    pd.DataFrame(responses).to_csv(output / "responses.csv", index=False)
    pairs = []
    for (block, measurement), group in inventory.groupby(["block", "measurement"]):
        up = group[group.slope == "upslope"]
        down = group[group.slope == "downslope"]
        if len(up) == len(down) == 1:
            diff = (hourly[down.index[0]] - hourly[up.index[0]]).dropna()
            pairs.append(
                dict(
                    block=block,
                    measurement=measurement,
                    unit=group.unit.iloc[0],
                    paired_hours=len(diff),
                    downslope_minus_upslope=diff.median(),
                    p10=diff.quantile(0.1),
                    p90=diff.quantile(0.9),
                )
            )
    pd.DataFrame(pairs).to_csv(output / "slope_pairs.csv", index=False)
    result = dict(
        config=config,
        source_manifest_sha256=sha256_file(snapshot / "manifest.json"),
        minimum_daily_hours=minimum_daily_hours,
        dry_gap_hours=dry_gap_hours,
        minimum_event_mm=minimum_event_mm,
        series=len(inventory),
        rows=sum(a["rows"] for a in audits),
        excluded=sum(a["excluded"] for a in audits),
        devices=inventory.device_name.nunique(),
        observed_measurements=int((pd.DataFrame(audits).rows > 0).sum()),
    )
    write_json(output / "analysis.json", result)
    return result
