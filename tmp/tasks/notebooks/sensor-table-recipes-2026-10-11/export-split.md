# Sensor export notebook excerpt

## Split matric potential and temperature into separate columns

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

### Separate fields from export preview records

After an export completes, use its small preview. The preview can contain no matric responses
if other measurements occupy its first rows. Use the analysis notebook's cached-record example
to inspect any chosen matric logger across the saved CSV.

```python
# Work on the bounded preview, not the whole CSV.
preview_for_split = result.preview.copy()
response_preview = preview_for_split.loc[
    preview_for_split["device_name"].astype("string").str.startswith("SDI-12-", na=False)
    & preview_for_split["measurement"].isin(
        [
            "device_frmpayload_data_data_sum",
            "device_frmpayload_data_datas_sum",
        ]
    ),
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
`.loc[:, columns]` keeps all rows and only the listed columns. `dropna(subset=["matric_kpa"])`
checks matric alone; it does not require a temperature. The separated values are parsed source
fields. For the notebook's accepted, deduplicated hourly matric series, use the existing
analysis table rather than aggregating this preview.
