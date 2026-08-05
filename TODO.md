<!-- working-on: -->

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
  - SDI units 1–3 cannot support datalog on firmware 1.2.0; the documented minimum is 1.3.0.
  - SE0X storage remains unconfirmed

- shade - quantify sunlight dappling
- look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side of
  leaf = less green

## Pending Tasks

- [x] Exclude `RS485-LS-US915` and `WT201-915M`, which are deployed at another location, from
      all operational IHV GIS and dashboard surfaces.
  - Added one shared name-and-DevEUI policy used by workbook enrichment, maintained-CSV
    refresh, PostGIS reference loading and ingestion, dashboard-map generation, and ThingsBoard
    block synchronization. The source inventory workbook remains unchanged for provenance.
  - Regenerated the maintained CSV with 43 operational IHV rows and the dashboard map with
    neither device present. Defensive tests prove a renamed live entity is still excluded by
    its immutable DevEUI.
  - Live verification finds zero excluded identities in PostGIS or the ThingsBoard sync plan.
    Final validation passes 1,580 tests with 12 expected skips, Ruff, Pyright, Markdown lint,
    the production map build, touched-file Prettier, and `git diff --check`.

- [x] Set the Apogee device identity to `Apogee SU-221 UV` and co-locate it with the ATMOS 41
      sensor in PostGIS.
  - Added the Apogee point to PostGIS with device name `Apogee SU-221 UV`, block `I`, label
    `UV Sensor`, description `Apogee SU-221 UV Sensor`, fix `RTK`, and the exact ATMOS 41
    longitude, latitude, and 62.264 m NAVD88 ASL altitude.
  - Renamed the live ThingsBoard entity to `Apogee SU-221 UV`, synchronized the same label,
    description, fix, block, coordinates, altitude, and datum, and regenerated the maintained
    CSV, dashboard map, telemetry inventory, and sensor GeoJSON.

- [x] Convert the PostGIS sensor altitude contract and `IHV Sensors.csv` table to NAVD88
      altitude above sea level (ASL).
  - Replaced the ambiguous `gps_altitude_m` contract with `altitude_asl_m` and regenerated the
    table as `Altitude ASL (m, NAVD88)`. Each measured source height uses the NOAA GEOID18
    correction `H = h - N`; PostGIS retains the raw ellipsoid height and conversion provenance.
  - The live table has 38 measured ASL heights plus three explicitly derived values: Apogee
    uses its co-mounted ATMOS 41, while `EM500-PP-4842` and `SenseCAP-S2103-CO2-1` use the
    60.537 m Office reference from `SenseCAP-S2103-CO2-2`. The two operational inventory-only
    devices without field points use `unknown`.
  - Final validation passes 1,580 tests with 12 expected skips, Ruff, Pyright, Markdown lint,
    touched-file Prettier, and `git diff --check`. Live PostGIS has 41 rows, 38 measured plus
    three reference-derived NAVD88 elevations, no null altitudes, no legacy JSON keys, and
    exact 41/2 known/unknown parity with the maintained 43-row operational CSV.

- [x] audit IHV Sensors.csv for accuracy and completeness; add a column with the GPS altitude
      for each sensor; add a column with each sensor's firmware version;
  - Regenerated 43 operational inventory rows from live PostGIS and ThingsBoard. All rows have
    populated altitude and firmware fields; 38 field fixes have measured NAVD88 ASL altitude,
    the co-mounted Apogee row derives its altitude from ATMOS 41, and the two Office rows whose
    archived heights were zero placeholders derive 60.537 m from `SenseCAP-S2103-CO2-2`. Two
    unlocated operational inventory devices use `unknown`. Firmware is known for 38 rows and
    explicitly `unknown` for five without current version telemetry. Two source-workbook
    devices deployed elsewhere are excluded globally.
  - Corrected the stale SDI-12 units 2/3 KMZ name-to-EUID swap in PostGIS and verified their
    canonical coordinates match ThingsBoard by immutable dev-eui. The dashboard comparison now
    resolves live aliases by dev-eui and reports no missing devices or location mismatches.
  - Migrated the complete June 24 archive to live PostGIS with source-hash parity: all 56 ZIP
    entries, 228 3D placemarks, 55 embedded resources, 293 styles/style maps, 39 schemas, and
    76 document/folder containers. PostGIS is now the operational GIS reference; the KMZ
    remains only as a reproducible migration snapshot.
  - Final validation passes all 1,568 runnable tests with 12 expected skips, Ruff, Pyright,
    Markdown lint, touched-file Prettier, `git diff --check`, live PostGIS content-hash parity,
    live PostGIS consumer reads, and the zero-drift dashboard location comparison.

- [x] Deploy a dedicated Coder control plane in the `ihv-cenic-coder` NRP namespace.
  - Added the three-instance PostgreSQL operator resource, TLS-required database Secret
    reconciliation, pinned Coder Helm values, generated `.env` owner password, one-time owner
    bootstrap, and login verification without retaining the bootstrap Secret.
  - Live proof passes PostgreSQL operator health, Coder Deployment rollout, public HTTPS
    health, password login, owner-role readback, and test-session revocation. Path-based apps
    are live; the guarded wildcard overlay remains intentionally unapplied until NRP grants the
    wildcard-ingress, wildcard-certificate, and two-week cleanup exceptions.

- [x] Split the 421-line spatial boundary-fit module into direct footprint-construction and
      boundary-geometry owners; migrate every caller to the canonical modules.
  - Selected from current code evidence: `map/ingestion/spatial_boundary_fit.py` is the largest
    remaining tracked map-ingestion production module and mixes segmented convex-footprint
    construction, low-level polygon measurement, field-adjacency traversal, boundary matching,
    and report-facing best-match policy.
  - Implemented direct footprint-construction and boundary-geometry owners, reduced the fit
    module to report composition and best-match policy, and migrated spatial-record geometry to
    the canonical footprint owner without retaining a compatibility export.
  - Final validation passes all 1,551 runnable tests with 12 expected skips, 90% focused
    changed-code coverage, repository Ruff, focused complexity, formatting and compilation
    checks, Markdown lint, touched-file Prettier, and `git diff --check`. The resulting
    production owners are 235, 228, and 109 lines. The repository-wide Prettier check still
    reports only six unchanged generated or reconciliation JSON artifacts that predate this
    slice.

- [x] Split the complexity-16 Milesight live history probe into guarded queue orchestration and
      a direct correlated-event capture owner.
  - Selected from current code evidence: `_probe_query` combines queue safety, live stream
    lifecycle, delivery correlation, retained-uplink rejection, command-response decoding,
    terminal-state policy, and report mutation in one production function.
  - Implemented a direct correlated-event state owner and reduced the live probe to queue
    preflight, enqueue, bounded stream orchestration, error translation, cleanup, and output.
    The command, queue safeguards, and credential-free report schema remain unchanged.
  - Final validation passes all 1,550 runnable tests with 12 expected skips, 31 focused
    warnings-fatal history tests, repository Ruff, focused complexity and formatting checks,
    compilation, CLI help, Prettier, Markdown lint, and `git diff --check`.

- [x] Split the complexity-18 ATMOS legacy-shift reconciliation into a direct matching owner.
  - Selected from current code evidence: `matched_legacy_timestamps` combines retained raw
    decoding, valid-row normalization, one-to-one near-window matching, delayed-value candidate
    indexing, and bounded delayed matching in one production function.
  - Implemented the direct pure reconciliation owner, migrated replay orchestration and tests
    to its canonical import, removed matching from the aggregate replay-planning surface, and
    documented the code boundary without changing the command or report schema.
  - Final validation passes all 1,550 runnable tests with 12 expected skips, 95% focused
    coverage for the new owner, repository Ruff, focused complexity, formatting and compilation
    checks, Markdown lint, and `git diff --check`.

- [x] Split the complexity-23 Milesight DR2 pilot into direct read-only planning and guarded
      execution owners.
  - Selected from current code evidence: `apply_dr2_pilot` combines fleet/profile validation,
    report construction, profile creation, device mutation, persisted-state verification, and
    rollback in one production function with cyclomatic complexity 23.
  - Implemented typed read-only planning and guarded execution owners, migrated the CLI and
    focused tests to their direct imports, removed the mixed module, and documented the new
    boundary without changing the command or report schema.
  - Final validation passes 1,550 runnable tests with 12 expected skips, 91% focused
    changed-code coverage, repository Ruff, focused complexity, formatting and compilation
    checks, CLI help, Markdown lint, touched-file Prettier, and `git diff --check`.

- [x] Split spatial assignment into direct footprint and point-policy owners while retaining
      the canonical public assignment API.
  - Selected from current code evidence: `map/ingestion/spatial_assignment.py` is a 428-line
    production orchestrator whose complexity-13 public function mixes GPS evidence collection,
    drone footprint-containment policy, and single-block point-vote policy.
  - Implemented direct footprint and point-policy owners, reduced the public orchestrator to
    190 lines, and removed its complexity violation without changing the assignment schema or
    its two exported APIs. Updated the affected map ownership documentation.
  - Final validation passes 1,549 runnable tests with 12 expected skips, 66 focused spatial and
    report tests, repository Ruff, changed-module complexity and compilation checks, Markdown
    lint, touched-file Prettier, and `git diff --check`. The repository-wide Prettier check
    still reports only six unchanged generated dashboard/reconciliation JSON artifacts that
    predate this slice.

- [x] Split processed-unsorted pre-upload reconciliation into typed report planning and direct
      local execution owners.
  - Selected from current code evidence: `reconcile_processed_unsorted_sources` is a 220-line,
    complexity-18 production function that mixes sorting-report parsing and path validation
    with destructive local move, duplicate-removal, and quarantine decisions.
  - Implemented `preupload_reconcile_unsorted_report.py` as the typed, non-mutating report
    owner and reduced the local executor to source-scoped state transitions with no remaining
    complexity violation. The nightly macOS installer now stages the new direct dependency.
  - Final validation passes all 1,549 runnable tests with 12 expected skips, 89% focused
    changed-module coverage, repository Ruff, focused formatting and compilation, shell syntax
    and ShellCheck, package CLI help, Markdown lint, and `git diff --check`. The resulting
    production owners are 326 and 113 lines, both below the 500-line refactor threshold.

- [x] Retire the completed ATMOS 41 air-temperature audit and correction tooling while
      retaining the live normalizer, missing-value replay, and durable reconciliation evidence.
  - Selected from current code evidence: six production modules totaling 1,286 lines exist only
    to repeat or roll back the completed historical repair, whose tracked post-apply audit
    found zero remaining disagreements.
  - Removed the six audit, matching, planning, execution, and command owners plus their
    dedicated correction tests. The active normalizer and replay paths remain direct, and
    source-absence coverage prevents the one-time tooling from returning.
  - Final validation passes 1,548 runnable tests with 12 expected skips, focused Ruff and
    compile checks, Markdown lint, touched-file Prettier, and `git diff --check`. The
    repository-wide Prettier check still reports only six unchanged generated or reconciliation
    artifacts that predated this slice.

- [x] Split the oversized EM300-DI audit into provider-specific collectors, pure report policy,
      and thin CLI composition; migrate every caller to the direct owner.
  - Selected from current code evidence: `dashboard/chirpstack/audit_em300_di.py` is the only
    remaining tracked production Python module above 500 lines and mixes ChirpStack gRPC,
    ThingsBoard HTTP, InfluxDB integration probing, diagnosis policy, and command-line
    orchestration in one owner.
  - Implemented direct ChirpStack, ThingsBoard, InfluxDB, and report-contract owners; reduced
    the executable module to 79 lines of CLI composition and moved the focused test to the
    canonical report import without retaining aggregate compatibility exports.
  - Final validation passes all 1,563 runnable tests with 12 expected skips, focused Ruff,
    Prettier, and compile checks, the unchanged CLI help contract, Markdown lint, and
    `git diff --check`. The largest resulting production owner is 262 lines.

- [x] Split the oversized Milesight reliability orchestrator into direct ChirpStack management,
      DR2 pilot, and device-feature rollout owners; migrate every caller to those canonical
      module boundaries.
  - Selected from current code evidence: `dashboard/chirpstack/milesight_reliability.py` is a
    639-line production hotspot that mixes gRPC resource access, device-profile mutation,
    concurrent feature delivery, proof capture, and CLI coordination. The SE0X codec command
    also imports its generic profile operations through that Milesight-specific owner.
  - Implemented direct owners in `device_management.py`, `milesight_dr2_pilot.py`, and
    `milesight_reliability_features.py`; reduced the original module to CLI composition and
    migrated SE0X plus focused tests to canonical imports. Focused warnings-fatal validation
    passes 30 tests.
  - Final validation passes all 1,563 runnable tests with 12 expected skips, compileall, Ruff,
    Prettier, Markdown lint, and `git diff --check`. The resulting production owners are 204,
    237, 344, and 116 lines, respectively, with no production module above the 500-line
    refactor threshold.

- [x] separate UgCS route boundaries (`Big 1`, `Big 2`, and related mission envelopes) from
      vineyard blocks globally, especially in nearest-block and sorting logic.
  - The canonical loader now classifies the real 44-feature archive as 39 `vineyard_block` rows
    and five `ugcs_route_boundary` rows. Typed IDs, self-healing same-name reconciliation, and
    audited removal prevent the former all-block import from returning.
  - Nearest-block enrichment, field-capture planning, and the standalone sorter consume only
    physical blocks. The sorter boundary type is fixed, mixed manual sources defensively drop
    route envelopes, and spatial reports use separate route-boundary IDs/counts rather than
    placing Big routes in block fields.
  - Live PostGIS now verifies 39 block rows plus five route rows. The regenerated sensor CSV
    has no UgCS values in either nearest-block column, the frontend export retains all 44 typed
    features, and the live sorter export contains 39 blocks with zero route-boundary leaks.
  - Final validation passes all 1,572 runnable tests with 12 expected skips, Ruff, Pyright,
    Python formatting, Markdown lint, touched-file Prettier, frontend typecheck/build, shell
    syntax checks, `git diff --check`, and direct live PostGIS consumer/export verification.

- [ ] stale EM300-DI - audit this device and see if we can get it to transmit again; fix any
      issues with the thingsboard/influxdb integration if it is transmitting
  - [x] Audit the canonical device, its migrated ChirpStack database record, ThingsBoard
        history, access-token uniqueness, and all three application integrations. ThingsBoard
        retained 5,770 frame-counter rows after ChirpStack's stale `2025-12-20` last-seen
        value, proving that the sensor actually transmitted through `2026-07-31T18:36:15.588Z`.
        Its final uplink reported 77% battery at DR2 with -117 dBm RSSI / -4.25 dB SNR. The
        current profile, OTAA keys, unique ThingsBoard token, and integration definitions are
        intact; no server mutation or latent downlink was made. InfluxDB remains blocked by the
        same fleet-wide shared-token HTTP 401 rather than an EM300-specific configuration
        defect. Evidence and the repeatable audit are retained in
        `dashboard/chirpstack/reconciliation/em300-di-audit.json` and
        `dashboard.chirpstack.audit_em300_di`.
  - [ ] Perform the required field recovery. This Class A node cannot receive a wake/reboot
        downlink while silent: quick-press the internal button to check power, power it on if
        needed, read its settings with Milesight ToolBox over NFC, verify OTAA/JoinEUI/US915
        channels/ten-minute interval, enable Rejoin Mode plus Data Storage/Retransmission, and
        power-cycle without factory reset. Completion requires a newer canonical ChirpStack
        join/uplink and the same decoded ThingsBoard timestamp; verify InfluxDB only after the
        fleet-wide token is repaired.

- [x] Apogee SU-221 uv sensor - is this transmitting to chirpstack at all? if so, i think we
      need to fix its decoding in thingsboard/influx; if not, we need to get it transmitting
      again
  - [x] Confirm DevEUI `a8404117585fd05d` is current on ChirpStack and ThingsBoard, isolate the
        unreachable byte-offset bug in its dedicated profile, and deploy the Apogee-documented
        W/m² decoder with snapshot, exact readback, empty-queue, and post-change uplink proof.
        Frame 76278 emitted `uv_a_irradiance_w_m2=-0.0144` and reached ThingsBoard 64 ms later
        with matching raw text and frame counter.
  - [x] Re-decode the retained ThingsBoard history. The missing-only replay wrote 150,210
        canonical values at their exact raw timestamps, retained one already-current value,
        skipped 28 address-only service responses, rejected no conflicts, and reread all
        150,239 source rows with zero decodable gaps. The device entity was created at
        `2026-05-28T21:08:01.935Z`, 47.834 seconds before the first retained packet, so
        ThingsBoard has no earlier source to recover.
  - The canonical ChirpStack field maps to InfluxDB measurement
    `device_frmpayload_data_uv_a_irradiance_w_m2`. Current write proof remains blocked by the
    existing fleet-wide shared-token HTTP 401; no Apogee-specific decoder work remains.

- [x] create a public PurpleAir dashboard in ThingsBoard
  - [x] Generate and publish a seven-chart, direct-device dashboard with independent PM1.0,
        PM2.5, and PM10 A/B channels plus temperature, humidity, pressure, and confidence.
  - [x] Assign both the dashboard and `PurpleAir IHV` device to ThingsBoard's Public customer,
        verify the anonymous route renders telemetry with no browser console errors, and prove
        a second provision pass reuses both public assignments.
  - [x] Add simple estimated-ambient temperature and humidity series, publish the proximal
        ATMOS 41 references beside them, and quantify 336 aligned 30-minute samples. The
        corrections leave 7.052°F and 28.394-point mean absolute errors; temperature bias rises
        from 6.448°F overnight to 15.939°F at 5–7 p.m., indicating a likely solar or siting
        effect that should be physically inspected before fitting a local calibration.

- [x] roll out code updates to cluster and verify functionality; audit configmaps and integrate
      code into images where possible

- [x] integrate the purpleair sensor (<http://192.168.1.32/json>) with
      chirpstack/thingsboard/influxdb sensor logging stack
  - [x] discover and identify the current LAN endpoint by sensor MAC, hostname, coordinates,
        firmware, and hardware; retain the cloud API as the stable production source because
        the LAN address is DHCP-assigned
  - [x] provision the dedicated ThingsBoard device and least-privilege InfluxDB bucket writer,
        deploy the non-root ten-minute Kubernetes CronJob, and verify an identical
        `2026-08-03T18:38:23Z` point in both sinks
  - [x] investigate using the purpleair api to backfill historical data into
        influxdb/thingsboard; make sure you respect api rate limits - it would be ideal to have
        a more 'coarse' initial backfill with a daily average, increasing to hourly/10 min
        avgs; work backwards from the first 'live' datapoint we create in thingsboard back to
        the earliest available data in the purpleair api; make sure that the backfill is
        consistent with the live data we are receiving from the sensor; if there are any
        discrepancies, investigate and resolve them before proceeding with the backfill
    - The user directed the replay to preserve every returned A/B value despite the diagnosed
      channel discrepancy. Five rate-spaced requests produced 12,983 unique observations: 100
      daily, 4,307 hourly, and 8,576 ten-minute points from 2025-08-28T00:00:00Z through
      2026-08-03T18:20:00Z.
    - The apply wrote all 12,983 observations to each sink with zero retries, restored nine
      pre-migration live points to InfluxDB, and verified exact cached timestamp/value parity
      for all historical observations in both ThingsBoard and InfluxDB. The durable result is
      `dashboard/purpleair/reconciliation/historical_backfill.json`.

- [/] investigate the possibility of prompting the Lorawan devices to re-transmit any missing
  packets that were not received during the chirpstack outage; if this is possible, implement a
  solution to prompt the devices to re-transmit any missing packets; make sure that the
  re-transmitted packets are consistent with the live data we are receiving and that they are
  properly logged in influxdb/thingsboard (especially that they are not treated as new and/or
  duplicate any existing data); if there are any discrepancies, investigate and resolve them
  before proceeding with the re-transmission; we are still waiting for valid InfluxDB
  credentials, so focus on Thingsboard now
  - [x] Audit vendor history protocols, all 27 registered devices, current firmware evidence,
        deployed codec behavior, and retained ThingsBoard packets. The affected fleet produced
        no Dragino FPort 3 / `DATALOG`, Milesight `history`, or SenseCAP offline `0x7f` record
        after either outage, so there is no evidence that missing packets were retransmitted.
  - [x] Install the unbounded ChirpStack client dependency with resolved runtime versions
        locked, add dry-run-first Milesight query tooling, and add a raw-payload-authoritative
        ThingsBoard reconciler that preserves embedded timestamps, writes only missing
        key/timestamp pairs, rejects conflicts, and verifies the applied result.
  - [x] Prove the EM500-CO2 delivery boundary with a bounded repeat. The original unconfirmed
        queue item has a gateway `txack` but no device response, which cannot prove radio
        receipt. A confirmed query for the known `2026-08-04T00:05:57Z` ThingsBoard observation
        then produced a matching gateway transmission, `acknowledged=true`, and the device's
        `fc6b02` no-data response. This proves receipt of the repeated query and absence of
        that stored record, but not the historical storage setting or an entirely empty buffer.
        Dragino bulk replay remains guarded because firmware/settings are conditional and
        deployed FPort 3 codecs are not safe; SenseCAP and SE0X expose no documented request
        path.
  - [x] Extend the confirmed proof to all eight EM500-CO2 devices and the active EM500-PP.
        Every exact ThingsBoard point returned `fc6b02`; every confirmed 20-minute range
        centered on that point returned `fc6c02`, with matched queue ACKs and empty queues.
        This rules out a small timestamp discrepancy for the tested windows without claiming
        that older-outage storage was enabled or every device buffer is empty.
  - [x] Diagnose current EM500 arrival gaps. All devices actually report every ten minutes;
        skipped frame counters prove the 20-60 minute gaps are lost uplinks. Loss is
        concentrated on the roughly -110 dBm, near-zero-SNR units 5, 6, and 8 while the single
        gateway stays online. A conservative per-device DR2 ADR profile was documented and
        approved as an isolated unit-5 pilot.
  - [x] Enable and verify documented Dragino future-outage storage. SDI-12 units 4-6 and SE01
        units 1-4 have acknowledged synchronized datalog and `PNACKMD=1`, returned status
        packets, and switched to confirmed uplinks. All 14 active Dragino devices received the
        1,200-second timer; 13 acknowledged it on their first observed 20-minute boundary.
        `SE0X-LS-2` missed that RF slot, then arrived at the second with a two-count frame
        jump, proving the same 20-minute cadence rather than a 40-minute setting. All queues
        are empty, and ThingsBoard received all 14 timer-boundary uplinks within 0.190 seconds
        of ChirpStack. SDI-12 units 1-3 are below the datalog firmware minimum, and neither
        SE0X nor the deployed SenseCAP S2103 has a documented storage control/readback
        contract.
  - [x] Apply the approved DR0-DR2 ADR pilot to EM500-CO2 unit 5, enable storage,
        retransmission, and required Rejoin Mode across the nine active EM500 devices, and
        preserve confirmed-delivery plus device-side verification evidence. All nine setting
        commands have correlated gateway transmission, confirmed ACK, exact device response,
        and empty-queue proof. Unit 5 alone has the cloned profile. Its rate-list-only contract
        did not constrain default ADR, so the server now registers a v4.19-default-equivalent
        `default_dr2_cap` algorithm and the profile uses it as the sole DR2 constraint; the
        misleading supported-rate override is removed. At `2026-08-04T04:19:07.843Z`, unit 5
        acknowledged the LinkADRReq at DR2 and ThingsBoard read back the correlated DR2 uplink
        with frame counter 3789.
  - [x] Upgrade the backup Mac from ChirpStack 4.13.0 to 4.19.0, preserve a rollback image and
        verified database/configuration backup, migrate Docker Desktop and all container bind
        mounts to admin account `ihv`, and configure `ihv` automatic login plus Docker
        autostart. Runtime and control-plane checks pass; automatic login remains unverified by
        an actual reboot.
  - [/] Evaluate unit 5's retained frame-counter loss rate for at least 24 hours after its
    first proven DR2 uplink. The comparison window began at `2026-08-04T04:19:07.843Z`; do not
    evaluate before `2026-08-05T04:19:07.843Z`, and extend the pilot to units 6 and 8 only if
    the measured result improves. At 18.1 hours the result is directionally positive but still
    provisional: the matched first 12 hours improved from 11 missing of 76 counter-span uplinks
    at DR3 to 1 of 72 at DR2, while the full available post-change span has 7 missing of 114.
    Keep the 24-hour gate because losses continue and the non-pilot weak nodes also varied over
    the same period.
  - [x] Audit every retained EM500-CO2 ThingsBoard observation and prove recent device-local
        storage against it. All eight devices have exact four-key timestamp parity, zero
        partial or duplicate observation timestamps across 181,113 retained observations, and
        current `data_history_enable=enable` / `data_retransmit_enable=enable` echoes. A
        bounded recent `20ce` readback matched the retained ThingsBoard values on every device.
        This validates retained rows and post-enable local storage, not packets lost before
        either sink received them or records from before storage was enabled.
  - [ ] Read the current CO2 calibration configuration physically with Milesight ToolBox over
        NFC/USB, or explicitly approve writing a known calibration configuration OTA. A
        confirmed `ff28ff` status request reached and was acknowledged by all eight units, but
        every device returned only current measurements and none exposed its manual/automatic
        calibration setting. Do not infer calibration state from the low measurements.
  - [x] Correlate the current ChirpStack fleet with ThingsBoard and InfluxDB. All 25 active
        devices had a current ChirpStack uplink and matching current ThingsBoard telemetry in
        the 2026-08-04 audit. The configured EM300-DI is not current and the seismic device has
        never joined. A later device-specific audit proved that EM300-DI's migrated ChirpStack
        `2025-12-20` last-seen value is stale because ThingsBoard retained 5,770 newer frame
        counters through 2026-07-31. InfluxDB is not receiving: the shared v2 integration token
        and the operator Flux query both return HTTP 401. Credential-free evidence is retained
        in `dashboard/chirpstack/reconciliation/sensor-delivery-audit.json` and
        `dashboard/chirpstack/reconciliation/em300-di-audit.json`.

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
      ChirpStack-to-ThingsBoard path remained healthy while the stale InfluxDB integration
      token disabled only the ChirpStack-to-InfluxDB integration.
  - [/] Restore the rotated InfluxDB authentication contract, verify fresh ATMOS writes, and
    reconcile the authentication gap.
    - A 2026-07-31 browser session reached organization `af6e77dd17a07794`, its four expected
      buckets, and the `ihv` ATMOS and fleet schemas. The current 2026-08-04 operator Flux
      probe returns HTTP 401, so that older read result is not proof of current query access.
    - All 11 ChirpStack applications use an InfluxDB v2 integration targeting the `ihv` bucket.
      Its configured token still returns HTTP 401 and must be updated before new rows or any
      timestamp-preserving reconciliation can be verified.
    - Rechecked on 2026-08-04 after the ChirpStack 4.19 upgrade: all 11 applications share one
      v2 endpoint/organization/bucket contract, and its token still returns HTTP 401. A
      dry-run-first synchronization command validates `CHIRPSTACK_INFLUXDB_TOKEN` through an
      empty-body v2 write, changes only the token field, rolls back a partial gRPC update, and
      verifies every refreshed integration. Supplying a replacement bucket-write token or
      credentials allowed to create one remains the external blocker.
    - The user authorized a least-privilege replacement-token attempt on 2026-08-04. The
      configured operator session resolved the exact `ihv` bucket and could list the
      authorization surface, but `POST /api/v2/authorizations` returned HTTP 401 before issuing
      a token. No ChirpStack application changed. Completion requires an operator token or user
      session with `write-authorizations` and `write-user` permission.

- [/] there are gaps in thingsboard sensor values due to chirpstack outages; did the sensors
  eventually transmit those missing packets when chirpstack went back online? if so, can we
  backfill influxdb/thingsboard with the missing values?
  - [x] Audit retained ThingsBoard `f_cnt` history. The 2026-05-07 through 2026-05-19 window
        has 2,086 skipped counters and 35 backwards transitions; 2026-06-24 through 2026-07-08
        has 1,716 skips and 33 backwards transitions. Backwards counters alone do not prove
        delayed uplinks because they are indistinguishable from device counter resets.
  - [ ] Obtain ChirpStack uplink retention/export access for each outage window. A gap can only
        be backfilled when its original uplink payload survived there; ThingsBoard has no
        late-delivered source packet to replay. InfluxDB is reachable, but its current
        ChirpStack token is unauthorized and restoring writes cannot recreate missing source
        payloads.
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
    - Corrected on 2026-08-04 after reading the complete v4.19 integration messages: all 11
      applications use one shared InfluxDB v2 token, and that token receives HTTP 401 from the
      recovered service. No retained uplink history source is exposed by the tenant API.

## Maintenance
