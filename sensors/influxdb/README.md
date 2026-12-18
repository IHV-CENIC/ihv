# InfluxDB

**[Open InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/)** ·
[Access requirements](../dashboard/README.md#influxdb) ·
[Anonymous measurements](https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/measurements).

The InfluxDB UI requires a project account. Raw Flux queries require a scoped read token. The
anonymous API needs no account or token. Its default response contains time, sensor alias,
measurement and value. Add `include_metadata=true` to HTTP readings, or `include_metadata=True`
to the Python client, for eleven approved device identity, description and location fields.
Metadata lookup applies across all inventory devices and supported measurements. Missing
inventory values, unmatched devices and PurpleAir metadata remain null. See the API guide for
the field list and request limits.

- [Anonymous readings API](public_api/README.md)
- [Command-line CSV and JSON Lines exports](../sensor-exports/README.md)
- [Runtime images and deployment](runtime/README.md)
- [InfluxDB OSS v2 API reference](influxdb-oss-v2-api.yml)
- [Sensor-store reconciliation](../dashboard/README.md#in-cluster-sensor-store-reconciliation)

## Export count checks

The exporter uses daily batches with an inclusive start and exclusive stop. Use those batches
for export totals. Compare counts only with identical device filters and time bounds. A
successful monthly check does not qualify every interval or prove an older export correct.

The September 16 monthly-count discrepancy does not reproduce in the bounded February check on
October 11. The historical cause remains unproven. The
[disposition](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/influxdb/count-interval-disposition-2026-10-11.md)
retains the original counts, current evidence, and reopening criteria.

## Code folders

The modules at the folder root are the transports and the sensor notebook, export, and CSV
analysis modules. Several images stage them by path, and the sensor notebooks import them by
name, so they keep their paths. `management/` holds the InfluxDB management API tools: the
credential and request helpers, the Flux queries, the bucket inventory, the dashboard
variables, the bucket authorization type, and the read-token rotation. No image stages
`management/`, and we run its three commands locally. `runtime/`, `public_api/`, and
`notebook_generation/` hold the code for their images, and `diagnostics/` holds investigation
scripts.
