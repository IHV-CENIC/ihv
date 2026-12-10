# ThingsBoard

**[Open ThingsBoard](https://tb.nrp-nautilus.io/)** ·
[Public dashboards](../../ACCESS.md#thingsboard-public-dashboards). Sign in with a project
account for tenant access. Anonymous dashboard routes and populated charts passed verification
on October 14, 2026. See the public dashboard guide for access links.

The [legacy HTTP endpoint](http://thingsboard.nrp-nautilus.io:8080/) also serves the tenant.

- [Dashboard inventory and access](../dashboard/README.md)
- [Native runtime and supporting services](k8s/native/README.md)
- [Upgrade and rollback runbook](UPGRADE.md)

## Weather.gov image and module contract

The running collector and the checked-in deployment use different qualified image versions. The
running image uses `dashboard.thingsboard.weather_gov_observation_sync`. The checked-in image
uses `sensors.thingsboard.weather_gov_observation_sync`. Each image imports its own module and
starts its CLI through the shared failure harness. Neither image imports the other module path.
The working collector remains unchanged.

The native import and CLI results are recorded in
[`weather-gov-image-entrypoints.json`](../../tests/fixtures/weather-gov-image-entrypoints.json).
The deployment test binds the manifest's exact image digest to its qualified module. This
prevents an image-only update or a module-only update from mixing these release contracts.

Before changing the image pin, qualify both module imports in that exact digest. Run the
selected CLI with `--help` through the failure harness, without application credentials or a
service-account token. Update the fixture, image digest and module together. Preserve the
existing arguments, schedule, source access and notification policy. Import and CLI startup
proof does not establish telemetry delivery or production activation for a new image.

## Telemetry storage reads

`ts_kv.py` owns the two storage contracts that direct SQL reads of ThingsBoard telemetry use.
Each caller keeps its own query. ThingsBoard stores each value in one typed column of `ts_kv`:
`dbl_v`, `long_v`, `str_v`, or `bool_v`. A query selects `value_columns(alias)`, and
`source_value_from_columns` decodes those columns in the same order. A row with no populated
column, or with more than one, has no value. ThingsBoard names each key by an ID from
`key_dictionary`. `key_ids` and `key_id` read named keys, and `frame_counter_key_id` reads the
`f_cnt` key that packet reads join on. `payload_key_ids` reads the decoded `data_*` keys, and
`packet_key_ids` adds `f_cnt` and `f_port` to them. The ChirpStack reconcilers, the InfluxDB
backfills, and the sensor diagnostics use this module. Tests stop any other sensor module from
writing the column list or selecting from `key_dictionary`. A query can still join
`key_dictionary` to name its keys.
