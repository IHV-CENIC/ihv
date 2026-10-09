# Dashboard - ThingsBoard and InfluxDB

**Service links:** [ThingsBoard](https://tb.nrp-nautilus.io/) ·
[InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/). See
[access requirements](README.md#access-checklist) and
[public dashboards](../../ACCESS.md#thingsboard-public-dashboards).

Improve the usability of the existing ThingsBoard dashboards and create new ones as needed to
surface key metrics and insights from the data. They are fed by the InfluxDB time-series
database.

## TODO

- [x] Access to the ThingsBoard instance and InfluxDB database - what keys/credentials are
      necessary, and how to use them
  - [x] Documented in `sensors/dashboard/README.md`
  - [x] `sensors/influxdb/influxdb-oss-v2-api.yml` contains API usage info but no credentials
  - [x] Added a credential checklist and safe usage notes without storing secrets in git
  - [x] Added `sensors/dashboard/influxdb-credentials.secret.yaml.example` as a local template
        for the live URL, org, bucket, and token values
  - [x] Added `sensors/dashboard/thingsboard-credentials.secret.yaml.example` as a local
        template for ThingsBoard URL, auth, and dashboard ID handoff
  - [x] InfluxDB API credentials reference:
        <https://docs.influxdata.com/influxdb/v2/api/authentication/#basic-authentication-scheme>
  - [x] ThingsBoard REST auth reference: <https://thingsboard.io/docs/reference/rest-api/>
  - [x] Confirmed that username/password login through `/api/auth/login` is enough for REST
        inspection. Swagger does not mint the API key for you

- [x] Review InfluxDB data schema and existing ThingsBoard dashboards to understand what
      metrics are currently being collected and visualized, and identify any gaps or areas for
      improvement
  - [x] Static review of `sensors/thingsboard/sensors_map.json` and
        `sensors/thingsboard/soil_sensors.json` captured in `sensors/dashboard/README.md`
  - [x] Confirm measurements, buckets, and retention settings against the live InfluxDB
        instance once read access is available
  - [x] Confirmed live InfluxDB buckets: `_monitoring` (7d retention), `_tasks` (3d), and `ihv`
        (no retention expiry)
  - [x] Confirmed that the exported soil, CO2, humidity, temperature, and pressure widgets map
        to live `ihv` measurements
  - [x] Captured a live measurement tag and variable inventory in `sensors/influxdb/VARIABLES`
  - [x] Confirmed live ThingsBoard JWT login for a `TENANT_ADMIN` account and enumerated seven
        live dashboards, including `Sensors Map` and `Soil Sensors`
  - [x] Confirmed that the checked-in `Sensors Map` export still targets the live
        `Soil Sensors` dashboard ID `e25ef350-b06e-11f0-8a8d-81884817a768`
  - [x] Captured a live ThingsBoard alias and widget-key inventory in
        `sensors/thingsboard/VARIABLES`
  - [x] Converted the public `Weather Station` dashboard to imperial display units without
        changing metric source telemetry: °F, mph, inHg, inches of rainfall, and miles for
        lightning distance. Selected-window rainfall accumulates converted interval values.
  - [x] Added the public `Growing Degree Days` dashboard with a 2020–2026 year dropdown and a
        January 1–September 30 visible range that excludes October 1. Historical years without
        vineyard telemetry show KSTS alone. 2026 compares corrected ATMOS against independent
        KSTS, with cumulative lines and daily bars for both sources. The live dashboard is
        `7268efb0-8b6a-11f1-8f07-39f8212df08f`.
  - [x] Added an independent multi-year cumulative GDD comparison card. It overlays solid KSTS
        lines for every 2020–2026 season and dashed corrected ATMOS where in-season vineyard
        data exists, currently 2026, without changing when the dashboard year dropdown changes.
  - [x] Added KSTS Weather.gov comparison data to `Growing Degree Days`. The nearest-station
        lookup resolves the vineyard to the ASOS station 5.429 miles away. A dedicated
        ThingsBoard device and hourly Kubernetes collector preserve temperature and humidity
        from the API's rolling recent window. Official NOAA daily archives provide temperature,
        humidity, and rainfall from 2020, while explicitly confirming that KSTS has no UV
        measurement.
  - [x] Materialized corrected ATMOS daily/cumulative GDD for all 209 complete 2026 days
        through July 28, using 186 ATMOS means and 23 auditable KSTS substitutions.
        Materialized the KSTS-only cumulative series through its last contiguous archive day,
        July 19, and stop before the current July 20–21 handoff gap between the lagging LCD
        file and rolling Weather.gov window.
  - [x] Audited existing ATMOS `airTemperature` history against retained signed raw packets.
        Corrected all 3,414 proven legacy plus-split defects plus 54 investigated cross-packet
        values after proving a unique source packet inside the 10-second write window for every
        row. Seven snapshot-bound batches completed without retries, every old value remains
        recoverable, and the full post-apply audit found zero disagreements.
    - [x] Create a new dashboard with live battery, uplink RSSI/SNR, and device-health metrics
          in `sensors/dashboard/thingsboard/device_health.json`
    - [x] Generate the new dashboard from the live `Soil Sensors` schema captured at
          `sensors/dashboard/thingsboard/soil_sensors_live.json` plus the live tenant telemetry
          inventory in `sensors/thingsboard/thingsboard_telemetry_keys.json`
    - [x] Create `sensors/dashboard/thingsboard/soil_sensors_by_block.json` by reusing the live
          `Soil Sensors` widget schema and regrouping those widgets by the canonical block
          order in `sensors/device_block_map.json`
    - [x] Update `sensors/dashboard/thingsboard/soil_sensors_by_block.json` so it renders one
          graph per block with all sensor datasources for that block merged into the same
          widget, and update the live `Soil Sensors by Block` dashboard in place at
          `0f2c97f0-5981-11f1-8f07-39f8212df08f`
    - [x] Preserve the live `Soil Sensors by Block` widget layout on regeneration, remove the
          matric series from that dashboard, and add quad soil sensors so the live/tracked
          dashboard now covers `P`, `Cc`, `B North`, `F`, and `Ca` while dropping `I`
    - [x] Combine the `Ca` and `Cc` soil graphs into one `Ca-Cc` widget so the live/tracked
          `Soil Sensors by Block` dashboard now renders four widgets: `P`, `Ca-Cc`, `B North`,
          and `F`
    - [x] Create `sensors/thingsboard/soil_matric_co2_by_block_slope.json` with fixed soil,
          matric, and CO2 metric columns, grouped by canonical block/slope pairs from
          `sensors/device_block_map.json`
    - [x] Reshape `sensors/thingsboard/soil_matric_co2_by_block_slope.json` to mirror the
          `Soil Sensors by Block` layout style: one grouped widget per block-group/slope pair,
          with eight widgets total (`B North`, `F`, `Ca-Cc`, and `P`, each split into `upslope`
          and `downslope`)
    - [x] Remove CO2 series from `sensors/thingsboard/soil_matric_co2_by_block_slope.json` so
          the grouped block/slope widgets stay on the soil/matric scale. CO2 will move to a
          separate dashboard later
    - [x] Import `sensors/dashboard/thingsboard/soil_sensors_by_block.json` into the live
          tenant as `Soil Sensors by Block` (`0f2c97f0-5981-11f1-8f07-39f8212df08f`) and verify
          the live export still matches the tracked JSON on repo-controlled fields
    - [x] Import `sensors/thingsboard/soil_matric_co2_by_block_slope.json` into the live tenant
          as `Soil, Matric, and CO2 by Block/Slope` (`0f8cb950-5981-11f1-8f07-39f8212df08f`)
          and verify the live export still matches the tracked JSON on repo-controlled fields
    - [x] Replace the mixed block/slope dashboard with split tracked/live dashboards:
      - [x] Generate `sensors/dashboard/thingsboard/soil_sensors_by_block_slope.json` and
            replace the live `Soil, Matric, and CO2 by Block/Slope` dashboard in place as
            `Soil Sensors by Block/Slope` (`0f8cb950-5981-11f1-8f07-39f8212df08f`)
      - [x] Generate `sensors/dashboard/thingsboard/matric_sensors_by_block.json` and import it
            as `Matric Sensors by Block` (`809e06b0-59ec-11f1-8f07-39f8212df08f`)
      - [x] Generate `sensors/dashboard/thingsboard/co2_by_block.json` and import it as
            `CO2 by Block` (`810be3b0-59ec-11f1-8f07-39f8212df08f`)
      - [x] Export all three live dashboards and verify they still match the tracked JSON on
            the repo-controlled fields
      - [x] Generate `sensors/device_block_map.json` from `GIS/IHV Sensors.csv` plus live
            ThingsBoard `dev_eui` attributes so future dashboards can group devices by vineyard
            block without rejoining the GIS sheet by hand
      - [x] Add `sensors/thingsboard/sync_thingsboard_device_blocks.py` so the normalized block
            map can be written back into ThingsBoard as `SERVER_SCOPE` device attributes before
            block-aware dashboard work - [x] Import
            `sensors/dashboard/thingsboard/device_health.json` into the live tenant and
            validate widget readability once dashboard write access is confirmed - [x]
            Propagate updated `GIS/IHV Sensors.csv` metadata (`label`, `slope`, confirmed
            `block`) into ThingsBoard and InfluxDB - Updated `GIS/IHV Sensors.csv` now carries
            per-device `Block`, `Label`, and `Slope` columns with complete data for all
            instrumented sensors.
    - Options analysis:

      **ThingsBoard (easiest, highest value now):**
      1. **Extend the existing attribute-sync pipeline** _(implemented)_ -
         `generate_device_block_map.py` now reads `Label` and `Slope` and includes them in
         `sensors/device_block_map.json`. `sync_thingsboard_device_blocks.py` now writes
         `slope` as a `SERVER_SCOPE` attribute alongside `block` and the canonical location
         fields, removes omitted managed keys when the mapping no longer supplies them, and
         updates the device entity `label`. Regenerate the map (requires live ThingsBoard) then
         re-run sync with `--apply`. Dashboard widgets can reference `${entityLabel}` in
         titles/legends because the sync updates the real ThingsBoard device `label` field via
         `POST /api/device` with the full device entity payload.

      **InfluxDB (choose one or combine):** 3. **Static `device_meta` bucket with Flux join**
      _(recommended for immediate value)_ - Write a one-time `device_meta` measurement to
      InfluxDB with one record per device, tagged by `dev_eui`, and field values for `block`,
      `label`, and `slope`. Dashboard Flux queries do `join()` on `dev_eui` / `device_name` at
      runtime to annotate any time-series with those labels. Script:
      `tmp/write_influxdb_device_meta.py` (to be created). Works immediately on all historical
      data. No ingestion pipeline changes. 4. **Add tags to the ingestion pipeline**
      _(forward-only, higher value long-term)_ - Push `block`, `label`, and `slope` as InfluxDB
      line-protocol tags at the ingest boundary (ChirpStack/TTN → Telegraf). Future writes
      carry the labels natively and Flux `filter(fn: (r) => r.block == "P")` works without a
      join. Historical data does not gain these tags without a read/delete/re-write cycle
      (non-trivial with InfluxDB OSS v2). Requires locating the ingestion-side config and
      re-deploying it. 5. **Hardcoded Flux map/CSV lookup** _(not recommended)_ - Embed the
      mapping as a Flux `dict`/`csv.from()` inside each query. Works with no infrastructure
      changes but duplicates the mapping in every query, creates ongoing maintenance burden,
      and does not scale.

    - [x] Update `generate_device_block_map.py` and `sync_thingsboard_device_blocks.py` to read
          `label`/`slope` from the updated CSV, sync `slope` as a `SERVER_SCOPE` attribute, and
          set the device entity `label`
    - [x] Regenerate `sensors/device_block_map.json` against the live tenant once ThingsBoard
          credentials are available (re-run `GIS/scripts/generate_device_block_map.py`)
    - [x] Re-run `python3 -m sensors.thingsboard.sync_thingsboard_device_blocks --apply` after
          regenerating the map to write refreshed `block`, `slope`, coordinates, legacy-key
          cleanup, managed-key cleanup, and device entity labels into ThingsBoard

- [ ] Consider optional static `device_meta` enrichment for historical Flux queries. The
      completed schema and dashboard review does not require this implementation. Retain the
      recorded option to create `tmp/write_influxdb_device_meta.py` without changing ingestion.
