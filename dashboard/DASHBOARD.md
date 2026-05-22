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
  - [ ] InfluxDB API credentials reference:
        https://docs.influxdata.com/influxdb/v2/api/authentication/#basic-authentication-scheme

- [/] Review InfluxDB data schema and existing Thingsboard dashboards to understand what
  metrics are currently being collected and visualized, and identify any gaps or areas for
  improvement
  - [x] Static review of `dashboard/thingsboard/sensors_map.json` and
        `dashboard/thingsboard/soil_sensors.json` captured in `dashboard/README.md`
  - [ ] Confirm measurements, buckets, and retention settings against the live InfluxDB
        instance once read access is available
  - [ ] Compare the exported JSON dashboards with the deployed Thingsboard dashboards once UI
        access is available
