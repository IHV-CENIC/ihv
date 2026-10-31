"""Authenticated export table and response examples."""


def cells() -> list[tuple[str, str]]:
    """Return ordered authenticated export table and response examples."""
    return [
        (
            "markdown",
            r"""
## Inspect and clean a working copy

The exporter preserves raw values, native types, original tags, and source timestamps.
It does not correct units, remove sensor fault codes, or collapse repeated records.
Use the analysis notebook for the shared sensor decoding and quality policy.
A cleaning operation changes a derived table, not the saved raw export.

The examples below are optional. Copy a fenced block into a new code cell when needed.
The preview examples require a completed export and its `result` in the current kernel.
They operate on at most the first 20 exported observations.
Preview counts cannot establish whole-export coverage or total missingness.
An empty selection or a preview without the chosen measurement can produce an empty table.
After a kernel restart, use the analysis notebook to open a saved export rather than
rerunning a large export merely to recover its preview.

### Inspect types, timestamps, and missing values

```python
import pandas as pd

# Work on a copy. Retain the original timestamp and value columns for comparison.
preview_table = result.preview.copy()
preview_table["time"] = pd.to_datetime(
    preview_table["timestamp"], format="ISO8601", utc=True, errors="coerce",
)
display(preview_table.dtypes)
display(preview_table.isna().sum())
display(preview_table.head())
```

`.dtypes` reports each column's current type. `.isna().sum()` counts missing cells.
The native `value` column may mix numbers and strings because measurements differ.
`value_type` records the source database type, which is distinct from the Pandas dtype.
An empty string is not automatically a missing value in an in-memory table.
`errors="coerce"` makes invalid timestamp text missing in the new `time` column.
It does not delete rows or overwrite `timestamp`.
UTC parsing preserves instants. Converting them to local time later changes their display,
not when the observation occurred.

### Parse one known numeric measurement and retain conversion failures

```python
# Restrict conversion to CO2 readings. Raw matric responses contain more than one field.
co2_table = preview_table.loc[
    preview_table["measurement"].eq("device_frmpayload_data_co2"),
    ["time", "device_name", "block", "measurement", "value",
     "value_type", "source_tags_json"],
].copy()
co2_table["co2_numeric"] = pd.to_numeric(co2_table["value"], errors="coerce")
co2_table["time_valid"] = co2_table["time"].notna()
co2_table["value_parsed"] = co2_table["co2_numeric"].notna()
display(co2_table)

# This creates candidates for numeric analysis while keeping the audit table intact.
co2_candidates = co2_table.loc[
    co2_table["time_valid"] & co2_table["value_parsed"],
].copy()
display(co2_candidates)
```

`.eq(...)` produces a row mask. `.loc[mask, columns]` selects rows and columns together.
`pd.to_numeric(...)` converts numeric text and makes conversion failures missing.
`value_parsed` means conversion succeeded. It does not check finiteness, units, fault codes,
or physical accuracy. Apply the shared decoder before treating values as accepted readings.
Do not convert the entire mixed `value` column blindly. A response such as `0.0 14.0`
is a multi-field record, not a malformed single number.
A zero reading is not automatically missing. A large reading needs a sensor-specific check.

### Inspect repeated keys before deciding what is a duplicate

```python
# Highlight repeated logical-key candidates without removing any source records.
same_key_rows = preview_table.loc[
    preview_table.duplicated(
        subset=["device_name", "measurement", "time"], keep=False,
    ),
]
display(same_key_rows)

# Full-row repetition is a separate diagnostic, including native tags and values.
display(preview_table.loc[preview_table.duplicated(keep=False)])
```

`keep=False` marks every row participating in a repeated key, including the first.
Rows can share a device, timestamp, and measurement but have different tags or values.
Shared timestamps across different devices are normal.
Do not call `drop_duplicates("timestamp")` on sensor data.
Choose the record-identity rule first and retain conflicts for review.
The analysis decoder handles known aliases and native tag copies under its explicit key policy.

Missing block labels or coordinates affect location filters, not whether a raw value was
reported.
Replace missing labels with display text only in a presentation copy.
Do not invent coordinates, fill missing measurements with zero, or adjust probes to force
agreement.
Save any cleaned dataset under a new name with its cleaning rules and exclusion counts.
For the full 11 GB export, use the analysis notebook's lazy Parquet queries and disk cache.
Avoid loading the entire CSV into Pandas for these examples.
""",
        ),
        (
            "markdown",
            r"""
## Manipulate the catalog and preview tables

A DataFrame is a table with labelled rows and columns.
The catalog describes current devices. The preview contains a small sample of reported
observations.
The examples below follow the cleaning examples above and create separate views.
They do not change `filters`, publish another export, or modify the saved files.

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

`.isin(...)` accepts either listed block. Combine row masks with `&` for AND or `|` for OR.
Put each comparison in parentheses before combining masks.
`.rename(columns={old: new})` changes a column label.
`.fillna(...)` supplies display text only for the copied label column here.
`.sort_values(...)` orders rows by the listed columns.
`.reset_index(drop=True)` replaces the old row labels with a sequential counter.

### Group counts and summarize a selected numeric view

```python
# Catalog counts describe devices, not observations or reporting frequency.
counts_by_block = catalog.groupby(
    ["block", "sensor_type"], dropna=False,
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

`.groupby(...)` collects rows with the same labels.
Named `.agg(...)` arguments pair an input column with an operation and name the output.
`nunique` counts distinct devices. `count` counts nonmissing numeric cells.
`dropna=False` keeps groups with missing labels.
The exported preview is the first 20 rows, not a random sample of the selected time range.
Its medians and device counts cannot stand in for full-range statistics.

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

`.transform(...)` returns one value per input row, aligned to the original index.
It lets a group statistic sit beside each observation.
The difference describes this preview. It is not a calibration offset or a correction.
`value`, native tags, and the parsed numeric column remain available for comparison.

### Pivot observations into columns and melt them back into rows

```python
# A pivot requires a unique key for each output cell. Stop rather than hiding conflicts.
if co2_candidates.duplicated(subset=["time", "device_name"]).any():
    print("Inspect repeated time/device keys before pivoting this raw preview.")
else:
    co2_wide = co2_candidates.pivot(
        index="time", columns="device_name", values="co2_numeric",
    ).sort_index()
    display(co2_wide)
    co2_long = co2_wide.rename_axis("time").reset_index().melt(
        id_vars="time", var_name="device_name", value_name="co2_numeric",
    )
    display(co2_long.head(20))
```

`.pivot(...)` makes timestamps the rows and devices the columns.
`.melt(...)` reverses the layout into one time/device/value row per cell.
It also includes missing cells introduced by the wide layout.
Use the decoded analysis tables for full-series comparisons and temporal aggregation.
Keep measurement names and units separate when reshaping several different channels.
For metadata joins, use `.merge(..., on="device_name", how="left", validate="many_to_one")`
with a device catalog that has one row per device. Validation prevents accidental row
multiplication.
""",
        ),
        (
            "markdown",
            r"""
## Split matric potential and temperature into separate columns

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

### Separate fields from export preview records

After an export completes, use its small preview. The preview can contain no matric
responses if other measurements occupy its first rows. Use the analysis notebook's
cached-record example to inspect any chosen matric logger across the saved CSV.

```python
# Work on the bounded preview, not the whole CSV.
preview_for_split = result.preview.copy()
response_preview = preview_for_split.loc[
    preview_for_split["device_name"].astype("string").str.startswith("SDI-12-", na=False)
    & preview_for_split["measurement"].isin([
        "device_frmpayload_data_data_sum", "device_frmpayload_data_datas_sum",
    ]),
    ["timestamp", "device_name", "measurement", "value"],
].copy()
```

`.str.startswith(...)` filters matric loggers and `.isin(...)` selects response measurements.
An empty `response_preview` means these records are absent from the small preview; it says
nothing about the full export.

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
""",
        ),
    ]
