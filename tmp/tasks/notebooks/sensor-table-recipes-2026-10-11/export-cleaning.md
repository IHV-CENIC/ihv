# Sensor export notebook excerpt

## Inspect and clean a working copy

The exporter preserves raw values, native types, original tags, and source timestamps. It does
not correct units, remove sensor fault codes, or collapse repeated records. Use the analysis
notebook for the shared sensor decoding and quality policy. A cleaning operation changes a
derived table, not the saved raw export.

The examples below are optional. Copy a fenced block into a new code cell when needed. The
preview examples require a completed export and its `result` in the current kernel. They
operate on at most the first 20 exported observations. Preview counts cannot establish
whole-export coverage or total missingness. An empty selection or a preview without the chosen
measurement can produce an empty table. After a kernel restart, use the analysis notebook to
open a saved export rather than rerunning a large export merely to recover its preview.

### Inspect types, timestamps, and missing values

```python
import pandas as pd

# Work on a copy. Retain the original timestamp and value columns for comparison.
preview_table = result.preview.copy()
preview_table["time"] = pd.to_datetime(
    preview_table["timestamp"],
    format="ISO8601",
    utc=True,
    errors="coerce",
)
display(preview_table.dtypes)
display(preview_table.isna().sum())
display(preview_table.head())
```

`.dtypes` reports each column's current type. `.isna().sum()` counts missing cells. The native
`value` column may mix numbers and strings because measurements differ. `value_type` records
the source database type, which is distinct from the Pandas dtype. An empty string is not
automatically a missing value in an in-memory table. `errors="coerce"` makes invalid timestamp
text missing in the new `time` column. It does not delete rows or overwrite `timestamp`. UTC
parsing preserves instants. Converting them to local time later changes their display, not when
the observation occurred.

### Parse one known numeric measurement and retain conversion failures

```python
# Restrict conversion to CO2 readings. Raw matric responses contain more than one field.
co2_table = preview_table.loc[
    preview_table["measurement"].eq("device_frmpayload_data_co2"),
    ["time", "device_name", "block", "measurement", "value", "value_type", "source_tags_json"],
].copy()
co2_table["co2_numeric"] = pd.to_numeric(co2_table["value"], errors="coerce")
co2_table["time_valid"] = co2_table["time"].notna()
co2_table["value_parsed"] = co2_table["co2_numeric"].notna()
display(co2_table)

# This creates candidates for numeric analysis while keeping the audit table intact.
co2_candidates = co2_table.loc[co2_table["time_valid"] & co2_table["value_parsed"],].copy()
display(co2_candidates)
```

`.eq(...)` produces a row mask. `.loc[mask, columns]` selects rows and columns together.
`pd.to_numeric(...)` converts numeric text and makes conversion failures missing.
`value_parsed` means conversion succeeded. It does not check finiteness, units, fault codes, or
physical accuracy. Apply the shared decoder before treating values as accepted readings. Do not
convert the entire mixed `value` column blindly. A response such as `0.0 14.0` is a multi-field
record, not a malformed single number. A zero reading is not automatically missing. A large
reading needs a sensor-specific check.

### Inspect repeated keys before deciding what is a duplicate

```python
# Highlight repeated logical-key candidates without removing any source records.
same_key_rows = preview_table.loc[
    preview_table.duplicated(
        subset=["device_name", "measurement", "time"],
        keep=False,
    ),
]
display(same_key_rows)

# Full-row repetition is a separate diagnostic, including native tags and values.
display(preview_table.loc[preview_table.duplicated(keep=False)])
```

`keep=False` marks every row participating in a repeated key, including the first. Rows can
share a device, timestamp, and measurement but have different tags or values. Shared timestamps
across different devices are normal. Do not call `drop_duplicates("timestamp")` on sensor data.
Choose the record-identity rule first and retain conflicts for review. The analysis decoder
handles known aliases and native tag copies under its explicit key policy.

Missing block labels or coordinates affect location filters, not whether a raw value was
reported. Replace missing labels with display text only in a presentation copy. Do not invent
coordinates, fill missing measurements with zero, or adjust probes to force agreement. Save any
cleaned dataset under a new name with its cleaning rules and exclusion counts. For the full 11
GB export, use the analysis notebook's lazy Parquet queries and disk cache. Avoid loading the
entire CSV into Pandas for these examples.
