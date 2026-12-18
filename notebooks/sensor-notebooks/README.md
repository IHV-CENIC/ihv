# Public Sensor Notebooks

## Analyze a sensor CSV

Open `sensor-data-analysis.ipynb` in the Sensor Data JupyterHub profile or an IHV checkout. The
Hub image includes the helpers and dependencies. Section 1a lists CSV files under
`~/sensor-exports`. In section 1b, edit the first line to
`CSV_FILE = "your-export-folder/sensor-data.csv"`, using a relative filename from that list.
Relative filenames are resolved under `EXPORT_DIR`, independent of the working directory. We
can also specify an absolute path. The cell prints the resolved `CSV_PATH` before reading. An
explicit `CSV_FILE` takes priority over the optional `IHV_SENSOR_CSV` environment variable. No
Hub export is chosen silently. A filename or file size does not prove completeness. Locally,
install `pandas`, `numpy`, `matplotlib`, and `polars>=2,<3` in the kernel. The local default
source is `ihv-sensor-data-2026.csv` at the repository root.

Run the cells in order. The notebook inventories every source channel and streams selected
native records to a new Parquet file. It decodes soil, matric, air, and ATMOS weather channels.
It retains raw values, native tags, duplicate counts, conflicting keys, and quality flags.
Hourly and daily summaries keep missing periods. Each soil probe retains a separate series.

After a kernel restart, saved output remains visible but Python variables are lost. Before
decoding in cell 10, run cells 2, 4, 6, and 8 in the current kernel. Select cell 10 and use
**Run > Run All Above Cells**, wait for the inventory completion message, then run cell 10.
This restores Python variables and reconnects to preparation or reuses completed disk caches.

Preparation caches persist under `OUTPUT_ROOT/sensor-analysis-cache` (by default
`~/ece514/sensor-analysis-cache` in Hub). The first preparation reads the CSV once into native
Parquet. Inventory and selections then use that file. Decoding saves one checkpoint per UTC
day. Partitioning reads at most 100,000 selected rows at a time and closes each output
fragment. Decoding combines all fragments for a day, keeping exact-time duplicate keys,
aliases, and fault flags together. Hourly and daily tables are cached too. New kernels and new
chart runs reuse completed stages; changing chart blocks or the matric reference does not
repeat preparation. Changing the CSV, selection, or relevant code selects or builds the
matching stages.

Cell 8 uses a detached worker by default (`BACKGROUND_PREPROCESS=True`). A notebook interrupt
or kernel restart stops the wait, but the worker continues while the Hub server runs. Rerun
cells 2, 4, 6, and 8 to reconnect. If the Hub server stops, the worker stops; rerunning resumes
from completed stages. The log shows completed decode batches and ongoing activity during long
stages. Only a successful stage writes its completion receipt. Partial or changed output files
are rebuilt into fresh attempt directories. Existing CSVs and working files remain intact.

`HASH_SOURCE=False` avoids an additional full-file read. Set it to `True` for a SHA-256
receipt; the hash is cached after the first successful calculation. Normal reuse checks source
path, size, modification/change times, inode, settings, code versions, and output-file
metadata. Those checks cannot detect source edits that preserve every checked attribute.
Completed receipts validate preparation, not export completeness or physical sensor accuracy.
Older working files without these receipts are retained but are not automatically reused.

The notebook includes block charts, coverage charts, paired probe comparisons, temperature
interpretations, raw spike inspection, drying slopes, rainfall timing, and threshold counts.
The default matric reference is -500 kPa. Threshold counts describe observed hours. They do not
establish an irrigation trigger. Temperature estimates remain separate from complete values. Ca
remains a separate block from Cc. The block charts omit Cc matric temperature.

Each run saves derived tables and a provenance receipt under
`~/ece514/sensor-data-analysis/<run-id>` in Hub or
`~/Downloads/ece514/sensor-data-analysis/<run-id>` locally. PNG and SVG chart copies go under
`charts/sensor-data-analysis/<run-id>` in the same output root. Existing files are retained.
Source CSV files stay unchanged. The notebook performs no model fitting or database writes.

Use `IHV_SENSOR_CSV` and `IHV_SENSOR_ANALYSIS_OUTPUT` for automated runs or different paths.
The streaming scan and working files support the full export. Available disk space must cover
native, selected, and decoded Parquet files. Only the first conversion of a source identity
requires a full CSV scan; new filters read cached native Parquet.

`sensors.influxdb.sensor_csv_analysis` owns reads, aggregation, comparisons, and plots. Saved
notebooks retain that calculation interface. `sensors.influxdb.sensor_csv_decoding` owns row
decoding, exact-key checks, and quality flags. `sensors.influxdb.sensor_csv_analysis_cache`
owns disk receipts, resumable preparation, and the detached worker. A user runtime installed
under `~/.ihv-analysis-runtime` takes priority over the image payload so saved notebook updates
can run without a server restart. `sensors.influxdb.matric_response` owns the response framing
and checksum parser. `sensor_csv_analysis_notebook` composes the analysis sections for the
shared document renderer. The suite generator also regenerates this notebook with clean
execution state. This notebook is available in the checkout and Hub image. Hub startup seeds
the analysis notebook only when it is absent, so saved analysis edits survive restarts. The
export notebook still refreshes on every launch.

## Export public observations

Select Sensor Data in JupyterHub, or open `influx-sensor-export.ipynb` in a local kernel. The
default notebook uses only the sanitized anonymous API. It requires no database token. Each
observation contains `time`, a stable `sensor` alias, `measurement`, and numeric `value`.
Personal token environment settings are ignored by this public client. Approved device metadata
is also available without a token. Add `include_metadata=True` to the export cell's
`load_public_readings` call:

```python
frame = load_public_readings(
    measurements,
    start=start.isoformat(),
    stop=stop.isoformat(),
    sensors=sensor_aliases,
    include_metadata=True,
)
```

This adds `device_name`, `dev_eui`, `block`, `label`, `slope`, `fix`, `description`,
`application_name`, `latitude`, `longitude`, and `altitude_asl_m` to each row. The same lookup
applies across all inventory devices and supported measurements. Metadata describes the
inventory snapshot at API deployment. Missing values remain null. Unmatched devices and
PurpleAir readings return null inventory metadata. The existing sensor alias stays unchanged.
The HTTP API uses `include_metadata=true`. See the
[public API contract](../../sensors/influxdb/public_api/README.md) for details. Raw packets and
radio metadata remain excluded.

Run the setup cell to list approved measurements. Set `measurements`, optional
`sensor_aliases`, and inclusive `start` and exclusive `stop` timestamps with UTC offsets. Each
window must be at most 31 days. The client follows pagination with fixed boundaries and loads
the selected window into memory. Reduce the window for large datasets or after a rate-limit
response.

Set `export_formats` to a tuple such as `("csv", "json", "xlsx")`. Each run creates a new
directory under `tmp/sensor-exports`, or `~/sensor-exports` in JupyterHub. Excel timestamps are
text to preserve their precision. Install `pandas` and, for Excel, `openpyxl` when running
locally. The offline analysis notebook also accepts these four-column public CSV exports. It
groups public aliases without inferring device names or blocks.

The old shared notebook token is inactive. The former `/public/api/v2/query` route is blocked.
`sensors.influxdb.public_pages` owns the public request, its retries, and the page checks.
`sensors.influxdb.public_readings` owns schema validation. `sensors.influxdb.public_client`
builds the DataFrame.

## Explore named devices or export raw observations

The named-device notebooks and `influx-private-sensor-export.ipynb` require an explicitly
provided personal read token. Request the minimum required bucket access from us. Enter it
through the notebook's hidden prompt, or set `INFLUXDB_TOKEN` in your private kernel
environment. Never save a token in a notebook cell, output, or Git. Do not source the
repository `.env` into a notebook. These workflows do not use a shared public credential.

The default authenticated URL is `https://nrp-thingsboard-influxdb.nrp-nautilus.io/primary`.
`INFLUXDB_URL`, `INFLUXDB_ORG`, and `INFLUXDB_BUCKET` can select another authorized dataset.
The `/primary/api/v2/query` endpoint requires a valid Influx token. Ordinary authenticated
`/api/v2/query` remains available through the standby-first route.

The private export notebook explains sensor-type, block, device-name, measurement, date, and
format selectors. Empty filter tuples include all authorized values. Filters combine with AND.
Block assignments describe the current checked-in map. Large exports use daily batches and
publish files only after all batches succeed. Excel permits 1,048,575 observations plus its
header. Use CSV or JSON for larger exports.

`sensor_export` owns authenticated selection and staged publication. `sensor_export_records`
owns decoding and column order. `sensor_export_files` owns output formats and Excel text
safety. Named-device exploration uses `sensor_notebook` and the typed `sensor_notebook_sources`
catalog.

## Regenerate the notebooks

After changing a source contract, run from the repository root:

```bash
.venv/bin/python -m sensors.influxdb.notebook_generation.generate_sensor_notebooks
```

The generator and its cell modules are in `sensors/influxdb/notebook_generation/`. The modules
that a notebook imports when it runs stay in `sensors/influxdb/`. Saved notebooks in JupyterHub
homes import them by that path, and the Hub never replaces a saved analysis notebook.

The generator writes both public and authenticated workflows with cleared outputs and execution
counts. It rejects unexpected notebook files before writing. Hub startup refreshes the default
export notebook on every launch; save personal edits under another filename. Saved analysis
notebooks remain intact.

The CSV analysis and export notebooks show the same matric response split guide. Its text is in
`sensors/influxdb/notebook_generation/sensor_notebook_matric_split.py`. Each notebook adds only
its own heading and its own example that reads response records.
