# Sensor export notebook excerpt

## Manipulate the catalog and preview tables

A DataFrame is a table with labelled rows and columns. The catalog describes current devices.
The preview contains a small sample of reported observations. The examples below follow the
cleaning examples above and create separate views. They do not change `filters`, publish
another export, or modify the saved files.

### Filter, select, rename, and sort catalog columns

```python
# Select current devices in either listed block, keeping only useful display columns.
catalog_view = catalog.loc[
    catalog["block"].isin(["P", "Cc"]),
    ["device_name", "sensor_type", "block", "slope", "label"],
].copy()

# Change a presentation label and row order, without changing catalog join keys.
catalog_view = catalog_view.rename(columns={"label": "display_label"})
catalog_view["display_label"] = catalog_view["display_label"].replace("", pd.NA)
catalog_view["display_label"] = catalog_view["display_label"].fillna("(missing label)")
catalog_view = catalog_view.sort_values(
    ["block", "device_name"],
).reset_index(drop=True)
display(catalog_view)
```

`.isin(...)` accepts either listed block. Combine row masks with `&` for AND or `|` for OR. Put
each comparison in parentheses before combining masks. `.rename(columns={old: new})` changes a
column label. `.fillna(...)` supplies display text only for the copied label column here.
`.sort_values(...)` orders rows by the listed columns. `.reset_index(drop=True)` replaces the
old row labels with a sequential counter.

### Group counts and summarize a selected numeric view

```python
# Catalog counts describe devices, not observations or reporting frequency.
counts_by_block = catalog.groupby(
    ["block", "sensor_type"],
    dropna=False,
).agg(devices=("device_name", "nunique"))
display(counts_by_block.sort_values("devices", ascending=False))

# Preview summaries describe only the parsed CO2 candidates in this small sample.
co2_summary = co2_candidates.groupby("device_name", dropna=False).agg(
    rows=("co2_numeric", "count"),
    median=("co2_numeric", "median"),
    lowest=("co2_numeric", "min"),
    highest=("co2_numeric", "max"),
)
display(co2_summary)
```

`.groupby(...)` collects rows with the same labels. Named `.agg(...)` arguments pair an input
column with an operation and name the output. `nunique` counts distinct devices. `count` counts
nonmissing numeric cells. `dropna=False` keeps groups with missing labels. The exported preview
is the first 20 rows, not a random sample of the selected time range. Its medians and device
counts cannot stand in for full-range statistics.

### Add derived columns without losing the raw values

```python
# Align each row with its device's median from this preview, then calculate a difference.
co2_derived = co2_candidates.copy()
co2_derived["device_preview_median"] = co2_derived.groupby(
    "device_name",
)["co2_numeric"].transform("median")
co2_derived["difference_from_preview_median"] = (
    co2_derived["co2_numeric"] - co2_derived["device_preview_median"]
)
display(co2_derived)
```

`.transform(...)` returns one value per input row, aligned to the original index. It lets a
group statistic sit beside each observation. The difference describes this preview. It is not a
calibration offset or a correction. `value`, native tags, and the parsed numeric column remain
available for comparison.

### Pivot observations into columns and melt them back into rows

```python
# A pivot requires a unique key for each output cell. Stop rather than hiding conflicts.
if co2_candidates.duplicated(subset=["time", "device_name"]).any():
    print("Inspect repeated time/device keys before pivoting this raw preview.")
else:
    co2_wide = co2_candidates.pivot(
        index="time",
        columns="device_name",
        values="co2_numeric",
    ).sort_index()
    display(co2_wide)
    co2_long = (
        co2_wide.rename_axis("time")
        .reset_index()
        .melt(
            id_vars="time",
            var_name="device_name",
            value_name="co2_numeric",
        )
    )
    display(co2_long.head(20))
```

`.pivot(...)` makes timestamps the rows and devices the columns. `.melt(...)` reverses the
layout into one time/device/value row per cell. It also includes missing cells introduced by
the wide layout. Use the decoded analysis tables for full-series comparisons and temporal
aggregation. Keep measurement names and units separate when reshaping several different
channels. For metadata joins, use
`.merge(..., on="device_name", how="left", validate="many_to_one")` with a device catalog that
has one row per device. Validation prevents accidental row multiplication.
