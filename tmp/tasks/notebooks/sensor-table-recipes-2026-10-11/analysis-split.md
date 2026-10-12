# Sensor analysis notebook excerpt

## 14. Split matric potential and temperature into separate columns

The matric response stores two measurements in one text value. The first is matric potential in
kPa; the second is the temperature field. Split them into two named columns so a temperature
value never becomes part of the matric value.

These examples are optional. Copy each fenced block into a new code cell. They create working
tables and do not change the source CSV.

### Split ordinary two-field strings with Pandas

```python
import pandas as pd

# A small example works without reading the CSV or running preparation.
response_example = pd.DataFrame(
    {
        "response": ["-9.9 16.6", "-10.7 17.", "-510.6 26", "0.0 14.0"],
    }
)
# Split once on whitespace. expand=True produces two table columns.
fields = response_example["response"].str.split(n=1, expand=True)
fields = fields.reindex(columns=[0, 1])  # Keep two columns even for a one-field input.
split_example = response_example.copy()
# Convert each field separately; nonnumeric text becomes a missing value.
split_example["matric_kpa"] = pd.to_numeric(fields[0], errors="coerce")
split_example["temperature_field"] = pd.to_numeric(fields[1], errors="coerce")
display(split_example)
```

For `"-510.6 26"`, the result is `matric_kpa=-510.6` and `temperature_field=26`. `[0]` selects
the first split column and `[1]` selects the second. `n=1` permits one split, and `expand=True`
returns a table instead of a list in each cell. The original response column remains beside the
separated values. `temperature_field` is the reported numeric field, not a unit conversion.
This direct string split is for ordinary pairs; use the parser below for framed responses.

### Separate fields from real cached records

Run the imports, configuration, and cached inventory section first in this kernel. This reads
at most 20 response rows from the selected native Parquet, without rescanning CSV. Change
`device` to the matric logger you want.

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
`limit=20` bounds the Pandas preview. Native aliases can produce repeated observations in this
preview; the prepared analysis tables already handle those aliases.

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
`.loc[:, columns]` keeps all rows and only the listed columns. `dropna(subset=["matric_kpa"])`
checks matric alone; it does not require a temperature. The separated values are parsed source
fields. For the notebook's accepted, deduplicated hourly matric series, use the existing
analysis table rather than aggregating this preview.

### Select separate columns from the prepared hourly table

Run the aggregation section first. The response has already been split and decoded there. Use
the matric channel directly, keeping the second field in its own column if needed.

```python
# Inspect logger locations to choose the device, rather than guessing from its number.
display(metadata.loc[metadata.channel.eq("matric_potential_kpa")])

device = "SDI-12-LS-US915-5"
separate_hourly = (
    hourly.loc[
        :,
        [
            device + "::matric_potential_kpa",
            device + "::temperature_second_field_raw",
        ],
    ]
    .rename(
        columns={
            device + "::matric_potential_kpa": "matric_kpa",
            device + "::temperature_second_field_raw": "temperature_field",
        }
    )
    .copy()
)
display(separate_hourly.head(20))

# Keep only matric for downstream comparisons. Temperature availability has no effect.
matric_hourly = separate_hourly.loc[:, ["matric_kpa"]].dropna(subset=["matric_kpa"])
display(matric_hourly.tail(20))
```

`device + "::channel"` constructs the existing series name. `.rename(columns={old: new})`
supplies shorter headings on the new table. The time index stays attached, so both columns
remain aligned by hour. The raw second field receives no unit conversion. The matric column
keeps the existing accepted-value policy. To select daily matric values, use `daily` in place
of `hourly` and select only `device + "::matric_potential_kpa"`.
