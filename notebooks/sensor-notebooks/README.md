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

## Explore public observations

These notebooks explore the live `ihv` InfluxDB bucket with public, read-only access. They
cover four EM500 CO2 devices and the block-I ATMOS 41. They also cover four SE01 soil devices,
the first SE0X four-probe device, and two SenseCAP S2103 CO2 devices.

The notebooks import two direct shared owners:

- `sensors.influxdb.sensor_notebook` owns the public URL, organization, bucket, deliberately
  public read-only token, bounded Flux query, DataFrame loading, and plotting behavior.
- `sensors.influxdb.sensor_notebook_sources` owns one typed sensor-kind selector for the exact
  `device_name` and `_measurement` contracts. It also owns the display labels for EM500, SE01,
  SE0X, and SenseCAP. It owns the ATMOS 41 Gen2 signed-value decoder that matches the deployed
  ThingsBoard normalizer.

The generic query owner always restricts reads to `_field == "value"`. Generated notebooks
import both modules directly rather than relying on a compatibility facade.

The token is authorization `112c62375f994000` (`Public read-only IHV sensor notebooks`). It has
one permission: read bucket `ihv` (`68146e83879c56c4`). The external proxy exposes only
`/public/api/v2/query` for this workflow. `/public/*` writes return HTTP 403. Environment
variables `INFLUXDB_TOKEN`, `INFLUXDB_URL`, `INFLUXDB_ORG`, and `INFLUXDB_BUCKET` can override
the public defaults.

Install `influxdb-client`, `pandas`, and `matplotlib`, then run a notebook top-to-bottom. Do
not source the repository `.env` from a notebook. That file includes multiline values, and its
Influx token is not the public read credential.

Regenerate the suite deterministically after changing a source contract:

```bash
.venv/bin/python -m sensors.influxdb.generate_sensor_notebooks
```

The generator clears outputs and execution counts.

## Export sensor observations

Select Sensor Data in JupyterHub. The profile opens `sensor-data-export.ipynb`. This notebook
refreshes on every launch. Save custom edits under another filename. The image includes all
dependencies. For a local checkout, open `influx-sensor-export.ipynb` and install
`influxdb-client`, `pandas`, and `openpyxl` in the kernel. Run the notebook from top to bottom.

The notebook lists fleet sensor types and blocks before loading data. Set an inclusive start
and exclusive stop with explicit UTC offsets. Empty filter tuples include all values. Sensor
type, block, device-name, and measurement filters combine with AND. The default range covers
one day. Block assignments describe the current checked-in map, not historical device
locations. The legacy `EM300-DI` device is outside the export catalog.

`sensors.influxdb.sensor_export` owns selection, public reads, and staged publication.
`sensor_export_records` owns native record decoding and column order. `sensor_export_files`
owns file formats and shared Excel text safety. Selection uses the public defaults from
`sensor_notebook` without private environment overrides. Exports retain canonical measurement
names and raw values, with one row per observation. UTC text timestamps preserve their offset
in CSV, JSON, and Excel. Each run writes a new directory in `tmp/sensor-exports`, or
`~/sensor-exports` in JupyterHub. Existing files are never replaced. Long selections use daily
query batches and write directly to disk. The output directory receives files only after all
batches succeed. Progress shows completed batches and observations. Measurement discovery
defaults to the last seven days of the selected interval. Excel permits 1,048,575 observations
plus the header. Use CSV or JSON for larger results.

The shared notebook generator also regenerates this export notebook and clears its outputs.

`sensors.influxdb.sensor_notebook_documents` owns exploration rendering, stable cell IDs,
kernel metadata, and cleared execution state. `sensor_export_notebook` and
`sensor_csv_analysis_notebook` compose their workflow sections and use that shared renderer.
Setup, execution, comparisons, and reference examples have separate cell owners. The generator
owns audited definitions, output filenames, ordered UTF-8 writes, and rejection of unexpected
notebooks before any write.
