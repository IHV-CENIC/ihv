# Sensor analysis notebook excerpt

## 13. Manipulate tables for different questions

`observations` is a lazy table in long form: one decoded channel per logical record. `hourly`
and `daily` are wide Pandas tables: timestamps are rows and sensor series are columns.
`metadata` connects each series name to its device, channel, units, block, and slope. Use long
form for grouping and metadata filters. Use wide form for time plots and paired values. The
examples below build on each other and keep the original tables unchanged.

### Select columns and dates, then sort or rename the view

```python
# Keep moisture series in P or Cc, using metadata rather than column-name guesses.
series_columns = metadata.index[
    metadata["block"].isin(["P", "Cc"]) & metadata["channel"].str.startswith("soil_water")
].tolist()

# Pandas label slices include both endpoints. These dates use the table's local timezone.
table = daily.loc["2026-06-01":"2026-08-31", series_columns].copy()
table = table.sort_index()
display(table.head())

# Cosmetic names can change in a display view while canonical series keys stay intact.
display(table.rename(columns=lambda name: name.replace("::", " / ")).head())
```

`.loc[rows, columns]` selects both dimensions by label. Pandas date slices include the end
date, unlike the export's exclusive `stop`. `.copy()` makes a working table before you add or
change columns. `.sort_index()` orders timestamps. `.rename(...)` here changes only the
displayed copy. Keep canonical series names when joining metadata or saving values for later
analysis.

### Reshape to long form and join metadata

```python
# Turn the time index into a column, then unpivot each sensor column into rows.
long_table = (
    table.rename_axis("time")
    .reset_index()
    .melt(
        id_vars="time",
        var_name="series",
        value_name="value",
    )
)

# Each series should match one metadata row. The join checks that expectation.
long_table = long_table.merge(
    metadata.rename_axis("series").reset_index(),
    on="series",
    how="left",
    validate="many_to_one",
)
display(long_table.head(20))
```

`.reset_index()` moves the row index into a column. `.melt(...)` retains `time` and creates
`series` and `value` columns. Missing values remain as rows with a missing `value`. A left join
keeps all value rows, including any with no matching metadata. `validate="many_to_one"` raises
an error if duplicate metadata keys would multiply rows.

### Group and summarize, then pivot back to wide form

```python
# Keep channels and units separate when summarizing sensor-day values.
block_summary = long_table.groupby(
    ["block", "channel", "unit"],
    dropna=False,
)["value"].agg(observed="count", median="median", lowest="min", highest="max")
display(block_summary)

# There is one value per time/series key in the existing daily summary.
wide_again = long_table.pivot(index="time", columns="series", values="value")
display(wide_again.head())
```

`.groupby(...)` forms groups and `.agg(...)` calculates named summaries. `dropna=False` retains
groups with missing labels. `count` excludes missing values. Here `observed` counts retained
sensor-day cells, not unique days or raw packets. The median pools daily values from the
selected probes within each group. It is descriptive and does not make probes independent
experimental replicates.

`.pivot(...)` uses unique time/series keys to recreate columns. It rejects duplicate keys.
`.pivot_table(..., aggfunc="median")` can instead aggregate repeated keys when that is an
explicit analytical choice. Do not use aggregation to conceal conflicting readings or give
repeated native tag copies extra weight.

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

`.diff()` subtracts the previous row and leaves a missing result if either value is missing. It
is not the six-hour regression slope used earlier. `.rolling(...)` applies a moving window
separately to each column. This is a descriptive smoothing view. It does not replace `daily` or
its cleaning rules. `.iloc[:, 0]` selects a column by position rather than by its name. The
paired-table example chooses the first two series as an illustration. Choose specific probes
and inspect their metadata before interpreting the difference.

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

`axis.figure` retrieves the figure containing the plotted axes. The existing `save_chart`
function displays and saves PNG/SVG copies in `chart_dir`. The long table already has a `time`
column, so `index=False` omits its row counter. Rerunning these optional save commands replaces
only those named derived files in this run. They never use the source CSV as a save
destination. When a derived view informs a reported result, record its selection and extra
cleaning rules with the result. The original manifest does not automatically document these
optional recipes.
