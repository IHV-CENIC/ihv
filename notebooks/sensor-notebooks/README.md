# Public Sensor Notebooks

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

`sensors.influxdb.sensor_export` owns selection, public reads, and export formats. It uses the
public defaults from `sensor_notebook` without private environment overrides. Exports retain
canonical measurement names and raw values, with one row per observation. UTC text timestamps
preserve their offset in CSV, JSON, and Excel. Each run writes a new directory in
`tmp/sensor-exports`, or `~/sensor-exports` in JupyterHub. Existing files are never replaced.
Long selections use daily query batches and write directly to disk. The output directory
receives files only after all batches succeed. Progress shows completed batches and
observations. Measurement discovery defaults to the last seven days of the selected interval.
Excel permits 1,048,575 observations plus the header. Use CSV or JSON for larger results.

The shared notebook generator also regenerates this export notebook and clears its outputs.

`sensors.influxdb.sensor_notebook_documents` owns both document templates, stable cell IDs,
kernel metadata, and cleared execution state. The generator owns audited definitions, output
filenames, ordered UTF-8 writes, and rejection of unexpected notebooks before any write.
