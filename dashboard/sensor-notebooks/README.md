# Public Sensor Notebooks

These notebooks provide public, read-only exploration of the live `ihv` InfluxDB bucket. They
cover four EM500 CO2 devices, the block-I ATMOS 41, four SE01 soil devices, the first SE0X
four-probe device, and two SenseCAP S2103 CO2 devices.

The notebooks import two direct shared owners:

- `dashboard.influxdb.sensor_notebook` owns the public URL, organization, bucket, deliberately
  public read-only token, bounded Flux query, DataFrame loading, and plotting behavior; and
- `dashboard.influxdb.sensor_notebook_sources` owns one typed sensor-kind selector for the
  exact `device_name` and `_measurement` contracts, display labels for EM500, SE01, SE0X, and
  SenseCAP, and the ATMOS 41 Gen2 signed-value decoder aligned with the deployed ThingsBoard
  normalizer.

The generic query owner always restricts reads to `_field == "value"`; generated notebooks
import both modules directly rather than relying on a compatibility facade.

The token is authorization `112c62375f994000` (`Public read-only IHV sensor notebooks`). It has
one permission: read bucket `ihv` (`68146e83879c56c4`). The external proxy exposes only
`/public/api/v2/query` for this workflow; `/public/*` writes return HTTP 403. Environment
variables `INFLUXDB_TOKEN`, `INFLUXDB_URL`, `INFLUXDB_ORG`, and `INFLUXDB_BUCKET` can override
the public defaults.

Install `influxdb-client`, `pandas`, and `matplotlib`, then run a notebook top-to-bottom. Do
not source the repository `.env` from a notebook: it includes multiline values and its Influx
token is not the public read credential.

Regenerate the suite deterministically after changing a source contract:

```bash
.venv/bin/python -m dashboard.influxdb.generate_sensor_notebooks
```

The generator clears outputs and execution counts. On 2026-08-14, all 13 generated notebooks
executed top-to-bottom through the public route with non-empty live results. The audit ranged
from 335 rows for `SenseCAP-S2103-CO2-2` to 3,900 rows for the combined EM500 notebook; the
ATMOS notebook decoded 498 raw rows into 19 columns.
