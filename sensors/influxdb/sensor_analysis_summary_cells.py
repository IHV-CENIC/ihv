"""CSV analysis decoding and summary cells."""


def cells() -> list[tuple[str, str]]:
    """Return ordered csv analysis decoding and summary cells."""
    return [
        (
            "markdown",
            r"""
## 3. Decode and inspect quality

Run cells 2, 4, 6, and 8 first in the current kernel. After a kernel restart, select
this code cell and use **Run > Run All Above Cells**, wait for cell 8's completion
message, then run this cell. This restores setup and reuses completed stages on disk.
Saved inventory tables alone do not restore Python variables.

Soil channels retain separate probe numbers, units, and terrain positions. A zero soil
status flag,
known numeric fault code, or invalid VWC value has no accepted value. Missing status
flags are not proof of health.
The ATMOS decoder uses the repository's weather contract. Interval rainfall reports are
summed after deduplication.

A matric response has two fields: reported potential and temperature. Recorded potential
zeros remain zero.
They do not prove saturation. Recognized framing trailers are checked when checksum
bytes are available.
Missing checksum bytes remain flagged. Parsing does not establish physical accuracy or
calibration.

Early Cc potential is shown as reported kPa, with an explicit assumption flag. Its early
temperature field
is Fahrenheit-like until March 21, 07:52 PDT. Converted values are estimates with
unconfirmed units.
Later integer prefixes lack fractional digits. One-digit prefixes are not reconstructed.
Complete temperature values, estimates, and raw second fields remain separate channels.
Cc's block chart shows potential and independent soil temperature. It omits matric
temperature.

**Commands and syntax.** `observations, decoded_paths = ...` unpacks two returned values.
The observations remain lazy, and the paths identify saved daily Parquet files.
`.group_by(...).agg(...)` combines rows with the same device, channel, and quality flags.
`pl.len()` counts all rows in a group. `pl.col("accepted_value").count()` counts non-null
values.
`.alias(...)` names the resulting column. `!=` means unequal, so the last filter selects
rows outside the ordinary numeric quality category.
`limit=None` collects the whole grouped quality table, whose rows represent groups rather
than raw samples.
`.sort_values(...)` orders the Pandas result for inspection.
Expect counts by quality category and a bounded sample of flagged records.
""",
        ),
        (
            "code",
            r"""
# Saved output is not kernel state. Check that inventory setup exists first.
if any(name not in globals() for name in ("cache", "dataset", "analysis", "pl")):
    raise RuntimeError(
        "Setup and inventory are missing in this kernel. Run cells 2, 4, 6, and 8 "
        "in order (Run > Run All Above Cells), wait for the inventory completion "
        "message, then rerun this decode cell (10). Saved notebook outputs do not "
        "restore variables after a kernel restart."
    )
# Restore completed daily decoding and retain a lazy view across the daily files.
observations, decoded_paths = cache.decode(dataset)
print(f"Completed: restored {len(decoded_paths)} decoded daily files.", flush=True)
# Count all logical rows and accepted non-null values within each quality group.
quality = analysis.to_pandas(
    observations.group_by("device_name", "channel", "quality", "checksum_status").agg(
        pl.len().alias("logical_rows"), pl.col("accepted_value").count().alias("accepted_rows")
    ),
    limit=None,
)
display(quality.sort_values(["device_name", "channel", "quality"]).head(100))
display(
    # Inspect a small sample outside the ordinary reported_numeric quality category.
    analysis.to_pandas(observations.filter(pl.col("quality") != "reported_numeric"), limit=16)
)
""",
        ),
        (
            "markdown",
            r"""
## 4. Aggregate and measure coverage

UTC clock-hour bins contain medians of accepted observations. Rainfall uses sums of
unique interval reports.
Local daily values contain medians of those hourly values and require 18 observed hours
by default.
This gives each observed hour equal weight. It does not fill gaps or carry values
forward.
Pacific local days can have 23 or 25 hours during daylight-saving changes.
These are descriptive clock-hour bins, separate from a forecast protocol's trailing-hour
inputs.

**Table syntax.** A DataFrame is a table with labelled rows and columns.
These summary tables use timestamps as row indexes and sensor series as columns.
The four names on the left of `cache.aggregate(...)` unpack hourly values, daily values,
daily observed-hour counts, and series metadata.
`.count()` counts nonmissing values per column. `.isna()` marks missing values,
and `.sum()` counts those marks. `.min()` and `.max()` report observed ranges.
`metadata.join(...)` matches series names in the indexes, rather than matching row positions.
`ascending=False` orders gaps from longest to shortest.
Expect a coverage table and the 30 longest gaps.
""",
        ),
        (
            "code",
            r"""
# Restore summary tables. The assignment unpacks four returned objects.
hourly, daily, daily_hours, metadata = cache.aggregate(
    observations, decoded_paths, selection, minimum_daily_hours=MINIMUM_DAILY_HOURS
)
# Report runs of at least two missing hourly bins for each series.
gaps = analysis.gap_table(hourly, minimum_hours=2)
# Align per-series counts and ranges with metadata by the shared series index.
coverage = metadata.join(
    pd.DataFrame(
        {
            # count() excludes missing values. isna().sum() counts them.
            "observed_hours": hourly.count(),
            "missing_hours": hourly.isna().sum(),
            "plotted_days": daily.count(),
            "minimum_hourly": hourly.min(),
            "maximum_hourly": hourly.max(),
        }
    )
)
display(coverage)
display(gaps.sort_values("missing_hours", ascending=False).head(30))
""",
        ),
        (
            "markdown",
            r"""
## 5. Create charts and save copies

Use the shared plotting functions to build more figures from explicit columns.
Every figure is displayed and saved as PNG and SVG. Ca remains a separate block.
We report Goldridge soil, factory calibration, matric probes at about 18 inches,
and quad probes at the same depth with about one metre of horizontal spacing.
Separate locations can reflect real soil differences. Paired differences alone cannot
identify calibration bias.

**Chart commands.** `def save_chart(name, figure):` defines a function for repeated use.
A dictionary such as `figures[name] = {...}` stores file paths under a chart name.
`savefig(..., dpi=160)` saves a PNG at 160 dots per inch. The SVG copy keeps vector geometry.
`Image(filename=...)` displays the saved PNG. `plt.close(...)` releases the figure afterward.
The `for` loop calls this function for each selected block with available series.

**Coverage image syntax.** `.eq(...)` tests equality for each series.
`|` combines masks with OR, and `metadata.index[mask]` selects matching series names.
`.tolist()` turns that index into a Python list. `.T` transposes the day-by-series table.
`imshow(...)` maps each observed-hour count to a color, using a fixed 0-to-25 range.
`aspect="auto"` fits the image to the axes. `interpolation="nearest"` avoids smoothing the
cells.
`np.linspace(...)` selects evenly spaced tick positions, and `.astype(int)` makes integer
indexes.
The color bar shows observed hours, rather than moisture or matric potential.
""",
        ),
        (
            "code",
            r"""
# Record each chart path for the final manifest.
figures = {}


# Define one reusable save/display step for every Matplotlib figure.
def save_chart(name, figure):
    # PNG is a raster image. SVG preserves vector lines and text for later editing.
    figure.savefig(chart_dir / f"{name}.png", dpi=160)
    figure.savefig(chart_dir / f"{name}.svg")
    figures[name] = {
        "png": str(chart_dir / f"{name}.png"),
        "svg": str(chart_dir / f"{name}.svg"),
    }
    display(Image(filename=str(chart_dir / f"{name}.png")))
    # Release the figure after display so repeated plots do not accumulate in memory.
    plt.close(figure)


# Only chart blocks that have at least one series in the selected data.
for block in BLOCKS_TO_PLOT:
    if metadata.block.eq(block).any():
        save_chart(
            block.lower().replace(" ", "_") + "_soil_matric_temperature",
            analysis.plot_block(daily, metadata, block, threshold=THRESHOLD_KPA),
        )

# Use a Boolean mask to select moisture and matric series for the coverage image.
plot_columns = metadata.index[
    metadata.channel.str.startswith("soil_water") | metadata.channel.eq("matric_potential_kpa")
].tolist()
if plot_columns:
    fig, ax = plt.subplots(
        figsize=(14, max(4, len(plot_columns) * 0.16)), layout="constrained"
    )
    # Transpose: one image row per sensor series, one column per local day.
    ax.imshow(
        daily_hours[plot_columns].T,
        aspect="auto",
        vmin=0,
        vmax=25,
        interpolation="nearest",
        cmap="viridis",
    )
    # Place up to eight evenly spaced date labels, using integer positions.
    ticks = np.linspace(0, len(daily_hours) - 1, min(8, len(daily_hours))).astype(int)
    ax.set_xticks(ticks, [daily_hours.index[i].strftime("%b %d") for i in ticks])
    ax.set_yticks(range(len(plot_columns)), plot_columns, fontsize=6)
    ax.set_title("Observed hours per local day: blank periods are not interpolated")
    fig.colorbar(ax.images[0], ax=ax, label="Observed hours")
    save_chart("daily_coverage", fig)
""",
        ),
        (
            "markdown",
            r"""
## 6. Compare probes within blocks

Pairs use simultaneous observed hours. A positive A-minus-B difference means A reads
higher.
Median differences and their spread describe disagreement. They do not distinguish
instrument bias
from placement, soil contact, or soil variation. Start with quad probes on one device.
Change the column selection to compare terrain positions within a block.

**Selection and table commands.** `&` combines Boolean masks with AND.
Here a series must belong to the chosen block and start with `soil_water`.
`len(columns) >= 2` requires at least two probes for a comparison.
`.append(table)` adds a result to a list, and `pd.concat(...)` combines those results.
`ignore_index=True` gives the combined table a new sequential row index.
The expression `result if condition else fallback` chooses an empty table when no pairs exist.
`replace(" ", "_")` makes chart filenames easier to use in commands.
Expect one probe chart per eligible block and a table of paired disagreements.
""",
        ),
        (
            "code",
            r"""
# Accumulate one pair-comparison table per block that has at least two probes.
comparison_tables = []
for block in BLOCKS_TO_PLOT:
    columns = metadata.index[
        metadata.block.eq(block) & metadata.channel.str.startswith("soil_water")
    ].tolist()
    if len(columns) >= 2:
        # The helper compares paired observed hours, without filling missing readings.
        table = analysis.paired_differences(hourly, columns)
        table["block"] = block
        comparison_tables.append(table)
        save_chart(
            block.lower().replace(" ", "_") + "_probe_comparison",
            analysis.plot_channels(
                daily,
                metadata,
                columns,
                title=f"{block}: separate moisture probes",
                ylabel="% VWC",
            ),
        )
# Combine the tables into one result. An empty selection produces an empty DataFrame.
paired = (
    pd.concat(comparison_tables, ignore_index=True) if comparison_tables else pd.DataFrame()
)
display(paired.head(60))
""",
        ),
        (
            "markdown",
            r"""
## 7. Check temperature interpretations

Compare each raw matric second field as Celsius and as Fahrenheit with independent soil
temperatures
in the same block. This is a diagnostic comparison, not a unit correction rule.
The full-season medians can conceal a change. Adjust the date slice to inspect each
suspected phase.
Do not infer units from a single comparison or merge prefix estimates into complete
values.

**Temperature syntax.** `.loc[column, "block"]` reads metadata by row and column label.
`.median(axis=1)` takes a median across soil probes for each hourly row.
The Fahrenheit candidate uses `(F - 32) * 5 / 9`. It tests an interpretation without
changing raw data.
`candidates[[candidate, "soil_reference_C"]]` selects two columns.
`.dropna()` keeps only paired hours with both values present.
`.abs().median()` gives the median absolute disagreement in Celsius.
`.resample("D")` groups timestamps by calendar day in the index's timezone.
`.where(counts >= MINIMUM_DAILY_HOURS)` leaves insufficiently observed days missing.
Expect comparison scores and a Cc chart of the competing temperature interpretations.
""",
        ),
        (
            "code",
            r"""
# Compare two possible interpretations of the raw second field with nearby soil probes.
temperature_checks = []
for column in metadata.index[metadata.channel.eq("temperature_second_field_raw")]:
    block = metadata.loc[column, "block"]
    soil_columns = metadata.index[
        metadata.block.eq(block) & metadata.channel.str.startswith("soil_temperature")
    ].tolist()
    # Skip a matric series when its block has no independent soil temperature series.
    if not soil_columns:
        continue
    # axis=1 takes the median across soil probes at each timestamp.
    soil_reference = hourly[soil_columns].median(axis=1)
    candidates = pd.DataFrame(
        {
            "raw_as_C": hourly[column],
            # Apply Celsius = (Fahrenheit - 32) * 5/9 as a competing interpretation.
            "raw_as_F_converted": (hourly[column] - 32) * 5 / 9,
            "soil_reference_C": soil_reference,
        }
    )
    for candidate in ("raw_as_C", "raw_as_F_converted"):
        # Keep only hours where both the candidate and soil reference are present.
        pair = candidates[[candidate, "soil_reference_C"]].dropna()
        temperature_checks.append(
            {
                "series": column,
                "interpretation": candidate,
                "paired_hours": len(pair),
                "median_absolute_difference_C": (pair[candidate] - pair.soil_reference_C)
                .abs()
                .median(),
            }
        )
    if block == "Cc":
        fig, ax = plt.subplots(figsize=(12, 4), layout="constrained")
        # Plot daily medians only where each column has enough observed hours.
        candidates.resample("D").median().where(
            candidates.resample("D").count() >= MINIMUM_DAILY_HOURS
        ).plot(ax=ax)
        ax.set(title="Cc: competing raw-temperature interpretations", ylabel="C or assumed C")
        save_chart("cc_temperature_interpretations", fig)
display(pd.DataFrame(temperature_checks))
""",
        ),
    ]
