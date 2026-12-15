# ThingsBoard

**[Open ThingsBoard](https://tb.nrp-nautilus.io/)** ·
[Public dashboards](../../ACCESS.md#thingsboard-public-dashboards). Sign in with a project
account for tenant access. Anonymous dashboard routes and populated charts passed verification
on October 14, 2026. See the public dashboard guide for access links.

The [legacy HTTP endpoint](http://thingsboard.nrp-nautilus.io:8080/) also serves the tenant.

- [Dashboard inventory and access](../dashboard/README.md)
- [Native runtime and supporting services](k8s/native/README.md)
- [Upgrade and rollback runbook](UPGRADE.md)

## Module folders

The modules at the folder root are shared by every workflow: authentication, transport,
telemetry reads and writes, device queries, and dashboard variables. Each subfolder holds one
workflow. The first three hold telemetry that we derive or replay into ThingsBoard. The next
three operate the tenant and its native stack. `weather_gov/` archives Weather.gov station
observations in a reference device. Each subfolder imports the root modules, and no root module
imports a subfolder. `tests/sensors/thingsboard/test_family_import_direction.py` keeps this
direction.

| Folder            | Contents                                                                                                                                                                                                                                                                                                         |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `gdd/`            | Growing degree days. `daily_contract.py` sets the seasons, the vineyard calendar, and the ATMOS 41 and KSTS device IDs. The `block_*` modules build corrected block series. The `hybrid_*` modules fill ATMOS gaps with KSTS temperatures. The `ksts_*` modules read the NOAA reference station archive.         |
| `rainfall/`       | Rolling-rainfall calculated fields on the ATMOS 41: the field contract, the missing-only backfill, and the reconcile command.                                                                                                                                                                                    |
| `apogee_uv/`      | Apogee SU-221 UV replay: `records.py` decodes packets, `replay_sources.py` reads ThingsBoard, `replay_execution.py` writes, and `backfill.py` is the command.                                                                                                                                                    |
| `rule_chains/`    | Root rule-chain updates: the shared `command.py`, `metadata.py`, and `scripts.py`, the ATMOS 41 normalizer and sensor sanitizer plans, their `sync_*` commands, and the two checked-in JavaScript transforms.                                                                                                    |
| `upgrade_backup/` | The guarded pre-upgrade backup and clone drill. `backup.py` is the command, and it streams `backup_remote.sh` and `drill_remote.sh` into the manager container. See the [upgrade runbook](UPGRADE.md).                                                                                                           |
| `kafka/`          | Kafka topic durability: `state.py` parses captured output, `plan.py` builds the plan, `kubernetes_io.py` reads and changes the cluster, and `topic_durability.py` is the command.                                                                                                                                |
| `weather_gov/`    | Weather.gov reference station: `station.py` picks the nearest station, `client.py` and `observations.py` read the API, `observation_pages.py` and `telemetry.py` decode it, and `observation_sync.py` is the collector command. `provision_reference.py` creates the reference device and deploys the collector. |

The `backfill_*` modules in `gdd/` are the commands. Run each one with
`python -m sensors.thingsboard.gdd.<module>`.

## Weather.gov image and module contract

The collector runs `sensors.thingsboard.weather_gov.observation_sync`. Each qualified image
imports this module and starts its CLI through the shared failure harness. No qualified image
imports the older `dashboard.thingsboard.weather_gov_observation_sync` path.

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
