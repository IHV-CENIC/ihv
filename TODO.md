<!-- working-on: audit the ATMOS 41 weather station configuration in ChirpStack, InfluxDB, and ThingsBoard -->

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
        unaggregated global telemetry, exposes the selected-window precipitation total, and uses
        a dedicated three-decimal rain axis rather than sharing a zero-decimal lightning scale.
  - [x] Capture the user-arranged Weather Station layout and protect it in both generation and
        routine ThingsBoard imports. A layout replacement now requires the explicit
        `--replace-layout` override.
  - [x] Add a programmatic rainfall cumulative line without a derived telemetry backfill. The
        card now fetches the clean interval value twice and uses a data-key post-processing
        function to add values within the active global window. Its total therefore follows the
        selected range, retains the user-arranged layout, and uses its own millimetre axis.
  - [x] Audit the remaining legacy ATMOS calculated-field decoders. `solar`, `windSpeed`,
        `windDirection`, and `airTemperature` were exact partial copies of the live normalizer,
        with no unique behavior worth merging; their definitions were snapshotted and retired.
        The live normalizer still returns all four values from the source packet.
  - [/] Resume the idempotent ThingsBoard historical replay from its 2026-01-25 checkpoint with
        durable failure logging and bounded write retries, then
        verify a `complete: true` report plus derived-field coverage through the latest retained
        ATMOS raw packet. The previous run wrote 31,626 records / 379,512 values, but no
        `backfill_atmos41` process is currently running.
  - [ ] Recheck the live InfluxDB ATMOS 41 series after
        `https://nrp-thingsboard-influxdb.nrp-nautilus.io/api/v2/signin` stops returning HTTP
        503; the 2026-07-27 audit could verify ThingsBoard and the local ATMOS reference
        bundle, but could not authenticate to InfluxDB.
    - Blocked as of 2026-07-27: the fresh authenticated inventory probe still receives HTTP 503
      during session bootstrap, so it cannot safely inspect or backfill the series.

- [/] there are gaps in thingsboard sensor values due to chirpstack outages; did the sensors
      eventually transmit those missing packets when chirpstack went back online? if so, can we
      backfill influxdb/thingsboard with the missing values?
  - [x] Audit retained ThingsBoard `f_cnt` history. The 2026-05-07 through 2026-05-19 window
        has 2,086 skipped counters and 35 backwards transitions; 2026-06-24 through 2026-07-08
        has 1,716 skips and 33 backwards transitions. Backwards counters alone do not prove
        delayed uplinks because they are indistinguishable from device counter resets.
  - [ ] Obtain ChirpStack uplink retention/export access for each outage window. A gap can only
        be backfilled when its original uplink payload survived there; ThingsBoard has no
        late-delivered source packet to replay, and InfluxDB is still returning HTTP 503.
    - The supplied ChirpStack tenant API key authenticates successfully, but its direct gRPC
      surface has no historical event or payload method. Obtain read-only export access to the
      ChirpStack PostgreSQL / Redis frame-log retention or the original MQTT / HTTP integration
      archive for 2026-05-07 through 2026-05-19 and 2026-06-24 through 2026-07-08.
    - Verified the tenant routes every application to InfluxDB, ThingsBoard, and global MQTT.
      The ChirpStack-configured InfluxDB v1 `SHOW MEASUREMENTS` query also returns HTTP 503;
      global MQTT broker details are server-side and are not exposed by the tenant API.

## Maintenance

- [x] Split sorted I360 validation grouping from generic metadata report payload assembly while
      preserving report contracts.
  - [x] Move adjacent-segment clustering, merged validation records, and file-parent rewrites to
        a documented sorted-I360 owner.
  - [x] Keep report envelopes and split-finding suppression in their direct owner, prove grouped
        path/action evidence is unchanged, and document the resulting boundary.

- [ ] Assess a shared I360 timestamp-adjacency primitive for sorted and unsorted records while
      keeping their distinct report contracts and action identities in their current owners.

- [x] Split ATMOS 41 calculated-field retirement from root rule-chain normalization while
      preserving the checked-in CLI contract.
  - [x] Move exact legacy decoder definitions, auditing, and safe deletion into a focused owner
        that cannot duplicate a field selected for retirement.
  - [x] Keep normalizer CLI behavior and snapshot safeguards intact, update direct imports and
        docs, and prove the owner boundary with focused regression coverage.

- [x] Consolidate repeated direct-ODM and I360 Kubernetes Job rendering primitives into one
      documented ingestion owner without altering rendered manifests.
  - [x] Move the shared Job envelope, resource map, rclone bootstrap, volume mount, stage-label,
        and bounded-name mechanics out of both stage-specific renderers.
  - [x] Preserve direct-ODM and I360 manifest contracts with focused renderer tests, then update
        the ingestion architecture reference and changelog.

- [x] Consolidate duplicate CVAT shim protocol primitives while preserving SAM3 and YOLO26
      function contracts.
  - [x] Move the shared CVAT function-document, dashboard-version, and mask-RLE mechanics to one
        documented owner without changing model-specific annotations or labels.
  - [x] Include that owner in both standalone shim image contexts, prove the public contracts, and
        update the CVAT architecture note and changelog.

- [x] Split the Field Capture media-job persistence lifecycle out of the aggregate repository
      while preserving the public API and worker contract.
  - [x] Move job queue, claim, completion, failure, stale-lease, value-type, and psycopg JSON
        behavior to a focused database owner.
  - [x] Keep the aggregate repository as the connection/API composition root, prove the worker
        contract, and document the resulting ownership boundary.

- [x] Split Scout visibility and query persistence from the aggregate Field Capture repository
      while retaining the service API contract.
  - [x] Move private/public event filtering, visibility updates, playback authorization, and route
        reads into a focused owner with one direct connection boundary.
  - [x] Update the service and focused tests to consume the Scout owner, document the boundary,
        and prove private/public predicates stay separated.
