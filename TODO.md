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
  - matric sensor parsing - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate

- Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the SDI-12
  and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical measurement
  keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with duplicate and
  conflict rejection. Do not issue 0x31 history requests until this is complete; the current
  risk is recording recovered observations as new data. See
  [CHIRPSTACK.md (line 482)](/Users/josephording/Downloads/ihv/CHIRPSTACK.md:482).

- Upgrade SDI-12-LS-US915-1, -2, and -3 from firmware 1.2.0 to at least 1.3.0. Use the genuine
  Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one device at a time
  with configuration backup and rollback readiness.

- Configure those three upgraded SDI nodes. Enable synchronized datalog, status reporting, and
  PNACKMD=1; verify device ACKs, status packets, confirmed uplinks, empty queues, and a recent
  locally stored record.

- Reconcile EM300-DI to the canonical Iron Horse ChirpStack application. This requires access
  to the second ChirpStack/gateway-management endpoint or physical NFC reprovisioning. Then
  enable/read back Data Storage, Data Retransmission, and Rejoin Mode and prove a history
  record through ChirpStack, ThingsBoard, and InfluxDB. See
  [TODO.md (line 61)](/Users/josephording/Downloads/ihv/TODO.md:61).

- Resolve the four SE0X-LS devices. Their deployed 1.0.0 firmware has no documented history
  protocol. Obtain a vendor-supported firmware/protocol and validate it, or replace the four
  nodes with storage-capable models. Undocumented Dragino commands should not be tried on the
  live fleet.

- Resolve the two SenseCAP S2103 devices. The S2107 offline 0x7f protocol does not apply to
  S2103. Obtain an explicit supported firmware/storage contract from Seeed or replace both
  devices with models offering persistent offline buffering.

- Decide the RAK seismic prototype’s status. If it remains part of the fleet, make it join
  successfully and implement a persistent firmware ring buffer containing original timestamps,
  sequence IDs, payloads, bounded replay, and acknowledgement-based deletion. Otherwise remove
  it from the production inventory.

- Add gateway-level protection for devices that cannot buffer. Commission a second,
  independently powered and connected gateway with overlapping RF coverage. This is the only
  immediate way to survive a failure of the sole gateway without replacing every unsupported
  endpoint.

- Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
  counter, FPort, raw payload, and receive metadata. This prevents another situation where only
  sink-arrival timestamps survive and canonical backfill becomes impossible.

- shade - quantify sunlight dappling in rgb imagery
- look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side of
  leaf = less green

## Pending Tasks

- [x] audit all namespace deployments' configmaps and fold any code updates into the images;
      ensure that latest repo code is built/deployed to all deployments; fix any issues that
      arise from this
  - [x] Audit every `ihv-cenic` Deployment. Retire the CVAT runtime source ConfigMap; the
        remaining Deployment ConfigMaps contain only JupyterHub or Dagster configuration.
  - [x] Rebuild and deploy the repo-owned map, Dagster, MCP, and CVAT workloads by immutable
        digest, including intentionally scaled-to-zero worker and inference Deployments.
  - [x] Repair the missing field-capture environment module, CVAT Helm ownership conflict,
        reproducible SAM3 dependencies, and bounded digest-reusing registry uploads.

- [/] stale EM300-DI - audit this device and see if we can get it to transmit again; fix any
  issues with the thingsboard/influxdb integration if it is transmitting
  - [x] Audit the canonical device, its migrated ChirpStack database record, ThingsBoard
        history, access-token uniqueness, and all three application integrations. ThingsBoard
        retained 5,994 frame-counter rows after ChirpStack's stale `2025-12-20` last-seen
        value. The configured profile, OTAA keys, unique ThingsBoard token, and integration
        definitions are intact; no server mutation or latent downlink was made. The fleet-wide
        InfluxDB token has since been repaired. Evidence and the repeatable audit are retained
        in `dashboard/chirpstack/reconciliation/em300-di-audit.json` and
        `dashboard.chirpstack.audit_em300_di`.
  - [x] Confirm that the field node recovered without a server-side wake command. ThingsBoard
        shows a frame-counter reset and decoded frames 1-22 through `2026-08-09T17:14:51.873Z`,
        followed by the expected ten-minute cadence. Frame 22 reported 76% battery at DR3 with
        -104 dBm RSSI and 9 dB SNR.
  - [x] Correct the canonical Iron Horse profile. Replace the 2024 codec with Milesight's
        pinned current decoder, validate its documented telemetry/history sample plus the
        deployed conversion and reboot/status payload shapes, and change the declared uplink
        interval from 3,600 to 600 seconds. The isolated apply, exact readback, empty queue,
        source commit/hash, and rollback snapshot are retained in
        `dashboard/chirpstack/reconciliation/em300-di-profile-rollout.json` and
        `dashboard/chirpstack/reconciliation/em300-di-profile-before.json`.
  - [ ] Reconcile the active network source. The active ThingsBoard device retains ChirpStack
        application `2f81b6fd-c77d-433b-b33f-27abbd28effc`, while the configured/repaired
        tenant exposes EM300-DI under `384349c9-7ae9-4520-90d6-8332c7fe0dd9` and still has no
        current event. Locate the active application, route the gateway/device back to the
        canonical Iron Horse tenant, remove/disable the stray application path, and then prove
        one frame with the same application ID, counter, timestamp, raw payload, and decoded
        values in ChirpStack, ThingsBoard, and InfluxDB. Authenticated global-admin readback
        proves this server has one tenant, the canonical device is already assigned to Iron
        Horse, and the legacy application returns `Object does not exist`; it is not an orphan
        on this server. Evidence is retained in
        `dashboard/chirpstack/reconciliation/em300-di-source-admin-verification.json`.
        Completion therefore needs the second ChirpStack/gateway-management endpoint or
        physical NFC access to re-provision the node's Iron Horse OTAA settings and force a
        join after the stray route is disabled.

- [x] investigate the possibility of prompting the Lorawan devices to re-transmit any missing
      packets that were not received during the chirpstack outage; if this is possible,
      implement a solution to prompt the devices to re-transmit any missing packets; make sure
      that the re-transmitted packets are consistent with the live data we are receiving and
      that they are properly logged in influxdb/thingsboard (especially that they are not
      treated as new and/or duplicate any existing data); if there are any discrepancies,
      investigate and resolve them before proceeding with the re-transmission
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
  - [x] Synchronize the isolated Iron Horse EM500-PP profile with Milesight's pinned current
        decoder and correct its declared cadence from 3,600 to 600 seconds. Exact tests now
        cover live pressure, battery, stored history, device metadata, and reset/status
        payloads; the guarded apply retained rollback state and verified assignment, empty
        queue, exact codec, and interval by live readback. Frame 4626 then matched across
        ChirpStack, ThingsBoard, and InfluxDB. All retained raw payloads decode identically
        under the old and new codecs, so no historical rewrite was needed or applied.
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
  - [x] Evaluate unit 5's retained frame-counter loss rate for at least 24 hours after its
        first proven DR2 uplink. The exact matched 24-hour result improved from 25 missing of
        147 counter-span uplinks at DR3 (17.01%) to 13 of 149 at DR2 (8.72%). Across the full
        38.4-hour available DR2 span it lost 20 of 235 (8.51%). RSSI remained -111 dBm and SNR
        worsened from -1.2 to -2.0 dB, so the gain comes from DR2 link budget rather than an
        improved physical path.
  - [x] Reconcile the isolated profile and evaluate units 6 and 8 in independent 24-hour DR2
        windows. The guarded profile update copied the current shared measurement map,
        including the five `history_1_*` declarations, with exact readback and no assignment
        change to unit 5. A second clean preflight then assigned only units 6 and 8. ChirpStack
        and ThingsBoard correlated unit 8 frame 4038 at DR2 at `2026-08-05T18:50:06.070Z` and
        unit 6 frame 4038 at DR2 at `2026-08-05T18:52:39.112Z`; all nine Milesight queues are
        empty. The completed matched windows improved unit 6 from 14.19% loss at DR3 to 10.49%
        at DR2 and unit 8 from 16.89% to 14.08%. Both remain weak over their longer available
        spans, so the result supports the link-budget change without displacing the
        second-gateway recommendation.
  - [x] Audit every retained EM500-CO2 ThingsBoard observation and prove recent device-local
        storage against it. All eight devices have exact four-key timestamp parity, zero
        partial or duplicate observation timestamps across 181,113 retained observations, and
        current `data_history_enable=enable` / `data_retransmit_enable=enable` echoes. A
        bounded recent `20ce` readback matched the retained ThingsBoard values on every device.
        This validates retained rows and post-enable local storage, not packets lost before
        either sink received them or records from before storage was enabled.
  - [x] Read the current CO2 calibration configuration physically with Milesight ToolBox over
        NFC. All eight identified units show the same configuration: CO2 and
        barometric-pressure compensation enabled; auto-background, numerical, and
        pressure/temperature/humidity offset calibration disabled. Manual and factory
        calibration are action buttons whose history is not exposed, so no action history was
        inferred from the screenshots or low measurements. No physical or OTA calibration write
        was approved or applied. Hashed evidence is retained in
        `dashboard/chirpstack/reconciliation/em500-co2-toolbox-calibration.json`.
  - [x] Correlate the current ChirpStack fleet with ThingsBoard and InfluxDB. All 25 active
        devices had a current ChirpStack uplink and matching current ThingsBoard telemetry in
        the 2026-08-04 audit. The configured EM300-DI is not current and the seismic device has
        never joined. A later device-specific audit proved that EM300-DI's migrated ChirpStack
        `2025-12-20` last-seen value is stale because ThingsBoard retained newer frame counters
        through 2026-08-09. The shared v2 integration token was repaired across all 11
        applications, and fresh EM500-CO2, ATMOS 41, and Apogee values now correlate exactly
        across InfluxDB and ThingsBoard. Credential-free evidence is retained in
        `dashboard/chirpstack/reconciliation/sensor-delivery-audit.json`,
        `dashboard/chirpstack/reconciliation/em300-di-audit.json`, and
        `dashboard/chirpstack/reconciliation/influxdb-live-recovery.json`.

- [x] audit the ATMOS 41 weather station configuration in chirpstack/influxdb/thingsboard and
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
  - [x] Restore the rotated InfluxDB authentication contract, verify fresh ATMOS writes, and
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
    - On 2026-08-09 the replacement token wrote and reread a unique verification point through
      the intended write-token/owner-read split. All 11 application integrations were updated
      and re-probed at HTTP 204. ATMOS frame 76680 then wrote the exact raw packet to InfluxDB
      at `2026-08-09T15:42:38.38351118Z` and ThingsBoard 18 ms later.
    - The bounded outage reconciliation found 10,486 ATMOS raw packets retained only in
      ThingsBoard between Influx frames 66094 and 76680, plus one counter-only status packet.
      No backfill was applied: the surviving ThingsBoard timestamps are sink-arrival times,
      while the original ChirpStack event timestamps needed for canonical Influx rows are not
      retained. The exact boundaries and blocker are recorded in
      `dashboard/chirpstack/reconciliation/atmos41-influx-auth-gap.json`.

## Maintenance

- [x] Split unsorted embedded-GPS cache transport tests from coordinator behavior.
  - Move cache surfaces, direct S3 read/write, best-effort failures, and bounded client reuse
    to a direct cache suite; retain local-cache reuse, extraction batching, record projection,
    size skips, and orchestration boundaries together.
  - Progress: the former 400-line mixed suite is now a 202-line coordinator/record owner plus a
    205-line direct cache/S3 suite. Focused warnings-fatal coverage passes all 10 cases; Ruff
    and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Move review-action S3 client configuration coverage to the transport suite.
  - Keep timeout, retry, pool, path-style, and invalid-environment fallback assertions with the
    direct configuration/transport owners; leave copy, marker, delete, and rollback behavior in
    the execution suite.
  - Progress: the execution suite is reduced from 442 to 397 lines while the direct transport
    suite grows from 111 to 157 lines. Focused warnings-fatal coverage passes all 13 cases;
    Ruff and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split Weather.gov deployment tests from provisioning coverage.
  - Move CronJob manifest, ConfigMap staging, and staged namespace-import contracts to a direct
    sync-deployment suite; retain the package CLI, reference profile, historical backfill, and
    owner-boundary coverage in the provisioning suite.
  - Progress: the former 401-line mixed suite is now a 224-line provisioning owner plus a
    179-line direct sync-deployment suite. Focused warnings-fatal coverage passes all 7 cases;
    Ruff and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split Milesight DR2 pilot tests from feature reliability coverage.
  - Move cloned-profile planning, guarded apply/rollback, reporting boundaries, and ADR-plugin
    execution to a direct pilot suite; retain feature payload and correlated rollout behavior
    in the reliability suite.
  - Progress: the former 426-line mixed suite is now a 121-line feature reliability suite plus
    a 313-line direct DR2 pilot suite. Focused warnings-fatal coverage passes all 12 cases;
    Ruff and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split sorter report helper tests from composed set-record behavior.
  - Move direct surface, waypoint, position, assignment-summary, warning, and nearest-block
    contracts to a focused helper suite; retain composed set-report payload behavior together.
  - Progress: the former 406-line mixed suite is now a 238-line composed-record suite plus a
    183-line direct-helper suite. Focused warnings-fatal coverage passes all 22 cases; Ruff and
    formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split review-action input parsing tests from mutation and workflow coverage.
  - Move direct form parsing, editable review-sheet decisions, and retired-vocabulary rejection
    to a focused policy suite; retain candidate mutation, safe splitting, artifact writing, and
    workflow recursion guards together.
  - Progress: the former 419-line mixed suite is now a 251-line mutation/workflow suite plus a
    173-line parsing-policy suite. Focused warnings-fatal coverage passes all 27 cases; Ruff
    and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split fleet backfill planning tests from live execution and owner boundaries.
  - Move typed packet projection, source matching, time correlation, missing-point policy, and
    line protocol to a pure planning suite; retain effectful orchestration, replay admission,
    and direct-owner source guards together.
  - Progress: the former 440-line mixed suite is now a 278-line execution/owner-boundary suite
    plus a 171-line pure planning suite. Focused warnings-fatal coverage passes all 11 cases;
    Ruff and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split Field Capture upload/queue tests from Scout browsing and playback workflows.
  - Move photo-job completion, server-owned S3 key signing, and upload-parent authorization to
    a focused media-pipeline suite; retain Scout records, visibility, routes, playback, and
    source boundary coverage together.
  - Progress: the former 473-line mixed suite is now a 367-line Scout workflow/source-boundary
    suite plus a 115-line upload/queue pipeline suite. Focused warnings-fatal coverage passes
    all 5 cases; Ruff and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split sorted-metadata report owner contracts from builder integration tests.
  - Move module-surface boundaries and the standalone S3 text transport contract to a focused
    owner suite; retain report assembly, extraction, CLI output, and preview behavior together.
  - Progress: the former 447-line mixed suite is now a 329-line builder/integration suite plus
    a 124-line direct owner/transport suite. Focused warnings-fatal coverage passes all 10
    cases; Ruff and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split live-catalog owner surfaces from SQL store integration tests.
  - Move aggregate, dataset query/write, and pgSTAC public-surface contracts to a fixture-free
    owner suite; retain schema creation, audited SQL, persistence, reads, and geometry
    parameter behavior with the fake connection in the store integration suite.
  - Progress: the former 482-line mixed suite is now a 412-line fake-connection integration
    suite plus a 74-line fixture-free owner suite. Focused warnings-fatal coverage passes all
    15 cases; Ruff and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split sorted-report reconciliation from fanout tests.
  - Move direct sibling-split suppression, reciprocal lineage acceptance, payload ordering, and
    aggregate summary coverage to a focused merger suite; retain set discovery, per-set build,
    wrapper deduplication, and daily i360 grouping in the fanout suite.
  - Progress: the former 493-line mixed suite is now a 244-line fanout/wrapper suite plus a
    257-line direct merger suite. Focused warnings-fatal coverage passes all 8 cases; Ruff and
    formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split grouped dashboard helper contracts from generator integration tests.
  - Move direct layout-source/order/placement, template-payload, and soil widget-group helper
    contracts to a focused suite; retain full metric grouping and template-layout generation in
    the combined dashboard integration suite.
  - Progress: the former 494-line mixed suite is now a 336-line generator integration suite
    plus a 164-line direct helper suite. Focused warnings-fatal coverage passes all 4 cases;
    Ruff and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split sorted-set finding policy from report integration tests.
  - Move direct validation/finding owner boundaries plus cross-set combination and mixed-split
    policy to a focused suite; retain S3 listing, extraction, report assembly, and mismatch
    artifact behavior in the integration suite.
  - Progress: the former 523-line mixed suite is now a 429-line report-integration suite plus a
    99-line finding-policy suite. Focused warnings-fatal coverage passes all 9 cases; Ruff and
    formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split ThingsBoard inventory reporting from client tests.
  - Move redacted dashboard summary and Markdown rendering regressions to a focused reporting
    suite; retain auth, session transport, dashboard pagination, entity normalization, and
    inventory collection in the client-owner suite.
  - Progress: the former 501-line mixed suite is now a 401-line client-owner suite plus a
    108-line reporting suite. Focused warnings-fatal coverage passes all 10 cases; Ruff and
    formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split ExifTool GPS parsing from runtime tests.
  - Move compact/expanded text parsing, zero-coordinate rejection, and bounded downsampling to
    a focused parser suite; retain command policy, LRV selection, subprocess, timeout, and
    network-path behavior in the runtime owner.
  - Progress: the former 530-line mixed suite is now a 421-line runtime suite plus a 116-line
    parser suite. Focused warnings-fatal coverage passes all 20 cases; Ruff and formatting
    pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split sorted-mismatch planning from execution-safety tests.
  - Move destination, split-candidate, and lineage-marker plan behavior to a focused test
    owner; retain direct module boundaries, S3 preflight/transport, verification, and deletion
    ordering in the correction-execution suite.
  - Progress: the former 668-line mixed suite is now a 389-line owner/execution-safety suite
    plus a 294-line planning suite. Focused warnings-fatal coverage passes all 12 cases; Ruff
    and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split persisted EM500 reconciliation proofs from live audit tests.
  - Move checked-in status, history-integrity, RF, DR2-extension, fleet-boundary, and
    local-history artifact assertions to a credential-free proof suite; retain executable probe
    and audit contracts in the live owner.
  - Progress: the former 684-line mixed suite is now a 526-line executable-contract owner plus
    a 138-line persisted-proof owner with one artifact loader. Focused warnings-fatal coverage
    passes all 20 tests; Ruff and formatting pass; and `make all` passes 1,934 tests with 12
    skipped.

- [x] Split spatial owner and KML coverage from assignment behavior.
  - Move direct API/contract boundary regressions and KML/KMZ loader coverage to focused test
    owners; retain point-to-block decision policy in the spatial-assignment suite.
  - Progress: the former 697-line mixed suite is now a 525-line assignment-policy suite plus
    95-line owner-boundary and 87-line KML loader suites. Focused warnings-fatal coverage
    passes all 23 tests; Ruff and formatting pass; and `make all` passes 1,934 tests with 12
    skipped.

- [x] Split claimed media-job projection from queue persistence.
  - Move the immutable worker job record and ordered database-row conversion to a direct
    projection owner; keep queue transitions and SQL execution in the repository.
  - Progress: the former 244-line mixed queue owner is now a 217-line repository plus a 55-line
    projection owner. The worker imports the immutable record directly, and the queue module
    exposes neither projection API. Focused warnings-fatal coverage passes all 18 tests; Ruff
    and formatting pass; and `make all` passes 1,934 tests with 12 skipped.

- [x] Split fleet source planning from backfill execution.
  - Move matched ThingsBoard row reads, packet construction, missing-point selection, and
    per-device planning reports to a direct source-planning owner.
  - Progress: the former 210-line execution module is now a 136-line orchestration owner plus
    an 84-line source planner. ThingsBoard row reads and packet/point/report composition are
    absent from execution. Focused warnings-fatal coverage passes all 11 tests; Ruff and
    formatting pass; and `make all` passes 1,933 tests with 12 skipped.

- [x] Split fleet Influx reconciliation from backfill execution.
  - Move full-history frame/payload reads and exact post-write identity comparison to a direct
    reconciliation owner; retain ThingsBoard orchestration and guarded writes in execution.
  - Progress: the former 308-line effectful owner is now a 210-line execution module plus a
    130-line reconciliation owner. Fleet-window reads and missing-point comparison are absent
    from execution. Focused warnings-fatal coverage passes all 11 tests; Ruff and formatting
    pass; and `make all` passes 1,933 tests with 12 skipped.

- [x] Split Milesight DR2 pilot reporting from planning.
  - Move stable preflight evidence construction to a direct reporting owner while retaining
    fleet discovery, profile policy, and the typed plan in the read-only planner.
  - Progress: the former 288-line mixed planner is now a 241-line planning owner plus a 68-line
    evidence owner. Execution consumes `build_pilot_report` directly, and the retired
    `pilot_report` name is absent. Focused warnings-fatal coverage passes all 37 tests; Ruff
    and formatting pass; and `make all` passes 1,933 tests with 12 skipped.

- [x] Split Scout event record projection from query ownership.
  - Move display-safe Scout records and media-value normalization into a direct record owner;
    keep private/public access predicates and SQL execution in the query repository.
  - Progress: the former 286-line mixed query owner is now a 204-line access-scoped repository
    plus a 112-line display projection owner. Query-row UUID conversion and media JSON
    normalization have no forwarding exports. Focused warnings-fatal coverage passes all 17
    tests; Ruff and formatting pass; and `make all` passes 1,932 tests with 12 skipped.

- [x] Split persisted ChirpStack proof coverage from recovery tests.
  - Move credential-free history, reliability, fleet-delivery, and upgrade artifact assertions
    to a direct reconciliation-proof test owner.
  - Progress: reduced the mixed recovery module from 327 to 148 lines and moved its five
    credential-free artifact contracts into a 189-line direct owner. Focused warnings-fatal
    coverage passes all 13 tests; Ruff and formatting pass; and `make all` passes 1,931 tests
    with 12 skipped.

- [x] Split live history probe coverage from recovery tests.
  - Move confirmed delivery correlation, stale-uplink rejection, and bounded range capture with
    their event-stream client fakes to a direct probe test owner.
  - The 506-line mixed test is now a 327-line recovery owner and a 179-line probe owner.
    Focused warnings-fatal coverage passes all 16 tests; Ruff and formatting pass; and
    `make all` passes 1,931 tests with 12 skipped.

- [x] Split Influx token synchronization coverage from history recovery tests.
  - Move integration mutation, rollback, secret admission, and persisted no-mutation proof to a
    direct test owner without retaining shared fixtures in the history module.
  - The 664-line mixed test is now a 506-line history owner and a 159-line token-sync owner
    with no shared fixture. Focused warnings-fatal coverage passes all 21 tests; Ruff and
    formatting pass; and `make all` passes 1,931 tests with 12 skipped.

- [x] Split Milesight reliability coverage from history recovery tests.
  - Move DR2 pilot, ADR plugin, and feature-apply regressions to their direct test owner; share
    only the event-stream fakes still consumed by both modules.
  - The former 1,096-line mixed test is now a 664-line history owner, a 415-line reliability
    owner, and 26 lines of shared event fakes. Focused warnings-fatal coverage passes all 32
    tests; Ruff and formatting pass; and `make all` passes 1,931 tests with 12 skipped.

- [x] Split MCP retrieval contracts from the aggregate support module.
  - Move payload normalization, candidate construction, BM25 conversion, and path filtering to
    their direct owners; remove the aggregate module without forwarding compatibility exports.
  - The aggregate 183-line module is removed. Payload fields now have a 75-line direct owner;
    candidate records live with collection, BM25 conversion is private to refresh, and Qdrant
    plus path-scope policies share the filter owner. Focused warnings-fatal coverage passes 24
    tests; Ruff, formatting, and Python compilation pass; and `make all` passes 1,931 tests with
    12 skipped.

- [x] Split embedding runtime configuration from FastEmbed execution.
  - The former 159-line mixed module is now a 77-line environment/config owner and a 93-line
    model-execution/cache-recovery adapter. Indexing and server callers import configuration
    directly; the adapter has an exact two-name surface and no public cache helper. Focused
    warnings-fatal coverage passes 18 tests; Ruff and Python compilation pass; and `make all`
    passes 1,929 tests with 12 skipped.

- [x] Move generic score normalization from BM25 to retrieval ranking.
  - The former 179-line BM25 module is now a 160-line document/index owner with private
    tokenization and an exact two-name surface. Its sole generic normalization caller now lives
    privately in the 177-line ranking owner without a forwarding API. Focused warnings-fatal
    coverage passes 20 tests; Ruff and Python compilation pass; and `make all` passes 1,925
    tests with 12 skipped.

- [x] Split InfluxDB bucket collection from summary and CLI effects.
  - The former 189-line mixed probe is now a 46-line package command, a 137-line live
    bucket/measurement/field inventory owner, and a 30-line console-summary owner. The command
    imports both contracts privately without forwarding their APIs. Focused warnings-fatal
    coverage passes 11 tests; Ruff and Python compilation pass; and `make all` passes 1,924
    tests with 12 skipped.

- [x] Split InfluxDB variable collection from Markdown and CLI effects.
  - The former 225-line mixed probe is now a 54-line package command, a 153-line live
    measurement/tag inventory owner, and a 55-line Markdown owner. The command imports both
    contracts privately without forwarding their APIs. Focused warnings-fatal coverage passes
    10 tests; Ruff and Python compilation pass; and `make all` passes 1,923 tests with 12
    skipped.

- [x] Split Qdrant transport from embedded upsert orchestration.
  - The former 213-line mixed helper is retired in favor of a 117-line client/collection
    transport owner and a 119-line embedded-batch state/upsert owner. Runtime, server, JSONL
    upload, and indexer callers import their direct contract without forwarding exports.
    Focused warnings-fatal coverage passes 28 tests; Ruff and Python compilation pass; and
    `make all` passes 1,922 tests with 12 skipped.

- [x] Split sensor inventory row merging from identity matching policy.
  - The former 240-line mixed module is now a 168-line EUI/name/hint/family matcher plus a
    104-line row overlay, missing-device synthesis, and ordered merge owner. The enrichment
    command imports the row owner directly without matcher forwarding exports. Focused
    warnings-fatal coverage passes 26 tests; Ruff and Python compilation pass; and `make all`
    passes 1,921 tests with 12 skipped.

- [x] Split cluster-audit time policy from resource summary rendering.
  - The former 244-line mixed summary is now a 180-line resource row/table owner plus a 92-line
    timestamp normalization, future-time clamping, and age-rendering owner. Time APIs are absent
    from the summary surface. Focused warnings-fatal coverage passes 6 tests; Ruff and Python
    compilation pass; and `make all` passes 1,920 tests with 12 skipped.

- [x] Split PurpleAir comparison series and metrics from report composition.
  - The former 268-line mixed owner is now a 139-line durable report composer, a 106-line exact
    alignment/statistics owner, and a 74-line series decoding/transform owner. The report and
    command import their direct contracts without forwarding exports. Focused warnings-fatal
    coverage passes 38 tests; Ruff and Python compilation pass; and `make all` passes 1,918
    tests with 12 skipped.

- [x] Split ThingsBoard global variable aggregation from per-dashboard summaries.
  - The one-dashboard redaction owner is now 197 lines, while a 57-line direct inventory owner
    aggregates stable fleet aliases and canonical data-key buckets. The command imports both
    owners directly; moved aggregate names are absent from the summary module. Focused
    warnings-fatal coverage passes 15 tests; Ruff and Python compilation pass; and `make all`
    passes 1,917 tests with 12 skipped.

- [x] Split GIS KML element queries and feature records from payload parsing.
  - The former 302-line mixed parser is now a 77-line payload/summary owner, a 71-line
    namespace-independent query owner, and a 153-line feature/container/resource projection
    owner. The archive imports resource-path normalization directly and the parser privately
    composes query and feature APIs without forwarding exports. Focused warnings-fatal coverage
    passes 12 tests; Ruff and Python compilation pass; and `make all` passes 1,915 tests with
    12 skipped.

- [x] Split multi-year GDD series normalization from SVG lifecycle.
  - The former 291-line mixed controller is now a 225-line DOM/SVG lifecycle owner plus a
    97-line DOM-free normalization asset with explicit data and settings inputs. The controller
    privately composes the series owner without forwarding it to the widget. Focused
    warnings-fatal coverage passes 26 tests; Ruff and Python compilation pass; and `make all`
    passes 1,912 tests with 12 skipped.

- [x] Split failure-log pod artifact persistence from workload capture.
  - The former 234-line mixed workload/artifact owner is now a 155-line traversal owner plus a
    96-line stable JSON/text and per-Pod log materialization owner. Capture and persistence
    callers consume the direct artifact contract without compatibility exports, and the
    generated ConfigMap stages the new module explicitly. Focused warnings-fatal coverage
    passes 31 tests; Ruff, Python compilation, and shell syntax pass; and `make all` passes
    1,911 tests with 12 skipped.

- [x] Split Kubernetes API transport from Python failure-log capture.
  - The former 325-line mixed capture owner is now a 234-line bundle-artifact owner plus a
    102-line read-only Kubernetes client. Capture and persistence callers import the client
    directly without compatibility exports. Focused warnings-fatal coverage passes 29 tests;
    Ruff and Python compilation pass; and `make all` passes 1,909 tests with 12 skipped.

- [x] Split Kubernetes failure-alert state runtime from CLI orchestration.
  - The former 239-line mixed command is now a 194-line CLI/delivery coordinator plus a 76-line
    direct state runtime. File and Kubernetes annotation selection and persistence dispatch
    take explicit inputs, and the command retains no storage dependencies or compatibility
    exports. Focused warnings-fatal coverage passes 26 tests; Ruff and Python compilation pass;
    and `make all` passes 1,909 tests with 12 skipped.

- [x] Split Kubernetes failure-alert notification policy from CLI orchestration.
  - The former 313-line mixed command is now a 239-line CLI/state/delivery coordinator plus a
    163-line direct notification owner. Transition selection and message construction consume
    explicit values without process-environment or CLI dependencies, and the command retains no
    compatibility exports. Focused warnings-fatal coverage passes 21 tests; Ruff and Python
    compilation pass; and `make all` passes 1,908 tests with 12 skipped.

- [x] Split PurpleAir live sink provisioning from the CLI.
  - The former 244-line mixed live/CLI owner is now an 86-line dry-run-first command plus a
    175-line authenticated sink runtime. The command consumes the direct provisioning contract
    through a private import without compatibility exports. Focused warnings-fatal coverage
    passes 10 tests; Ruff and Python compilation pass; and `make all` passes 1,906 tests with 12
    skipped.

- [x] Consolidate PurpleAir private environment-file ownership.
  - Literal dotenv parsing and newline-safe mode-0600 writes now share the 82-line environment
    owner. The 244-line live sink/CLI owner consumes the writer through a private alias without
    a compatibility export. Focused warnings-fatal coverage passes nine tests; Ruff and Python
    compilation pass; and `make all` passes 1,905 tests with 12 skipped.

- [x] Split block-GDD reporting from live materialization.
  - The former 267-line mixed command is now a 166-line live collection/write/verification
    owner plus a 164-line credential-free reporting owner. The command imports the direct
    report contract without compatibility exports. Focused warnings-fatal coverage passes 10
    tests; Ruff and Python compilation pass; and `make all` passes 1,904 tests with 12 skipped.

- [x] Split ThingsBoard upgrade-backup Kubernetes transport from CLI orchestration.
  - The former 274-line mixed command is now a 157-line orchestration/CLI owner plus a 155-line
    checked Kubernetes transport owner. Policy, transport, and command APIs remain direct with
    no compatibility exports. Focused warnings-fatal coverage passes 16 tests; Ruff and Python
    compilation pass; and `make all` passes 1,903 tests with 12 skipped.

- [x] Make Dagster run-pod alerts transition-aware across CronJob invocations.
  - The health probe correctly failed for a live five-hour Pending run, but every ten-minute
    checker pod used its own name and pod-local state, so the same incident generated repeated
    mail. Alerting now uses a stable CronJob identity and Kubernetes annotation state while the
    concrete checker pod remains the diagnostic-capture target; resource-named RBAC limits the
    new write permission to that one CronJob and service account.
  - Live recovery removed the obsolete Fullerton node pin, completed Dagster run
    `893aa147-5457-4250-b25a-5e08f0ed0c2c`, and left both Dagster Deployments Ready. Two
    separately created health Jobs then found zero issues and retained one `status_since` while
    advancing `last_seen_at` in the CronJob annotation, proving cross-pod state reuse.
  - Validation: 17 focused warning-fatal tests plus `make all` (`1896 passed, 12 skipped`).

- [x] Consolidate environmental-source HTTP GET transport.
  - PurpleAir, Weather.gov, and two NOAA KSTS source paths now share a 106-line direct GET and
    JSON/text decoding owner while retaining their exact headers, timeouts, credentials,
    empty-body, and response-shape policy. Mixed PurpleAir and Weather.gov transport exports
    are absent. Both mounted collector ConfigMaps stage the shared owner, and PurpleAir now
    stages every transitive runtime source. Focused warnings-fatal coverage passes 58 tests,
    and `make all` passes 1,890 tests with 12 skipped.

- [x] Split failure-log upload settings from SigV4 transport.
  - Environment parsing, credential validation, and canonical object-prefix construction now
    belong to a 115-line dependency-light settings owner. The 142-line transport owner contains
    only direct path-style SigV4 upload behavior; the persistence coordinator composes both
    direct contracts, and the generated ConfigMap stages both modules without compatibility
    exports. Focused warnings-fatal coverage passes 30 tests, and `make all` passes 1,884 tests
    with 12 skipped.

- [x] Split fleet Influx backfill execution from its package command.
  - The former 273-line command is now a 109-line CLI/persistence adapter plus a 441-line typed
    live-workflow owner. Connection lifecycle, source iteration, full-history admission,
    timestamp-safe planning, writes, exact identity verification, and report assembly are
    direct execution responsibilities; no moved dependencies are forwarded by the command.
    Focused warnings-fatal coverage passes 20 tests, and `make all` passes 1,881 tests with 12
    skipped.

- [x] Consolidate cross-set relation findings under the sorted findings owner.
  - Combination and mixed split review findings now share the existing path, classification,
    split, and spatial findings owner. The spatial relation module now contains only fully
    documented annotation policy and exposes no finding compatibility surface. Focused
    warnings-fatal coverage passes 19 tests, and `make all` passes 1,879 tests with 12 skipped.

- [x] Consolidate sorted and unsorted single-block source grouping policy.
  - The duplicated 287-line unsorted and 203-line sorted owners are now a 252-line immutable
    policy owner plus a 441-line record projector. Shared eligibility, stable identity,
    lineage, and assignment merging have one definition; both report paths import the direct
    owner, and the former sorted module is absent. Focused warnings-fatal coverage passes 54
    tests, and `make all` passes 1,876 tests with 12 skipped.

- [x] Split live catalog DDL planning from schema execution.
  - The former 260-line side-effect module is now a 25-line cursor executor plus a cohesive
    265-line immutable plan owner. All 15 object/migration and nine index statements retain
    byte-for-byte order parity; the executor exposes no plan compatibility names. Focused
    warnings-fatal coverage passes 19 tests, and `make all` passes 1,872 tests with 12 skipped.

- [x] Split image metadata from optional text extraction and retire unused image encoding.
  - The former 260-line mixed extractor is replaced by an 87-line Pillow/metadata owner and a
    158-line optional OCR/caption owner. Image and video indexers import the text owner
    directly; the unconsumed base64 encoder and standalone backend APIs are absent rather than
    forwarded. Focused warnings-fatal coverage passes eight tests, and `make all` passes 1,868
    tests with 12 skipped.

- [x] Split emoji scan policy and filesystem matching from the developer CLI.
  - The former 305-line mixed command is now a 107-line package-command adapter plus a 226-line
    direct scan owner. One immutable request/result contract carries extension, directory,
    ignore, match, and warning data; the reusable scanner performs no terminal I/O, and the CLI
    exposes no moved compatibility names. Focused warnings-fatal coverage passes seven tests,
    and `make all` passes 1,864 tests with 12 skipped.

- [x] Split retrieval candidate collection from cached hybrid-search orchestration.
  - The former 275-line mixed search module is now a 143-line cache/pipeline orchestrator plus
    a 151-line direct candidate owner. Dense embedding/query/filter operations and keyword
    merging are separate from BM25 cache lifecycle, fusion, deduplication, reranking, and
    result formatting; moved names are absent from the orchestrator. Focused warnings-fatal
    coverage passes 21 tests, and `make all` passes 1,860 tests with 12 skipped.

- [x] Split sorted-alignment plan contracts and reporting from local target planning.
  - The former 256-line mixed planner is now a 178-line target planner plus a 30-line immutable
    move contract. Prefix-report input and CSV/count audit output share the 178-line report
    owner, while filesystem identity moved to execution. Six production modules import their
    direct owner, and the planner exposes no moved compatibility names. Focused warnings-fatal
    coverage passes 38 tests, and `make all` passes 1,855 tests with 12 skipped.

- [x] Split chunk source identity from record assembly and retire the mixed utility owner.
  - The former 258-line mixed module is replaced by a 155-line source owner and a 113-line
    canonical record owner. Five production consumers import only the identity, display,
    preparation, or construction primitives they use; the aggregate and four unconsumed public
    exports are absent. Exact paper, code, image, and video record projections are covered.
    Focused warnings-fatal coverage passes 21 tests, and `make all` passes 1,850 tests with 12
    skipped.

- [x] Split shared Qdrant payload serialization from modality-specific factories.
  - The former 251-line mixed owner is now an 88-line base serializer plus a 233-line direct
    modality-factory owner. JSONL generation depends only on dataclass/mapping normalization;
    four indexers import paper hierarchy, code symbol, image, or video policy directly, and the
    base owner exposes no compatibility exports. Focused warnings-fatal coverage passes 20
    tests, and `make all` passes 1,846 tests with 12 skipped.

- [x] Split sorted split-media assignment from route-safety plan assembly.
  - The former 306-line mixed module is now a 217-line route-safety plan owner plus a 197-line
    typed assignment owner. File inventory, capture-point grouping, sidecar pairing, and
    assignment gaps are separate from route/combination gates, status priority, and lineage
    output; moved helpers are absent from the plan module. Focused warnings-fatal coverage
    passes 62 tests, and `make all` passes 1,844 tests with 12 skipped.

- [x] Split UgCS route segment interpretation from CSV row assembly.
  - The former 315-line mixed module is now a 189-line CSV row owner plus a 170-line typed
    segment owner. Mission, route, and vehicle field selection stays separate from waypoint,
    polygon, action, camera, altitude, and pattern interpretation; moved helpers are absent
    from the row module. Focused warnings-fatal coverage passes 6 tests, and `make all` passes
    1,843 tests with 12 skipped.

- [x] Split PurpleAir history planning and cache ownership from API download.
  - The 153-line immutable request-plan and 99-line private-cache owners split from the former
    258-line mixed module, which is now a 133-line validated download owner. Three production
    consumers import only their direct owner, and the effectful source no longer exposes moved
    policy or filesystem operations. Focused warnings-fatal coverage passes 45 tests, and
    `make all` passes 1,842 tests with 12 skipped.

- [x] Split GDD daily contracts and pure record building from ThingsBoard reads.
  - The 82-line calendar/device contract and 125-line pure record builder split from the former
    283-line mixed module, which is now a 126-line ThingsBoard read owner. Ten production
    consumers import their direct owner, moved names are absent from the effectful module, and
    the duplicated base-temperature threshold now has one definition. Focused warnings-fatal
    coverage passes 46 tests, and `make all` passes 1,840 tests with 12 skipped.

- [x] Split production stage execution from Dagster result shaping.
  - The 94-line effectful standalone workflow and 173-line pure typed result owner replace the
    244-line mixed module. Production output and stage-eight asset consumers now import their
    direct owner, the retired module is absent, and surface coverage rejects compatibility
    exports. Focused validation passed in both environments: 20 Dagster tests, plus 15 main-env
    tests with 5 expected optional-dependency skips. `make all` passes with 1839 tests and 12
    expected skips.

- [x] Split Kubernetes Job identity, manifest, and rclone support into direct owners.
  - Seven production renderers now import the 87-line identity, 116-line generic manifest, or
    66-line rclone-container owner directly; the former 247-line mixed support module is
    absent. Focused manifest and ownership coverage passes 31 tests, and `make all` passes
    1,839 tests with 12 skipped.

- [x] Split sorted and unsorted Dagster media defaults into direct owners.
  - Seven production consumers now import the 78-line shared environment, 137-line
    sorted-media, or 88-line unsorted-intake owner directly; the former 264-line mixed
    aggregate and its unsorted-named shared limit are absent. Focused coverage passes 11
    dependency-free tests and 35 Dagster-enabled tests, and `make all` passes 1,839 tests with
    12 skipped.

- [x] Split Dagster asset-job construction from schedule policy.
  - The 160-line job and 114-line schedule owners replace the 285-line mixed module, while
    definitions compose both owners directly and keep the total assembly surface at 380 lines.
    The dedicated Dagster environment resolves Dagster 1.13.17 with dagster-k8s 0.29.17 and
    passes 39 focused tests; the isolated main environment retains ChirpStack's Protobuf 7
    runtime, and `make all` passes 1,839 tests with 12 skipped.

- [x] Align local and deployed Dagster dependency contracts.
  - Canonical requirements now pin Dagster and dagster-webserver 1.13.17 plus dagster-k8s and
    dagster-postgres 0.29.17. The local definitions environment and image build consume that
    one file; the Dockerfile no longer repeats its former 1.8/0.24 pins and verifies the
    installed graph and direct imports. A fresh environment passed `pip check` and direct
    warning-strict imports; 8 main-environment contract tests and all 79 dedicated Dagster
    tests pass with warnings fatal. `make all` passes with 1839 tests and 12 expected skips.
    The live image digest remains unchanged until an operator-controlled build and rollout.

- [x] Split I360 metadata attachment contracts, encoding, and validation.
  - The 100-line contract, 89-line encoder, and 123-line decoder owners replace the 274-line
    mixed codec across the runtime, generated processor, and MediaSDK image build path without
    compatibility exports. pytest-xdist 3.8.0 is installed and recorded for reproducible worker
    control. Focused coverage passes 16 tests, and `make all` passes 1,838 tests with 12
    skipped.

- [x] Split STAC collection definitions from item serialization.
  - Pipeline registration and local search now import the 66-line collection or 212-line item
    owner directly; the former 234-line mixed module and its incidental mapping exports are
    absent. Focused coverage passes 41 tests, and `make all` passes 1,838 tests with 12
    skipped.

- [x] Split capture geometry from spatial-record projection.
  - Four production consumers now import the 136-line capture or 153-line record-candidate
    owner directly; the former 251-line mixed module and its incidental asset-ID surface are
    absent. Focused coverage passes 41 tests, and `make all` passes 1,837 tests with 12
    skipped.

- [x] Split mixed Dagster previews by materialization ownership.
  - Five production asset/job modules now import the 153-line media-report, 56-line
    registration, or 52-line validation preview owner directly; the former 272-line mixed
    aggregate and its incidental helper exports are absent. Focused coverage passes 22 tests
    with 6 skipped, and `make all` passes 1,837 tests with 12 skipped.

- [x] Split dataset lifecycle CLI commands from report catalog workflows.
  - Two production composition roots now consume the 142-line dataset or 125-line report
    catalog owner directly; the former 244-line mixed module is absent, and CLI ownership tests
    have a focused 134-line owner. Focused coverage passes 40 tests, and `make all` passes
    1,837 tests with 12 skipped.

- [x] Split full sorted metadata reports from fan-out and object assembly.
  - Two full-report and two fan-out production consumers now import the 82-line full or
    155-line fan-out owner directly; both reuse the 97-line object-to-envelope builder, and the
    former 275-line mixed owner no longer exposes the moved operations. Focused coverage passes
    62 tests with 7 skipped, and `make all` passes 1,837 tests with 12 skipped.

- [x] Split mixed intake CLI commands by workflow ownership.
  - Two production composition roots now consume the 115-line sorted-media, 91-line
    unsorted-intake, and 137-line prepared-report workflow owners directly; the former 279-line
    mixed module is absent. Focused coverage passes 71 tests, and `make all` passes 1,837 tests
    with 12 skipped.

- [x] Split per-object extractor recording from threaded attachment.
  - One sorted production consumer now imports the 111-line object owner directly; the former
    158-line mixed module is a 65-line threaded attachment owner with the moved helper absent.
    Focused coverage passes 56 tests with 6 skipped, and `make all` passes 1,837 tests with 12
    skipped.

- [x] Split extractor recording configuration from effectful attachment.
  - Four external production consumers now import the 101-line config owner directly; the
    former 228-line mixed module is a 158-line materialization/attachment owner with moved
    names absent. Focused coverage passes 56 tests with 6 skipped, and `make all` passes 1,837
    tests with 12 skipped.

- [x] Split extractor output aggregation from runtime execution.
  - Three production report consumers now import the 43-line summary owner directly; the former
    233-line runtime module is 200 lines with the moved helper absent. Focused coverage passes
    39 tests with 6 skipped, and `make all` passes 1,837 tests with 12 skipped.

- [x] Split sorting approval planning from manifest filesystem workflow.
  - Two production write consumers now import the 117-line workflow owner directly; the former
    244-line mixed module is a 142-line pure plan owner with write helpers absent. Focused
    coverage passes 69 tests with 6 skipped, and `make all` passes 1,837 tests with 12 skipped.

- [x] Split extractor execution contracts from runtime execution.
  - Six external production consumers now import the 31-line contract owner directly; the
    former 244-line mixed module is a 233-line runtime owner with moved names absent. Focused
    coverage passes 46 tests with 6 skipped, and `make all` passes 1,837 tests with 12 skipped.

- [x] Split metadata file contracts from report payload construction.
  - Eleven production consumers now import the 117-line file-contract owner directly; the
    former 210-line mixed helper is a 151-line extractor-backed payload owner with moved names
    absent. Focused coverage passes 86 tests with 6 skipped, and `make all` passes 1,837 tests
    with 12 skipped.

- [x] Split sorted-media scan contracts from S3 execution.
  - Nine production consumers now import the 94-line contract owner directly; the former
    184-line mixed scanner is a 124-line effectful owner exposing only scan execution, and
    moved names are absent. Focused coverage passes 80 tests with 10 skipped, and `make all`
    passes 1,836 tests with 12 skipped.

- [x] Split unsorted-intake options from S3 orchestration.
  - Seven production consumers now import the 72-line options owner directly;
    configuration-only callers avoid the 245-line S3 orchestration stack, whose moved names are
    absent. Focused coverage passes 89 tests with 10 skipped, and `make all` passes 1,836 tests
    with 12 skipped.

- [x] Split Dagster artifact roots from media defaults.
  - Ten production consumers now use the 29-line artifact-root or 262-line media-default owner
    directly; artifact-only publishers avoid the media stack, and the 282-line mixed module is
    removed without compatibility exports. Focused coverage passes 40 tests with 11 skipped,
    and `make all` passes 1,836 tests with 12 skipped.

- [x] Split KML tree queries from mutations.
  - Twelve production consumers now use the 299-line read-only query or 131-line mutation owner
    directly; immutable images require both, and the 212-line mixed helper is removed without
    compatibility exports. Focused coverage passes 48 tests, and `make all` passes 1,836 tests
    with 12 skipped.

- [x] Split datasource payloads from generated widget shells.
  - Fourteen production consumers now use the 99-line datasource/data-key or 174-line widget
    shell/layout owner directly; the 254-line aggregate helper is removed without compatibility
    exports. Focused coverage passes 46 tests, and `make all` passes 1,835 tests with 12
    skipped.

- [x] Split telemetry snapshot reads from historical windows.
  - Seventeen production consumers now use the 94-line snapshot or 181-line historical-window
    owner directly; the 259-line mixed reader is removed without compatibility exports. Focused
    coverage passes 128 tests, and `make all` passes 1,833 tests with 12 skipped.

- [x] Split source normalization and review policy from dataset validation.
  - Six production consumers now use the 35-line source and 32-line review owners directly; the
    dataset contract is reduced from 225 to 173 lines and exposes only schema constants, its
    typed record, and validation. Focused coverage passes 77 tests, and `make all` passes 1,833
    tests with 12 skipped.

- [x] Split spatial boundary labels from capture scope policy.
  - Eighteen production consumers now use the 41-line label and 148-line capture-policy owners
    directly; sole-use review details moved to sorting-candidate planning, and the 184-line
    mixed module is removed. Focused coverage passes 91 tests, and `make all` passes 1,833
    tests with 12 skipped.

- [x] Split block polygon lookup from hit summaries.
  - Twenty-two production consumers now use the 61-line polygon and 129-line hit-summary owners
    directly; the 202-line mixed KML block module is removed without compatibility exports.
    Focused coverage passes 131 tests, and `make all` passes 1,833 tests with 12 skipped.

- [x] Split strict ThingsBoard template traversal from chart selection.
  - Six generated-dashboard consumers now use the 196-line `thingsboard_template_payloads`
    owner directly; the former mixed module is reduced from 269 to 87 lines and exposes only
    composite chart selection. Focused coverage passes 29 tests, and `make all` passes 1,833
    tests with 12 skipped.

- [x] Move shared S3 object inventory contracts out of the sorted-media scanner.
  - Eighteen production importers now consume the 75-line `s3_media_objects` owner directly;
    the scanner is reduced from 237 to 184 lines and retains only sorted filtering, grouping,
    and summaries. Retired names are absent, and the full suite passes 1,833 tests with 12
    skips.

- [x] Split GPS coordinate validation from sidecar parsing.
  - An 81-line coordinate owner and 230-line sidecar-format owner replace the 289-line mixed
    parser. Sorter, map ingestion, ExifTool, and tests import their direct contract, the
    retired module is guarded absent, and the full suite passes 1,832 tests with 12 skips.

- [x] Split ThingsBoard device inventory from telemetry reads.
  - The 174-line inventory owner retains device pagination, identity, attributes, and
    snapshots; the 259-line telemetry owner now also holds key discovery and latest-value
    reads. Consumers import the direct owner, moved exports are absent, and the full suite
    passes 1,831 tests with 12 skips.

- [x] Bound failure-log target discovery and isolate fallback tests.
  - Pod-owner discovery now makes one fail-soft kubectl request with a five-second default
    timeout, wrapper tests install an isolated failing client, and portable unique stderr files
    are removed on exit. The full warning-strict suite completes with 1,830 passes and 12
    skips.

- [x] Split ThingsBoard authentication, transport, and entity ID ownership.
  - Direct auth, transport, and entity owners replace the mixed API module across dashboard,
    ChirpStack, PurpleAir, and test consumers; an absence guard prevents facade restoration.

- [x] Split fleet source packets and line serialization from correlation planning.
  - A 178-line packet owner and 85-line serializer leave the 169-line planner focused on safe
    timestamp correlation and missing-point selection, with retired exports guarded absent.

- [x] Split Dragino numeric packet planning and source cursors from materialization.
  - A 189-line pure planner and 79-line cursor owner leave the 265-line materializer focused on
    discovery, concurrency, artifact assembly, hashing, invariants, and reporting.

- [x] Split the ATMOS41 payload recovery plan from live-service orchestration.
  - A 159-line dependency-free plan owns validation, typed rendering, and report composition;
    the 163-line command retains ThingsBoard, ChirpStack, Influx, persistence, and diagnostics.

- [x] Consolidate authenticated Influx line writes behind one transport owner.
  - Six consumers now share request construction and rejected response capture while retaining
    caller-owned batching, endpoint precision, status policy, and recovery reports.

- [x] Split Dragino numeric artifact materialization from destructive Influx mutation.
  - Replaced the 558-line mixed command with a 103-line public CLI, a 415-line read-only
    materialization owner, and a 253-line hash-guarded delete/write/replay owner.

- [x] Split fleet Influx backfill planning, source discovery, and transport into direct owners.
  - The command is now 273 lines of CLI/report orchestration, the Dragino rebuild consumes
    public owners instead of private command helpers, and timestamp/write contracts are intact.

- [x] Consolidate Influx line-protocol escaping and tag rendering in one direct owner.
  - The ATMOS gap backfill, fleet backfill, Dragino numeric rebuild, and primary-replica replay
    now share one documented measurement/tag renderer without forwarding aliases.

- [x] Split frontend Field Capture API transport, capture mutation, and Scout query ownership.
  - The former 269-line mixed client is now a 56-line inert contract owner, a 41-line shared
    transport owner, a 102-line capture mutation owner, and a 94-line private/public Scout
    request owner. Nine production consumers import those direct owners; the aggregate is
    absent without compatibility exports. Focused warnings-fatal coverage passes 9 tests;
    frontend typecheck and production build both pass; and `make all` passes 1,898 tests with
    12 skipped.

- [x] Split public Scout request and map lifecycle from control presentation.
  - The former 272-line mixed control is now a 162-line presentation component plus a 149-line
    direct lifecycle hook. Credential-free filtering, cancellation, selection freshness,
    route/playback requests, and MapLibre composition are absent from the component; the shared
    source inventory and playback view model also moved from the 180-line record renderer to a
    16-line inert owner. Focused warnings-fatal coverage passes 16 tests; frontend typecheck and
    production build both pass; and `make all` passes 1,899 tests with 12 skipped.

- [x] Split private Scout record lifecycle from owner-panel presentation.
  - The former 230-line mixed owner panel is now a 112-line presentation component plus a
    156-line direct lifecycle hook. Authenticated listing, current-user filter enforcement,
    cancellation, selection, route/playback requests, and owner-authorized visibility mutation
    are absent from the panel. Focused warnings-fatal coverage passes 17 tests; frontend
    typecheck and production build both pass; and `make all` passes 1,900 tests with 12 skipped.

- [x] Split browser UI-state schema and snapshot ownership from storage transport.
  - The former 245-line mixed module is now a 28-line browser-storage owner, a 145-line
    current-schema decoder, and a 101-line loaded-slice snapshot builder. Domain validation and
    feature-ID collection are absent from the storage transport. Focused warnings-fatal
    coverage passes 16 tests; frontend typecheck and production build both pass; and `make all`
    passes 1,900 tests with 12 skipped.

- [x] Split Scout MediaRecorder lifecycle from GPS track ownership.
  - The former 228-line mixed hook is now a 123-line GPS track owner plus a 137-line direct
    media-recording hook. Browser media acquisition, recorder cleanup, capture-event creation,
    and signed upload are absent from the GPS owner. Focused warnings-fatal coverage passes 17
    tests; frontend typecheck and production build both pass; and `make all` passes 1,900 tests
    with 12 skipped.

- [x] Split Field Capture location and attachment lifecycle from submission orchestration.
  - The former 192-line mixed hook is now a 122-line record-submission orchestrator plus a
    56-line coordinate owner and a 63-line attachment-upload owner. Browser geolocation and
    per-file signed-upload state are absent from the orchestrator. Focused warnings-fatal
    coverage passes 17 tests; frontend typecheck and production build both pass; and `make all`
    passes 1,900 tests with 12 skipped.

- [x] Split catalog, reference-layer, and initial-camera synchronization ownership.
  - The retired 190-line aggregate hook is absent. `MapApp` now composes a 72-line catalog
    raster owner, a 94-line boundary/sensor reference-overlay owner, and a 66-line first-fit
    camera owner. Focused warnings-fatal coverage passes 16 tests; frontend typecheck and
    production build both pass; and `make all` passes 1,900 tests with 12 skipped.

- [x] Split fleet-backfill contracts and reporting from live execution.
  - The former 441-line mixed executor is now a 308-line live workflow owner plus a 68-line
    settings/admission owner and a 99-line reporting owner. The command imports each direct
    contract without compatibility exports. Focused warnings-fatal coverage passes 11 tests;
    Ruff and Python compilation pass; and `make all` passes 1,900 tests with 12 skipped.

## Maintenance

- [x] Reuse shared paginated S3 listing in sorted-mismatch transport.

- [x] Consolidate raw S3 listing across GIS, storage alignment, and sorter on shared CLI
      transport.

- [x] Consolidate map boto3 client construction under a shared runtime owner.

- [x] Consolidate generic S3 URI classification and construction under the shared parser owner.

- [x] Consolidate map-ingestion mapping normalization on the shared value helper.

- [x] Consolidate remaining map-ingestion mapping guards on shared normalization.

- [x] Consolidate EM500 report timestamp serialization in the history contract.
