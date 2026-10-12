# Sensor analysis notebook excerpt

## 12. Clean data without losing the evidence

The workflow above already creates analytical values under explicit rules. The source CSV stays
unchanged. Cleaning decisions belong in a derived table, with the raw value and the reason for
exclusion retained for review.

### What the shared decoder already does

It parses timestamps as UTC and selects the configured interval and channels. Malformed
timestamps appear in the inventory's `invalid_timestamps` count. They cannot match the selected
date interval, so review that count before proceeding.

The decoder collapses native tag copies and matric response aliases into logical observations.
Its logical key contains device, measurement, and exact timestamp. Conflicting values or
block/slope metadata leave `accepted_value` missing. `source_rows` records how many native rows
contributed to the logical key. A single raw response can yield several decoded channels.
Decoded-channel counts therefore need not equal native-row counts.

For supported numeric channels, it rejects nonfinite numbers and known numeric fault codes.
Soil values at a device/time with a zero or conflicting status flag are excluded. Soil water
content outside 0 to 100 percent VWC is excluded. Missing status flags do not establish sensor
health. Matric parsing retains complete readings, estimates, and raw temperature fields
separately. Missing checksum bytes remain flagged. Recorded matric zeros remain zeros. A zero
value does not prove saturation, and a parsed number does not prove physical accuracy.

`number` holds the parsed channel value, where available. `accepted_value` holds the value used
by the shared aggregations. Inspect `quality`, `checksum_status`, and the raw `value` alongside
both columns. The -500 kPa reference is a threshold for comparison, not an outlier-removal
rule. Differences between nearby probes are evidence to investigate, not grounds for equalizing
them. A proposed unit correction or additional exclusion needs a reason and a recorded
interval. Keep uncertain values visible until the evidence supports that decision.

### Inspect a small decoded slice and its exclusions

These are optional examples. Copy each fenced block into a new code cell when needed. Run the
original setup and preparation through section 4 first. The examples query cached decoded
Parquet or existing summary tables. They do not scan the CSV again or alter the preparation
cache. Use section 5 first if you want to save the optional chart in the next section.

```python
# Build a lazy view of soil-water channels in two blocks. No full table is collected.
soil_slice = observations.filter(
    pl.col("block").is_in(["P", "Cc"]) & pl.col("channel").str.starts_with("soil_water")
).select(
    "time",
    "device_name",
    "block",
    "slope",
    "channel",
    "unit",
    "value",
    "number",
    "accepted_value",
    "quality",
    "checksum_status",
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

`.filter(...)` chooses rows and `.select(...)` chooses columns. `.is_in(...)` accepts either
listed block. `&` requires both block and channel conditions. `.count()` excludes null values,
while `.null_count()` counts exclusions. `clean_rows` follows the decoder's acceptance policy.
It is not a new calibration check. An empty result can mean the selected data contains no
matching channels. Keep a preview limit when collecting observations. A grouped table can still
be large if you group on high-cardinality fields such as exact timestamps.

### Inspect missingness and apply a stricter coverage rule to a copy

```python
# Counts cover the configured hourly grid, separately for each sensor series.
missing_summary = pd.DataFrame(
    {
        "observed_hours": hourly.count(),
        "missing_hours": hourly.isna().sum(),
        "missing_fraction": hourly.isna().mean(),
    }
)
display(missing_summary.sort_values("missing_fraction", ascending=False).head(20))

# Example stricter rule: require 20 observed hours rather than the default 18.
# This masks more days without changing daily, daily_hours, or the cache.
strict_daily = daily.copy().where(daily_hours >= 20)
display(strict_daily.head())
```

`.isna()` marks missing cells. Taking the mean of those Boolean marks gives a fraction. Missing
can mean no reading, a decoder exclusion, or insufficient daily coverage. Use the quality and
gap tables to distinguish those causes. `.where(condition)` retains matching cells and makes
other cells missing. It cannot recover days already excluded by the configured daily rule. A
lower coverage requirement needs summaries recomputed with that explicit setting.

Do not replace missing moisture, temperature, or rainfall with zero. A blanket `dropna()` on a
table with many sensors keeps only times observed by every sensor. For comparisons, select the
relevant pair first, then remove missing pairs. Interpolation or forward filling creates
derived estimates and needs a separate policy. It can conceal outages or cross a real wetting
event. The default workflow leaves gaps visible.
