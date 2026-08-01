<!-- working-on: audit the ATMOS 41 weather station configuration in chirpstack/influxdb/thingsboard and confirm that it's consistent with the documentation -->

# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- thingsboard/chirpstack:
  - generate chirpstack.json: export all sensor configurations and document in this file
  - create CHIRPSTACK.md - document ihv's chirpstack implementation, including all sensors
  - matric sensor parsing - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - earthquake sensor - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - co2 6 transmit rate - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - EM300-DI pulse counter - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - add uv sensor to thingsboard from chirpstack; review product documentation and confirm
    configuration in thingsboard/chirpstack is accurate
  - add rainfall data to soil moisture dashboards

- shade - quantify sunlight dappling
- look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side of
  leaf = less green

## Pending Tasks

- [x] roll out code updates to cluster and verify functionality; audit configmaps and integrate
      code into images where possible

- [ ] integrate the purpleair sensor (<http://192.168.1.43/json>) with
      chirpstack/thingsboard/influxdb sensor logging stack

- [/] audit the ATMOS 41 weather station configuration in chirpstack/influxdb/thingsboard and
  confirm that it's consistent with the documentation (s3 'ihv-cenic/IHV_UPLOAD/sensor
  reference/ATMOS 41 weather station'); the values in the thingboard dashboard don't seem
  right, particularly for rainfall
  - [x] Decode the full Gen2 `R0!` field set from the live Dragino raw payload in a scoped
        ThingsBoard normalizer, verify it on the next natural uplink, and update the live
        Weather Station dashboard. Direct ChirpStack control-plane access is not available to
        this workspace, but its generic decoder is confirmed to preserve the full raw response.
  - [x] Verify ATMOS precipitation against the Gen2 guide and retained raw packets. It is
        millimetres since the prior measurement at 0.017 mm resolution; the raw and stored
        histories agree, including a 1.224 mm interval. The Weather Station now defaults to
        unaggregated global telemetry, exposes the selected-window precipitation total, and
        uses a dedicated three-decimal rain axis rather than sharing a zero-decimal lightning
        scale.
  - [x] Capture the user-arranged Weather Station layout and protect it in both generation and
        routine ThingsBoard imports. A layout replacement now requires the explicit
        `--replace-layout` override.
  - [x] Add a programmatic rainfall cumulative line without a derived telemetry backfill. The
        card now fetches the clean interval value twice and uses a data-key post-processing
        function to add values within the active global window. Its total therefore follows the
        selected range, retains the user-arranged layout, and uses its own millimetre axis.
  - [x] Audit the remaining legacy ATMOS calculated-field decoders. `solar`, `windSpeed`,
        `windDirection`, and `airTemperature` were intended partial copies of the live
        normalizer with no unique behavior worth merging, so their definitions were snapshotted
        and retired. The later history audit confirmed that `airTemperature` also carried a
        plus-only split defect for non-positive values; the live normalizer still returns all
        four values correctly from signed source fields.
  - [x] Complete the idempotent ThingsBoard historical replay through the frozen latest
        retained ATMOS packet. The terminal apply wrote 477,311 missing `atmos41Precipitation`
        values with zero retries; a full post-apply pass found zero missing values across all
        608,530 decodable packets. February independently matches all 77,630 raw timestamps and
        values at 146.217 mm / 5.756575 in. The durable result is
        `dashboard/thingsboard/reconciliation/atmos41_historical_replay.json`.
  - [x] Run the final missing-only replay for `Solar`, `windSpeed`, `windDirection`, and
        `airTemperature`. Tolerant reconciliation accounted for legacy calculated-field
        timestamp drift before writing 6,687 values at 3,413 source timestamps with zero
        retries. A fresh pass over all 608,615 decodable packets found zero missing values
        across all 17 replay keys.
  - [x] Audit existing `airTemperature` points that disagree with the nearby retained raw
        packet, investigate the 54 residuals, and correct the verified set. The fresh preflight
        proved one raw packet within the 10-second write window for all 3,468 rows: 3,414
        plus-split defects stored vapor pressure when temperature was non-positive, while all
        54 residual values also occur in other nearby raw packets. Seven snapshot-bound batches
        wrote all corrected values with zero retries; the rollback report preserves every
        original value, and a full post-apply audit found zero disagreements.
  - [x] Recheck the live InfluxDB ATMOS 41 series after
        `https://nrp-thingsboard-influxdb.nrp-nautilus.io/api/v2/signin` stops returning HTTP
        503; the 2026-07-27 audit could verify ThingsBoard and the local ATMOS reference
        bundle, but could not authenticate to InfluxDB.
    - Blocked as of 2026-07-29: the fresh authenticated inventory probe still receives HTTP 503
      during session bootstrap, so it cannot safely inspect or backfill the series.
    - Rechecked at 2026-07-30T06:44:57Z: the authenticated inventory probe and independent
      `/health`, `/ping`, and `/api/v2/signin` requests all return HTTP 503. The failure is
      service-wide and occurs before authentication; recovery requires the InfluxDB deployment
      owner rather than a credential, query, or repository change.
    - Rechecked on 2026-07-31: `/health` returns HTTP 200 and `/ping` returns 204. An existing
      authenticated browser session reaches the current `Iron Horse Vineyards` organization
      (`af6e77dd17a07794`), its `ihv` bucket, and the ATMOS raw series for `SDI-12-LS-US915-3`
      / `a8404166ab5c5efb`.
    - The newest InfluxDB ATMOS row is `2026-07-31T16:07:43.804Z`, while ThingsBoard retained
      raw and decoded precipitation through `2026-07-31T22:43:40.172Z`. ThingsBoard has 782 raw
      ATMOS observations after the InfluxDB cutoff, proving the station and
      ChirpStack-to-ThingsBoard path remained healthy while the rotated InfluxDB password
      disabled only the ChirpStack-to-InfluxDB integration.
  - [/] Restore the rotated InfluxDB authentication contract, verify fresh ATMOS writes, and
    reconcile the password-rotation gap.
    - The ignored local config now has the rotated operator password and restored organization
      ID `af6e77dd17a07794`. The canonical inventory probe authenticates by session and returns
      all four expected buckets plus the `ihv` ATMOS and fleet measurement schemas.
    - All 11 ChirpStack applications use an InfluxDB v1 integration targeting the `ihv` bucket.
      Its configured password still returns HTTP 401 and must be updated before new rows or any
      timestamp-preserving reconciliation can be verified.

- [/] there are gaps in thingsboard sensor values due to chirpstack outages; did the sensors
  eventually transmit those missing packets when chirpstack went back online? if so, can we
  backfill influxdb/thingsboard with the missing values?
  - [x] Audit retained ThingsBoard `f_cnt` history. The 2026-05-07 through 2026-05-19 window
        has 2,086 skipped counters and 35 backwards transitions; 2026-06-24 through 2026-07-08
        has 1,716 skips and 33 backwards transitions. Backwards counters alone do not prove
        delayed uplinks because they are indistinguishable from device counter resets.
  - [ ] Obtain ChirpStack uplink retention/export access for each outage window. A gap can only
        be backfilled when its original uplink payload survived there; ThingsBoard has no
        late-delivered source packet to replay. InfluxDB has recovered, but its rotated
        authentication does not recreate the missing source payloads.
    - The supplied ChirpStack tenant API key authenticates successfully, but its direct gRPC
      surface has no historical event or payload method. Obtain read-only export access to the
      ChirpStack PostgreSQL / Redis frame-log retention or the original MQTT / HTTP integration
      archive for 2026-05-07 through 2026-05-19 and 2026-06-24 through 2026-07-08.
    - Verified the tenant routes every application to InfluxDB, ThingsBoard, and global MQTT.
      Global MQTT broker details are server-side and are not exposed by the tenant API.
    - Reverified on 2026-07-29: the tenant key still authenticates, all 11 applications retain
      those three integrations, and the only frame/event API methods are live streams whose
      requests contain a device EUI but no history or time-range fields. The configured Influx
      query returned HTTP 503 before the InfluxDB service recovered.
    - Reverified on 2026-07-31: the tenant key still resolves the ATMOS device and all 11
      applications' InfluxDB v1 integrations, but the configured password receives HTTP 401
      from the recovered service. No retained uplink history source is exposed by the tenant
      API.

## Maintenance
