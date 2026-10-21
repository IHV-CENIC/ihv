"""CSV analysis table and response examples."""


def cells() -> list[tuple[str, str]]:
    """Return ordered csv analysis table and response examples."""
    return [
        (
            "markdown",
            r"""
## 12. Clean data without losing the evidence

The workflow above already creates analytical values under explicit rules.
The source CSV stays unchanged. Cleaning decisions belong in a derived table,
with the raw value and the reason for exclusion retained for review.

### What the shared decoder already does

It parses timestamps as UTC and selects the configured interval and channels.
Malformed timestamps appear in the inventory's `invalid_timestamps` count.
They cannot match the selected date interval, so review that count before proceeding.

The decoder collapses native tag copies and matric response aliases into logical observations.
Its logical key contains device, measurement, and exact timestamp.
Conflicting values or block/slope metadata leave `accepted_value` missing.
`source_rows` records how many native rows contributed to the logical key.
A single raw response can yield several decoded channels.
Decoded-channel counts therefore need not equal native-row counts.

For supported numeric channels, it rejects nonfinite numbers and known numeric fault codes.
Soil values at a device/time with a zero or conflicting status flag are excluded.
Soil water content outside 0 to 100 percent VWC is excluded.
Missing status flags do not establish sensor health.
Matric parsing retains complete readings, estimates, and raw temperature fields separately.
Missing checksum bytes remain flagged. Recorded matric zeros remain zeros.
A zero value does not prove saturation, and a parsed number does not prove physical accuracy.

`number` holds the parsed channel value, where available.
`accepted_value` holds the value used by the shared aggregations.
Inspect `quality`, `checksum_status`, and the raw `value` alongside both columns.
The -500 kPa reference is a threshold for comparison, not an outlier-removal rule.
Differences between nearby probes are evidence to investigate, not grounds for equalizing them.
A proposed unit correction or additional exclusion needs a reason and a recorded interval.
Keep uncertain values visible until the evidence supports that decision.

### Inspect a small decoded slice and its exclusions

These are optional examples. Copy each fenced block into a new code cell when needed.
Run the original setup and preparation through section 4 first.
The examples query cached decoded Parquet or existing summary tables.
They do not scan the CSV again or alter the preparation cache.
Use section 5 first if we want to save the optional chart in the next section.

```python
# Build a lazy view of soil-water channels in two blocks. No full table is collected.
soil_slice = observations.filter(
    pl.col("block").is_in(["P", "Cc"])
    & pl.col("channel").str.starts_with("soil_water")
).select(
    "time", "device_name", "block", "slope", "channel", "unit",
    "value", "number", "accepted_value", "quality", "checksum_status",
)
display(analysis.to_pandas(soil_slice, limit=20))

# Summarize all selected rows before collecting the small grouped result.
cleaning_audit = soil_slice.group_by("device_name", "channel", "quality").agg(
    pl.len().alias("logical_rows"),
    pl.col("accepted_value").count().alias("accepted_rows"),
    pl.col("accepted_value").null_count().alias("excluded_rows"),
)
display(analysis.to_pandas(cleaning_audit, limit=None))

# Keep a separate lazy view for accepted values. Preserve soil_slice for the audit.
clean_rows = soil_slice.filter(pl.col("accepted_value").is_not_null())
display(analysis.to_pandas(clean_rows, limit=20))
```

`.filter(...)` chooses rows and `.select(...)` chooses columns.
`.is_in(...)` accepts either listed block. `&` requires both block and channel conditions.
`.count()` excludes null values, while `.null_count()` counts exclusions.
`clean_rows` follows the decoder's acceptance policy. It is not a new calibration check.
An empty result can mean the selected data contains no matching channels.
Keep a preview limit when collecting observations. A grouped table can still be large
if we group on high-cardinality fields such as exact timestamps.

### Inspect missingness and apply a stricter coverage rule to a copy

```python
# Counts cover the configured hourly grid, separately for each sensor series.
missing_summary = pd.DataFrame({
    "observed_hours": hourly.count(),
    "missing_hours": hourly.isna().sum(),
    "missing_fraction": hourly.isna().mean(),
})
display(missing_summary.sort_values("missing_fraction", ascending=False).head(20))

# Example stricter rule: require 20 observed hours rather than the default 18.
# This masks more days without changing daily, daily_hours, or the cache.
strict_daily = daily.copy().where(daily_hours >= 20)
display(strict_daily.head())
```

`.isna()` marks missing cells. Taking the mean of those Boolean marks gives a fraction.
Missing can mean no reading, a decoder exclusion, or insufficient daily coverage.
Use the quality and gap tables to distinguish those causes.
`.where(condition)` retains matching cells and makes other cells missing.
It cannot recover days already excluded by the configured daily rule.
A lower coverage requirement needs summaries recomputed with that explicit setting.

Do not replace missing moisture, temperature, or rainfall with zero.
A blanket `dropna()` on a table with many sensors keeps only times observed by every sensor.
For comparisons, select the relevant pair first, then remove missing pairs.
Interpolation or forward filling creates derived estimates and needs a separate policy.
It can conceal outages or cross a real wetting event. The default workflow leaves gaps visible.
""",
        ),
        (
            "markdown",
            r"""
## 13. Manipulate tables for different questions

`observations` is a lazy table in long form: one decoded channel per logical record.
`hourly` and `daily` are wide Pandas tables: timestamps are rows and sensor series are columns.
`metadata` connects each series name to its device, channel, units, block, and slope.
Use long form for grouping and metadata filters. Use wide form for time plots and paired
values.
The examples below build on each other and keep the original tables unchanged.

### Select columns and dates, then sort or rename the view

```python
# Keep moisture series in P or Cc, using metadata rather than column-name guesses.
series_columns = metadata.index[
    metadata["block"].isin(["P", "Cc"])
    & metadata["channel"].str.startswith("soil_water")
].tolist()

# Pandas label slices include both endpoints. These dates use the table's local timezone.
table = daily.loc["2026-06-01":"2026-08-31", series_columns].copy()
table = table.sort_index()
display(table.head())

# Cosmetic names can change in a display view while canonical series keys stay intact.
display(table.rename(columns=lambda name: name.replace("::", " / ")).head())
```

`.loc[rows, columns]` selects both dimensions by label.
Pandas date slices include the end date, unlike the export's exclusive `stop`.
`.copy()` makes a working table before we add or change columns.
`.sort_index()` orders timestamps. `.rename(...)` here changes only the displayed copy.
Keep canonical series names when joining metadata or saving values for later analysis.

### Reshape to long form and join metadata

```python
# Turn the time index into a column, then unpivot each sensor column into rows.
long_table = table.rename_axis("time").reset_index().melt(
    id_vars="time", var_name="series", value_name="value",
)

# Each series should match one metadata row. The join checks that expectation.
long_table = long_table.merge(
    metadata.rename_axis("series").reset_index(),
    on="series", how="left", validate="many_to_one",
)
display(long_table.head(20))
```

`.reset_index()` moves the row index into a column.
`.melt(...)` retains `time` and creates `series` and `value` columns.
Missing values remain as rows with a missing `value`.
A left join keeps all value rows, including any with no matching metadata.
`validate="many_to_one"` raises an error if duplicate metadata keys would multiply rows.

### Group and summarize, then pivot back to wide form

```python
# Keep channels and units separate when summarizing sensor-day values.
block_summary = long_table.groupby(
    ["block", "channel", "unit"], dropna=False,
)["value"].agg(observed="count", median="median", lowest="min", highest="max")
display(block_summary)

# There is one value per time/series key in the existing daily summary.
wide_again = long_table.pivot(index="time", columns="series", values="value")
display(wide_again.head())
```

`.groupby(...)` forms groups and `.agg(...)` calculates named summaries.
`dropna=False` retains groups with missing labels. `count` excludes missing values.
Here `observed` counts retained sensor-day cells, not unique days or raw packets.
The median pools daily values from the selected probes within each group.
It is descriptive and does not make probes independent experimental replicates.

`.pivot(...)` uses unique time/series keys to recreate columns. It rejects duplicate keys.
`.pivot_table(..., aggfunc="median")` can instead aggregate repeated keys when that is
an explicit analytical choice. Do not use aggregation to conceal conflicting readings
or give repeated native tag copies extra weight.

### Derive changes, rolling views, and paired tables

```python
# Soil-water values use percent VWC, so changes are percentage points per daily row.
day_changes = table.diff()

# Average the past seven daily rows when at least five have values.
# Preserve missing cells at the plotted date so smoothing does not draw through gaps.
smoothed = table.rolling(window=7, min_periods=5).mean().where(table.notna())
display(day_changes.tail())
display(smoothed.tail())

# Compare only the first two selected series at times where both have values.
if len(series_columns) >= 2:
    paired_table = hourly.loc[:, series_columns[:2]].dropna()
    paired_table["difference"] = paired_table.iloc[:, 0] - paired_table.iloc[:, 1]
    display(paired_table.head())
```

`.diff()` subtracts the previous row and leaves a missing result if either value is missing.
It is not the six-hour regression slope used earlier.
`.rolling(...)` applies a moving window separately to each column.
This is a descriptive smoothing view. It does not replace `daily` or its cleaning rules.
`.iloc[:, 0]` selects a column by position rather than by its name.
The paired-table example chooses the first two series as an illustration.
Choose specific probes and inspect their metadata before interpreting the difference.

### Chart or save the derived view

```python
# Run section 5 first to define save_chart and its output directory.
if not table.empty:
    axis = table.plot(figsize=(12, 4), title="Selected moisture probes", ylabel="% VWC")
    axis.set_xlabel(analysis.TZ)
    save_chart("selected_moisture_example", axis.figure)

# Save a derived table beside this run's other results, retaining the time index.
long_table.to_csv(run_dir / "soil_water_long_example.csv", index=False)
```

`axis.figure` retrieves the figure containing the plotted axes.
The existing `save_chart` function displays and saves PNG/SVG copies in `chart_dir`.
The long table already has a `time` column, so `index=False` omits its row counter.
Rerunning these optional save commands replaces only those named derived files in this run.
They never use the source CSV as a save destination.
When a derived view informs a reported result, record its selection and extra cleaning rules
with the result. The original manifest does not automatically document these optional recipes.
""",
        ),
        (
            "markdown",
            r"""
## 14. Split matric potential and temperature into separate columns

The matric response stores two measurements in one text value. The first is matric
potential in kPa; the second is the temperature field. Split them into two named columns
so a temperature value never becomes part of the matric value.

These examples are optional. Copy each fenced block into a new code cell.
They create working tables and do not change the source CSV.

### Split ordinary two-field strings with Pandas

```python
import pandas as pd

# A small example works without reading the CSV or running preparation.
response_example = pd.DataFrame({
    "response": ["-9.9 16.6", "-10.7 17.", "-510.6 26", "0.0 14.0"],
})
# Split once on whitespace. expand=True produces two table columns.
fields = response_example["response"].str.split(n=1, expand=True)
fields = fields.reindex(columns=[0, 1])  # Keep two columns even for a one-field input.
split_example = response_example.copy()
# Convert each field separately; nonnumeric text becomes a missing value.
split_example["matric_kpa"] = pd.to_numeric(fields[0], errors="coerce")
split_example["temperature_field"] = pd.to_numeric(fields[1], errors="coerce")
display(split_example)
```

For `"-510.6 26"`, the result is `matric_kpa=-510.6` and `temperature_field=26`.
`[0]` selects the first split column and `[1]` selects the second.
`n=1` permits one split, and `expand=True` returns a table instead of a list in each cell.
The original response column remains beside the separated values.
`temperature_field` is the reported numeric field, not a unit conversion.
This direct string split is for ordinary pairs; use the parser below for framed responses.

### Separate fields from real cached records

Run the imports, configuration, and cached inventory section first in this kernel.
This reads at most 20 response rows from the selected native Parquet, without rescanning CSV.
Change `device` to the matric logger we want.

```python
# Pick one logger; SDI-12-LS-US915-5 is F upslope.
device = "SDI-12-LS-US915-5"
response_preview = analysis.to_pandas(
    dataset.raw.filter(
        (pl.col("device_name") == device)
        & pl.col("measurement").is_in([analysis.RAW, analysis.DIRECT])
    ).select("timestamp", "device_name", "measurement", "value"),
    limit=20,
)
```

`pl.col(...)` names a column in a lazy query. `&` combines the device and measurement
conditions. `.is_in(...)` accepts either response alias, and `.select(...)` chooses columns.
`limit=20` bounds the Pandas preview. Native aliases can produce repeated observations in
this preview; the prepared analysis tables already handle those aliases.

```python
from sensors.influxdb.matric_response import decode_response

# The shared parser handles ordinary pairs, signed SDI responses, and supported frames.
readings = response_preview["value"].map(decode_response)
split_responses = response_preview.copy()
split_responses["matric_kpa"] = readings.map(
    lambda reading: reading.potential_kpa if reading is not None else float("nan")
)
split_responses["temperature_field"] = readings.map(
    lambda reading: reading.temperature_raw if reading is not None else float("nan")
)
display(split_responses.head(20))

# Select matric alone. Only a missing matric value removes a row here.
matric_only = split_responses.loc[:, ["timestamp", "device_name", "matric_kpa"]].dropna(
    subset=["matric_kpa"]
)
display(matric_only.head(20))
```

`.map(...)` applies a function to each response. The parser returns a reading with separate
fields, or `None` if it cannot parse the response. The `lambda` expressions select each field.
`.loc[:, columns]` keeps all rows and only the listed columns.
`dropna(subset=["matric_kpa"])` checks matric alone; it does not require a temperature.
The separated values are parsed source fields. For the notebook's accepted, deduplicated
hourly matric series, use the existing analysis table rather than aggregating this preview.


### Select separate columns from the prepared hourly table

Run the aggregation section first. The response has already been split and decoded there.
Use the matric channel directly, keeping the second field in its own column if needed.

```python
# Inspect logger locations to choose the device, rather than guessing from its number.
display(metadata.loc[metadata.channel.eq("matric_potential_kpa")])

device = "SDI-12-LS-US915-5"
separate_hourly = hourly.loc[:, [
    device + "::matric_potential_kpa",
    device + "::temperature_second_field_raw",
]].rename(columns={
    device + "::matric_potential_kpa": "matric_kpa",
    device + "::temperature_second_field_raw": "temperature_field",
}).copy()
display(separate_hourly.head(20))

# Keep only matric for downstream comparisons. Temperature availability has no effect.
matric_hourly = separate_hourly.loc[:, ["matric_kpa"]].dropna(subset=["matric_kpa"])
display(matric_hourly.tail(20))
```

`device + "::channel"` constructs the existing series name.
`.rename(columns={old: new})` supplies shorter headings on the new table.
The time index stays attached, so both columns remain aligned by hour.
The raw second field receives no unit conversion. The matric column keeps the existing
accepted-value policy. To select daily matric values, use `daily` in place of `hourly`
and select only `device + "::matric_potential_kpa"`.
""",
        ),
    ]
