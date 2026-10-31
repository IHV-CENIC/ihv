"""Authenticated export execution and discovery cells."""


def cells() -> list[tuple[str, str]]:
    """Return ordered authenticated export execution and discovery cells."""
    return [
        (
            "markdown",
            """
## Save the exports

Long date ranges are fetched in daily batches and written to disk as they arrive.
The progress display says `Exporting` while work continues and shows completed/total batches.
Its percentage measures the selected date range already exported, not a known fraction of rows.
Batches count planned daily windows. Timeout retries can split a window into smaller queries.
The planned total stays fixed, and a window completes only after all its pieces are written.
The observation total is estimated from the record rate in the time range exported so far.
The `~` marks an estimate. Gaps and changing reporting rates can make this estimate change.
The estimate appears after the first nonempty interval. No separate full-range count is needed.
`Finalizing files` means writing continues. Only `Export complete` confirms published files.
Wait for the final file paths.

Batching settings come from the selected `start` and `stop`, not `export_formats`.
Each query covers at most 24 hours. The last batch can be shorter.
Each query has a two-minute timeout. Timed-out windows split in half automatically.
Windows of one hour or less are not split further. A remaining query failure stops the export.
These limits are set by the shared exporter. `status` only controls the progress display.
A failed export does not publish partial files. We can rerun the export cell to try again.
The preview shows only the first 20 observations; all matching observations are exported.

Each row contains a UTC timestamp, device name, sensor type, current block, measurement name,
and value. It also includes `slope`, `latitude`, `longitude`, `label`, and `altitude_asl_m`.
Coordinates are latitude and longitude in decimal degrees.
Altitude is in meters above sea level.
These fields describe the current fleet map, not historical positions.
Missing metadata stays empty.
The export also includes `value_type` and `source_tags_json`.
`value_type` is the database's native type, such as `double`, `long`, or `string`.
`source_tags_json` retains the original series tags, \
including the device and application names.
These tags can distinguish source records that share a timestamp, measurement, and value.
The export keeps those records separate. \
It does not remove sensor sentinels or decode raw responses.
UTC timestamps retain nanosecond precision when the database supplies it.
Timestamp text retains its UTC offset in all formats. An empty result still
exports column headers to CSV and Excel, and an empty list to JSON.

Historical readings hidden by database field metadata became queryable \
after the October 4, 2026 repair.
New exports include the recovered readings. Saved exports do not refresh automatically.

The Hub saves files under `~/sensor-exports`. A local checkout uses `tmp/sensor-exports`.
Each run uses a new directory. Existing files are never replaced.

Set `export_formats` in the next cell to choose the files to generate:

- `("csv",)` generates CSV only (the default).
- `("xlsx",)` generates Excel only.
- `("csv", "xlsx")` generates CSV and Excel.
- `("csv", "json", "xlsx")` generates all three formats.

Keep the comma when choosing a single format. Each printed path is one generated file.
Existing exports from earlier runs remain in their original directories.

Each Excel workbook holds at most 1,048,575 observations plus its header.
Larger Excel exports split into `sensor-data-part-001.xlsx`, `sensor-data-part-002.xlsx`,
and so on. Every part repeats the column headers and preserves observation order.
Smaller Excel exports use `sensor-data.xlsx`. CSV and JSON each remain a single file.

**Output path commands.** `strftime("%Y%m%dT%H%M%S%fZ")` formats a UTC timestamp for a
folder name.
The fields represent year, month, day, hour, minute, second, and microsecond.
The `T` and `Z` are literal characters. `output_root / export_name` joins path components.
`IHV_SENSOR_EXPORT_DIR` selects the root when the environment variable is set.
The Hub sets it to `/home/jovyan/sensor-exports`.
To override it in this kernel, set an absolute path before running the save cell:

```python
os.environ["IHV_SENSOR_EXPORT_DIR"] = "/home/jovyan/sensor-exports"
```

`Path(...)` here does not expand a literal `~`. Use the full path for an override.
The exporter creates the new run directory. It rejects an existing directory with the same
name.

**Progress callback syntax.** `display(..., display_id=True)` returns a handle for one
output area.
`def show_export_progress(state):` defines a function that receives the export's current state.
`.update(Markdown(state.message()))` replaces the text in that area.
`status=show_export_progress` passes the function itself. Adding `()` would call it
immediately.
The exporter calls the function during the export, including finalization and completion.
The daily window and timeout limits are set in the helper, not arguments in this cell.
The row count so far is exact. The projected full-range total is approximate until
finalization.

**Export and result commands.** `result = None` clears the previous result reference.
`export_sensor_selection(...)` fetches records and writes the selected file formats.
This call runs in the notebook kernel. Keep the server running until it completes.
It has no disk checkpoint resume like the analysis cache.
A rerun starts a new export in a new folder.
`display(result.preview)` shows at most the first 20 rows after completion.
`for destination in result.paths:` prints each completed file path.
The expected result is a completion message, a preview table, and the saved paths.

""",
        ),
        (
            "code",
            """
# Markdown formats progress text. display() returns a handle when display_id=True.
from IPython.display import Markdown, display

# Keep the comma for a one-item tuple. Add other format names inside the tuple.
export_formats = ("csv",)  # Choose any combination of "csv", "json", and "xlsx".

# Use UTC date/time plus microseconds to give each export a new directory name.
export_name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
# The Hub config sets this environment variable to the persistent sensor-exports folder.
output_root = Path(
    os.environ.get("IHV_SENSOR_EXPORT_DIR", str(repo_root / "tmp/sensor-exports"))
)
# The Path / operator joins the output folder and this export's directory name.
output_dir = output_root / export_name
result = None  # Clear a previous result before starting a new export.

# Create one output area that the callback updates instead of adding many messages.
progress_display = display(Markdown("Starting export..."), display_id=True)


# Define the callback. The exporter passes a progress state to this function.
def show_export_progress(state):
    # Render the exporter's current counts, estimate, phase, and completion message.
    progress_display.update(Markdown(state.message()))


# Fetch daily windows and stream requested formats to disk with bounded memory.
result = export_sensor_selection(
    filters,
    output_dir,
    formats=export_formats,
    # Pass the function itself, without (). The exporter calls it as work progresses.
    status=show_export_progress,
)
# This code is reached only after all batches and file publication succeed.
print("Saved files (export complete):")
display(result.preview)
# Print every completed file path, including all parts of a large Excel export.
for destination in result.paths:
    print(destination)
""",
        ),
        (
            "markdown",
            """
## Try another selection

To export only CO2 observations from block P, set `blocks=("P",)` and
`measurements=("device_frmpayload_data_co2",)`. Run the selection and export cells again.
If no devices match, check the catalog. If no observations match, try a recent date range.

### List a sensor type's measurements and dtypes

Change `sensor_type` below to an exact value from the catalog's `sensor_type` column.
The cell lists the combined measurements observed across all devices of that sensor type
within at most the last seven days of our selected `start` and `stop`.
It ignores the other selection filters.
Expand the date range to find measurements that devices report less often.
An empty table means no observations matched.

`devices_reporting` counts devices with an observation for that measurement in the interval.
Measurement coverage can differ within a catalog sensor type and date range.
For EM500-CO2 devices, battery reports have a separate schedule: on network join and
about once per day. Routine sensor packets need not contain a battery field.
See the [Milesight uplink reference][em500-uplink].

[em500-uplink]: https://www.milesight.com/products/docs/en/em500-co2/\
protocol/em500/em500-co2-uplink.html
Use a range of several days to discover infrequently reported measurements.
A missing measurement does not by itself prove a sensor or ingestion fault.


The dtype is inferred separately for each measurement from its returned values.
`Int64`, `Float64`, `boolean`, and `string` describe the inferred pandas column types.
`object` can indicate mixed value types.
These are observed types, not a declared device schema.

**Discovery dates.** `.replace("Z", "+00:00")` normalizes the UTC suffix before date parsing.
`datetime.fromisoformat(...)` turns timestamp text into a datetime.
`max(selected_start, discovery_stop - timedelta(days=7))` picks the later start.
This caps discovery at seven days even when the export selection spans several months.
To inspect another phase, change the selection endpoints and rerun selection and discovery.
Increasing the seven-day cap can require substantially more memory.

**Loading and grouping.** `load_sensor_export(...)` queries and collects records into memory.
Use the disk export function above for large selections.
The nested `ExportFilters(...)` keeps the chosen dates and sensor type only.
`(sensor_type,)` is a tuple containing the variable's value, not the text `"sensor_type"`.
`.groupby("measurement")` yields each measurement name and its rows.
The list comprehension `[... for measurement, group in ...]` builds one summary row per group.

`group["value"].tolist()` extracts the observed values.
`pd.Series(...).convert_dtypes().dtype` infers their Pandas type.
`str(...)` turns that type into text for the table.
`.nunique()` counts distinct device names rather than observation rows.
`columns=[...]` fixes the output column names, including for an empty result.
Expect a table of exact measurement names, inferred types, and reporting-device counts.
Discovery does not save files or change our export settings.

""",
        ),
        (
            "code",
            """
# Pandas groups the small discovery selection and infers types from observed values.
import pandas as pd

# Copy an exact sensor_type from the catalog. Other selection filters are ignored here.
sensor_type = "EM500-CO2-915M"
# Normalize Z to +00:00, then parse the selected endpoint as an aware datetime.
discovery_stop = datetime.fromisoformat(filters.stop.replace("Z", "+00:00"))
# Limit discovery to the last seven days or the selected start, whichever is later.
discovery_start = max(
    datetime.fromisoformat(filters.start.replace("Z", "+00:00")),
    discovery_stop - timedelta(days=7),
)
# This helper collects the selected observations in memory, unlike the disk exporter.
type_observations = load_sensor_export(
    ExportFilters(
        start=discovery_start.isoformat(),
        stop=discovery_stop.isoformat(),
        # The trailing comma makes a one-item tuple containing this sensor type.
        sensor_types=(sensor_type,),
        measurements=(),
    )
)
# Build one table row per measurement observed during the discovery interval.
measurement_types = pd.DataFrame(
    [
        {
            "measurement": measurement,
            # Infer a Pandas dtype from values, independently for this measurement.
            "dtype": str(pd.Series(group["value"].tolist()).convert_dtypes().dtype),
            # Count distinct devices that reported at least one value in this group.
            "devices_reporting": group["device_name"].nunique(),
        }
        # Iterate over measurement names and their corresponding groups of observations.
        for measurement, group in type_observations.groupby("measurement")
    ],
    # Retain these column headers even when the discovery result has no rows.
    columns=["measurement", "dtype", "devices_reporting"],
)
display(measurement_types)
""",
        ),
    ]
