# Dashboard - Thingsboard and InfluxDB

Improve the usability of the existing Thingsboard dashboards and create new ones as needed to
surface key metrics and insights from the data. They are fed by the InfluxDB time-series
database.

## TODO

- [x] Access to the Thingsboard instance and InfluxDB database - what keys/credentials are
      necessary, and how to use them
  - [x] Documented in `dashboard/README.md`
  - [x] `dashboard/influxdb/influxdb-oss-v2-api.yml` contains API usage info but no credentials
  - [x] Added a credential checklist and safe usage notes without storing secrets in git
  - [x] Added `dashboard/influxdb-credentials.secret.yaml.example` as a local template for the
        live URL, org, bucket, and token values
  - [x] Added `dashboard/thingsboard-credentials.secret.yaml.example` as a local template for
        Thingsboard URL, auth, and dashboard ID handoff
  - [x] InfluxDB API credentials reference:
        <https://docs.influxdata.com/influxdb/v2/api/authentication/#basic-authentication-scheme>
  - [x] Thingsboard REST auth reference: <https://thingsboard.io/docs/reference/rest-api/>
  - [x] Confirmed that username/password login through `/api/auth/login` is enough for REST
        inspection; Swagger does not mint the API key for you

- [/] Review InfluxDB data schema and existing Thingsboard dashboards to understand what
  metrics are currently being collected and visualized, and identify any gaps or areas for
  improvement
  - [x] Static review of `dashboard/thingsboard/sensors_map.json` and
        `dashboard/thingsboard/soil_sensors.json` captured in `dashboard/README.md`
  - [x] Confirm measurements, buckets, and retention settings against the live InfluxDB
        instance once read access is available
  - [x] Confirmed live InfluxDB buckets: `_monitoring` (7d retention), `_tasks` (3d), and `ihv`
        (no retention expiry)
  - [x] Confirmed that the exported soil, CO2, humidity, temperature, and pressure widgets map
        to live `ihv` measurements
  - [x] Captured a live measurement tag and variable inventory in
        `dashboard/influxdb/VARIABLES`
  - [x] Confirmed live Thingsboard JWT login for a `TENANT_ADMIN` account and enumerated seven
        live dashboards, including `Sensors Map` and `Soil Sensors`
  - [x] Confirmed that the checked-in `Sensors Map` export still targets the live
        `Soil Sensors` dashboard ID `e25ef350-b06e-11f0-8a8d-81884817a768`
  - [x] Captured a live Thingsboard alias and widget-key inventory in
        `dashboard/thingsboard/VARIABLES`
    - [x] Create a new dashboard with live battery, uplink RSSI/SNR, and device-health metrics
          in `dashboard/thingsboard/device_health.json`
    - [x] Generate the new dashboard from the live `Soil Sensors` schema captured at
          `tmp/soil_sensors_live.json` plus the live tenant telemetry inventory in
          `tmp/thingsboard_telemetry_keys.json`
      - [x] Generate `dashboard/device_block_map.json` from `GIS/IHV Sensors - Sheet1.csv` plus
            live ThingsBoard `dev_eui` attributes so future dashboards can group devices by
            vineyard block without rejoining the GIS sheet by hand
      - [x] Add `tmp/sync_thingsboard_device_blocks.py` so the normalized block map can be
            written back into ThingsBoard as `SERVER_SCOPE` device attributes before
            block-aware dashboard work
    - [ ] Import `dashboard/thingsboard/device_health.json` into the live tenant and validate
          widget readability once dashboard write access is confirmed
