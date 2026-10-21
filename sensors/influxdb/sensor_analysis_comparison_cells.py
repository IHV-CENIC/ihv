"""CSV analysis comparisons and provenance cells."""


def cells() -> list[tuple[str, str]]:
    """Return ordered csv analysis comparisons and provenance cells."""
    return [
        (
            "markdown",
            r"""
## 8. Inspect raw excursions

Daily medians hide short spikes. This example opens Cc's March excursion at source
resolution.
Edit the block and dates to inspect any other interval. `number` retains parsed values.
`accepted_value` excludes conflicting keys. Keep quality and raw response fields beside
the plot.
A rapid spike is evidence of an abnormal reading. It does not locate the hardware fault.

**Interval filter syntax.** `pl.col(...)` refers to a Polars column expression.
Each comparison is in parentheses before `&` joins the conditions.
`>= zoom_start` includes the start, and `< zoom_stop` excludes the end.
`.sort("time")` orders records before collection. This short interval uses `limit=None`.
`.to_pydatetime()` passes a timezone-aware Python datetime to the filter.
`pd.to_datetime(..., utc=True).dt.tz_convert(...)` displays the same instants in local time.
`.nsmallest(12, "number")` shows the 12 most negative parsed readings.
`linestyle="None", marker="."` plots separate dots, without lines across missing records.
Expect the extreme raw responses and a plot at the original sampling resolution.
""",
        ),
        (
            "code",
            r"""
# Use explicit timezone offsets for this local interval. Stop remains exclusive.
zoom_start = pd.Timestamp("2026-03-20T00:00:00-07:00")
zoom_stop = pd.Timestamp("2026-03-30T00:00:00-07:00")
# Filter the lazy decoded data before collecting this short interval into memory.
zoom = analysis.to_pandas(
    observations.filter(
        (pl.col("block") == "Cc")
        # & combines column conditions element by element. Parenthesize each comparison.
        & (pl.col("channel") == "matric_potential_kpa")
        & (pl.col("time") >= zoom_start.to_pydatetime())
        & (pl.col("time") < zoom_stop.to_pydatetime())
    ).sort("time"),
    limit=None,
)
if not zoom.empty:
    # Interpret timestamps in UTC, then display the same instants in Pacific time.
    zoom["time"] = pd.to_datetime(zoom.time, utc=True).dt.tz_convert(analysis.TZ)
    display(
        # Show the 12 most negative parsed values with the original response and flags.
        zoom.nsmallest(12, "number")[
            ["time", "value", "number", "accepted_value", "quality", "checksum_status"]
        ]
    )
    fig, ax = plt.subplots(figsize=(12, 4), layout="constrained")
    # Dots show individual accepted records without connecting across missing samples.
    ax.plot(zoom.time, zoom.accepted_value, linestyle="None", marker=".", markersize=1)
    ax.set(
        title="Cc March excursion: source resolution",
        ylabel="Reported kPa",
        xlabel=analysis.TZ,
    )
    save_chart("cc_march_raw_excursion", fig)
""",
        ),
        (
            "markdown",
            r"""
## 9. Compare thresholds and drying trends

Threshold summaries count observed hourly medians at or below each reference value.
Missing hours are outside the denominator. A zero plateau remains recorded data.
The selected reference is -500 kPa. These counts do not establish an optimal irrigation
trigger.
A six-hour slope uses past bins and elapsed time. The 24-hour projection extends that
slope.
It is a descriptive baseline calculation. Future outcomes and model scores are not
computed here.

**Trend and plot commands.** `pd.DataFrame(index=hourly.index)` starts a table on the same
time grid.
Assigning `trends[new_name] = ...` adds a column aligned to that grid.
The projection uses `current_kPa + 24 * slope_kPa_per_hour`.
Multiplying hours by kPa/hour yields a change in kPa. It assumes that the past slope continues.
`figure.axes[0]` selects the first plot axis. `.axhline(...)` draws a horizontal reference.
`ls="--"` gives the line a dashed style.
`.dropna(how="all")` removes rows where every trend is missing, and `.tail(12)` previews
the end.
Expect threshold counts, a cross-block matric chart, and recent slope/projection values.
""",
        ),
        (
            "code",
            r"""
# Summarize observed hours at or below each reference threshold.
thresholds = analysis.threshold_summary(hourly)
display(thresholds)
matric_columns = metadata.index[metadata.channel.eq("matric_potential_kpa")].tolist()
# Use the same hourly index so computed slopes and projections stay time-aligned.
trends = pd.DataFrame(index=hourly.index)
for column in matric_columns:
    # Estimate kPa/hour from past bins, then extend that slope for 24 hours.
    trends[column + "::slope_kpa_per_hour"] = analysis.drying_slopes(hourly[column])
    trends[column + "::projection_24h_kpa"] = (
        hourly[column] + 24 * trends[column + "::slope_kpa_per_hour"]
    )
if matric_columns:
    figure = analysis.plot_channels(
        daily,
        metadata,
        matric_columns,
        title="Reported matric potential across blocks",
        ylabel="kPa",
    )
    # Add the chosen horizontal reference to the first plot axis.
    figure.axes[0].axhline(THRESHOLD_KPA, ls="--", color="grey")
    save_chart("matric_threshold_comparison", figure)
# Remove entirely empty rows for this preview, then show the last 12 remaining rows.
display(trends.dropna(how="all").tail(12))
""",
        ),
        (
            "markdown",
            r"""
## 10. Compare wetting with weather

Use aligned hourly matric potential and ATMOS rainfall. A rise toward zero can follow
wetting,
but zero values do not prove saturation. Missing rainfall is not treated as zero
rainfall.
This chart shows timing. It does not establish that rainfall caused a change.

**Figure syntax.** `plt.subplots(2, 1)` creates two rows and one column of axes.
`fig` represents the whole figure, while `axes[0]` and `axes[1]` represent its panels.
`sharex=True` aligns their time axes. `layout="constrained"` makes room for titles and labels.
`ax.plot(x, y, label=...)` adds one series. `.legend(...)` displays its label.
`.grid(alpha=0.2)` adds a grid with low opacity.
The opening `if` skips the figure when either required channel group is absent.
Expect matric potential above rainfall, with separate units and a shared timeline.
""",
        ),
        (
            "code",
            r"""
# Select rainfall channels from the metadata rather than guessing device names.
rain_columns = metadata.index[metadata.channel.eq("precipitation_mm")].tolist()
if matric_columns and rain_columns:
    # Two stacked axes share the time scale, while retaining different y-axis units.
    fig, axes = plt.subplots(2, 1, figsize=(13, 7), sharex=True, layout="constrained")
    for column in matric_columns:
        axes[0].plot(
            hourly.index, hourly[column], label=metadata.loc[column, "block"], linewidth=0.7
        )
    for column in rain_columns:
        axes[1].plot(
            hourly.index,
            hourly[column],
            label=metadata.loc[column, "device_name"],
            linewidth=0.7,
        )
    axes[0].set(title="Matric potential and observed rainfall", ylabel="Reported kPa")
    axes[1].set(ylabel="Hourly interval rainfall sum (mm)", xlabel=analysis.TZ)
    # Label every plotted series and add a faint grid to both panels.
    for ax in axes:
        ax.legend(fontsize=8)
        ax.grid(alpha=0.2)
    save_chart("wetting_and_rainfall", fig)
""",
        ),
        (
            "markdown",
            r"""
## 11. Export analysis tables and provenance

Save derived tables and a receipt with source identity, selection, quality policy, and
chart paths.
The selected and decoded Parquet files support further filtering without another CSV
scan.
For example, use `observations.filter(...)` and
`analysis.to_pandas(...)`.
Set a small preview limit. Collect a full interval only when it fits available memory.
Raw native tags remain in the working Parquet file named in `dataset.receipt["working_file"]`.
Decode quality remains in
the daily Parquet files listed in `decoded_paths`.

**Save commands and receipt syntax.** `{name: frame, ...}` maps output names to tables.
`.items()` yields each name/table pair for the loop. `.to_csv(..., index=True)` includes
row labels,
such as timestamps, in each derived CSV. Existing derived files in this run folder can be
replaced
when this cell is rerun. The source CSV is not a save destination.
`stat().st_size` and `stat().st_mtime_ns` supply size and modification time for the final
check.
That metadata check does not compare every source byte. Enable `HASH_SOURCE` for a
recorded input checksum.

`asdict(selection)` turns the settings dataclass into a dictionary.
`[str(path) for path in decoded_paths]` builds a JSON-ready list of filenames.
The dictionary comprehension under `helper_sha256` records a hash for each listed helper file.
`json.dumps(..., indent=2)` formats the receipt as readable JSON text.
`.write_text(...)` saves it, and `"\n"` adds a final newline.
Expect derived CSV tables and `manifest.json`, plus the number of saved chart pairs.
""",
        ),
        (
            "code",
            r"""
# Pair output filenames with tables, then save each table with its time/series index.
for name, frame in {
    "channel_inventory": dataset.inventory,
    "quality": quality,
    "series_coverage": coverage,
    "gaps": gaps,
    "hourly": hourly,
    "daily": daily,
    "daily_observed_hours": daily_hours,
    "paired_differences": paired,
    "thresholds": thresholds,
    "drying_trends": trends,
    "temperature_checks": pd.DataFrame(temperature_checks),
}.items():
    frame.to_csv(run_dir / f"{name}.csv", index=True)
# Compare source size and modification time with their configuration-time values.
after = CSV_PATH.stat()
if (source_stat.st_size, source_stat.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
    raise RuntimeError("Source changed during analysis. These results need a fresh read.")
# Record input identity, settings, quality assumptions, library versions, and chart paths.
manifest = {
    "read": dataset.receipt,
    "decoded_files": [str(path) for path in decoded_paths],
    # Convert the selection dataclass into ordinary dictionary values for JSON.
    "selection": asdict(selection),
    "source_sha256": source_hash,
    "source_stat_unchanged_after_analysis": True,
    "minimum_daily_hours": MINIMUM_DAILY_HOURS,
    "threshold_kpa": THRESHOLD_KPA,
    "timezone": analysis.TZ,
    "hourly_bins": "UTC [h,h+1h)",
    "gap_interpolation": False,
    "rainfall": "sum unique interval reports",
    "models_fitted": 0,
    "Cc_early_potential": "first field as reported kPa, assumption flagged",
    "Cc_early_temperature": "unconfirmed F-like conversion in estimate channel only",
    "libraries": {"pandas": pd.__version__, "polars": pl.__version__, "numpy": np.__version__},
    # Hash the small helper source files to identify the code used for this analysis.
    "helper_sha256": {
        name: analysis.sha256_file(repo_root / "sensors/influxdb" / name)
        for name in (
            "sensor_csv_analysis.py",
            "sensor_csv_decoding.py",
            "matric_response.py",
            "sensor_notebook_sources.py",
        )
    },
    "charts": figures,
}
# indent=2 makes JSON readable. Add a final newline for text-file tools.
(run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(
    f"Saved {len(figures)} figures as PNG and SVG. Source CSV unchanged.\n"
    f"Receipt: {run_dir / 'manifest.json'}"
)
""",
        ),
    ]
