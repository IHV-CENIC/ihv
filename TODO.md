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

- [x] Eliminate the remaining exact production function duplicates by giving strict optional
      strings, relative parent paths, and bounded S3 operation selection one direct owner each;
      migrate all consumers and extend existing owner tests without adding duplicate cases.

- [x] Consolidate the duplicated Field Capture and live-catalog psycopg JSON adapters in one
      map-wide database-value owner, migrate all writers and runtime images directly, and
      replace the two identical adapter tests with one owner-level contract test.

- [x] Consolidate duplicated map and sorter AWS CLI command, JSON decoding, and paginated
      raw-object listing mechanics in one repository-wide S3 CLI owner, migrate all consumers
      and runtime images directly, and remove the map-local and sorter-local copies.

- [x] Consolidate duplicated PurpleAir and Weather.gov kubectl subprocess and rendered-manifest
      application mechanics in one dashboard transport owner, migrate both deployment commands
      and tests directly, and remove their private transport copies.

- [x] Remove the final standalone canonical S3 URI parser calls from the sorted scanner, sorter
      runtime, and UgCS consumer suites while retaining their parser-backed scan,
      runtime-context, and remote-load integration coverage.

- [x] Remove canonical S3 URI parser cases left in the map-local path suite after parser
      ownership moved to `scripts.s3_uri`, retaining map-only classification and construction
      coverage and the direct parser's complete contract tests.

- [x] Remove sorter-owned ExifTool text-parser tests left in the map-ingestion CSV adapter
      suite, retain invalid-input coverage on the direct parser owner, and remove the
      duplicated Insta360 downsampling scenario.

- [x] Remove duplicated ThingsBoard reference-device lifecycle tests from the PurpleAir and
      Weather.gov suites, retain source-profile and composition coverage, and give the shared
      lifecycle one direct behavior-test owner.

- [x] Consolidate duplicated PurpleAir and Weather.gov ThingsBoard reference-device lookup,
      creation, ID, access-token, attribute-write, and public-assignment mechanics in one
      direct lifecycle owner while keeping each source profile domain-owned.

- [x] Consolidate duplicated CVAT seed-task lookup and image-task submission in one direct
      client owner, migrate both semantic seed creators to package entrypoints, and add exact
      command and ownership coverage without compatibility fallbacks.

- [x] Split SMTP configuration and delivery from Kubernetes failure-alert transition, state,
      and message policy; migrate the command and generated ConfigMap to the direct transport
      owner; and add security-mode coverage without compatibility exports.

- [x] Split bounded STT upload/audio preparation from Canary CUDA model lifecycle and
      inference, migrate the server to the direct input owner, and add direct media-command and
      ownership coverage without compatibility exports.

- [x] Split Registry v2 challenge acquisition/classification and GitLab API v4 metadata
      transport from the diagnosis CLI, migrate direct tests and docs, and remove transport
      APIs from the command without compatibility exports.

- [x] Split shared UgCS source CLI arguments and output-path sanitization from local/S3 source
      loading, migrate entrypoints and output planning to their direct owners, and remove those
      exports from the source loader without compatibility aliases.

- [x] Split live Apogee UV ChirpStack, ThingsBoard, and InfluxDB acquisition from pure runtime
      correlation and CLI/report composition, migrate the audit command and ownership tests to
      the direct source owner, and remove provider readers from the audit owner without
      compatibility exports.

- [x] Split direct-ODM shared Job identity/PVC contracts, high-resource processor rendering,
      and low-resource source/workspace transfer rendering into direct owners, remove the
      aggregate Job module, and migrate lifecycle and retry consumers without compatibility
      exports.

- [x] Split embedded-GPS cache identity and local/S3 dispatch from reusable bounded direct-S3
      transport, migrate transport tests to the direct owner, and remove boto3 client and URI
      mechanics from the cache module without compatibility exports.

- [x] Split pre-upload reconcile local move/deduplication/quarantine mechanics from ephemeral
      rclone S3 environment, URI, and command execution, migrate the installed backup workflow
      to both direct owners, and remove the mixed runtime module.

- [x] Split sorted metadata partial-report deduplication and relation reconciliation from final
      report envelope and summary construction, migrate consumers to the direct merge owner,
      and remove payload-module merge exports without compatibility aliases.

- [x] Split Milesight fleet and reliability-command policy from concurrent ChirpStack feature
      rollout execution, remove the mixed feature owner, and migrate every consumer to the
      direct modules without compatibility exports.

- [x] Split persisted public-map application state and catalog lifecycle from `MapApp`
      shell/render composition, migrate runtime and control consumers to the direct hook, and
      remove `MapApp` storage/catalog ownership without compatibility exports.

- [x] Split ThingsBoard upgrade-backup request validation and live resource selection from
      kubectl/remote-script execution, migrate the command and tests to the direct policy
      owner, and remove command-module policy exports without compatibility aliases.

- [x] Split sensor-sanitizer rule-chain planning from authenticated tenant tests, snapshots,
      apply, and CLI orchestration, migrating consumers to the direct planner without
      compatibility exports.

- [x] Split soil-by-block existing-dashboard reconciliation and widget construction into direct
      owners, remove the underspecified generation helper, and leave layout as composition
      without compatibility exports.

- [x] Split block-GDD overview and per-block detail chart construction into direct owners,
      consolidate shared cumulative-line styling in the GDD series owner, remove the mixed
      chart module, and migrate composition and tests without compatibility exports.

- [x] Split processed-unsorted local candidate inventory and typed plan execution, remove the
      mixed reconcile owner, and migrate the backup coordinator and installed payload to direct
      owners without compatibility aliases.

- [x] Split sorted-mismatch execution context and destination-conflict backup preflight from
      copy/verify/delete execution, migrate consumers to direct owners, and remove the
      execution-module context export without compatibility aliases.

- [x] Split Nerfstudio training runtime and artifact export mechanics from the public mode
      runner, stage both direct owners only in the trainer image, and preserve
      input/finalization composition without compatibility wrappers.

- [x] Split COLMAP source acquisition/frame extraction from image transformation/decode
      preflight, remove the mixed helper, and migrate every runtime and image-build context to
      the two direct owners without a compatibility wrapper.

- [x] Split Coder local env/runtime helpers and deployment readiness policy from
      deployment/verification entrypoints, eliminate duplicated env decoding, and migrate both
      commands to direct owners without compatibility wrappers.

- [x] Split placeholder/Kaniko manifest rendering from Kubernetes manifest/Job lifecycle,
      remove the mixed helper, and migrate render-only and cluster-mutating consumers to direct
      owners without compatibility wrappers.

- [x] Split GPU-preflight node/manifest rendering from Kubernetes diagnostics, polling, and
      retry execution, remove the mixed helper, and migrate scene submission to direct owners
      without compatibility wrappers.

- [x] Split Splat run-verification Kubernetes transport from COLMAP, training, and upload
      policy, leaving the public CLI as the configuration and summary root without
      compatibility wrappers.

- [x] Split COLMAP preset/GPU policy and reconstruction phase execution from
      input/scratch/persistence orchestration, consolidate preset decoding, and stage the
      direct owner through every image-build context without compatibility wrappers.

- [x] Split Nerfstudio command/checkpoint policy from training-input and processed-dataset
      lifecycle, remove `nerfstudio_runtime_helpers.sh`, and migrate trainer/standalone
      contexts to direct owners without compatibility wrappers.

- [x] Split in-cluster image-build context/authentication policy and Kaniko manifest rendering
      into direct shell owners, leaving `build_images_in_k8s.sh` as the public configuration
      and Job-sequencing root without compatibility wrappers.

- [x] Split kubectl runtime bootstrap, cross-namespace Secret synchronization, storage-Job
      setup, and Nerfstudio RBAC validation into direct shell owners, remove
      `kubernetes_environment.sh`, and migrate every caller without compatibility shims.

- [x] Split forward copy/tagging report selection from rollback report execution, leaving
      `review_action_execution_reports.py` as the workflow artifact-composition root and
      migrating direct consumers without compatibility exports.

- [x] Split scene build-context staging, local stage-job execution, and delegated server-runner
      execution into direct owners, leaving `submit_scene.sh` as the configuration/dispatch
      composition root without compatibility wrappers.

- [x] Split rclone credential/config and canonical mount-command execution from
      root/import-export mount policy, remove the mixed helper, and migrate the local S3 CLI
      without compatibility shims.

- [x] Split Nerfstudio command entrypoints and dataset/cache validation from provenance,
      failure reporting, upload, and cleanup helpers, remove the mixed aggregate, and stage
      both direct owners through container and standalone contexts without compatibility shims.

- [x] Split browser UI-state serialization/persistence from catalog-record restoration, move
      one-consumer restoration policy into the catalog owner, remove the mixed aggregate, and
      migrate direct consumers without compatibility exports.

- [x] Split Field Capture geolocation, event creation, and attachment-upload lifecycle from
      submission-form presentation, migrate the component to a direct hook without forwarding
      exports, and preserve standalone/session behavior and status messages.

- [x] Split Field Capture account lifecycle state and Better Auth commands from account-card
      presentation, migrate the component to a direct hook without forwarding exports, and
      preserve all five account modes and messages.

- [x] Split COLMAP input staging and image preflight from output metadata, checkpoint, and
      persistence helpers, remove the mixed helper module, and stage both direct owners through
      every image-build context without compatibility shims, stale extractor paths, or an
      incompatible local archive root.

- [x] Consolidate exact chart-template selection into the strict ThingsBoard template owner,
      split generated-export normalization into a direct owner, remove the mixed
      generated-dashboard helper, and migrate all dashboard families without compatibility
      exports.

- [x] Split Nerfstudio notebook submission, Kubernetes monitoring, and S3 output-inspection
      cell owners, remove the mixed run-cell module, and compose the notebook spec directly
      without compatibility exports.

- [x] Split grouped copy, marker, and source-delete execution from review-action report
      assembly, remove the mixed copy/move module, and consolidate copy/rollback report
      orchestration without compatibility exports.

- [x] Split forward sorting-approval candidate and copy planning from rollback selection and
      delete operations, remove the mixed operation module, and migrate the manifest composer
      without forwarding exports.

- [x] Split upload-watcher environment settings from durable cursor and decision state, remove
      the mixed core module, and migrate the Dagster adapter without compatibility exports.

- [x] Split related-record queries from audited writes across local and live catalog backends,
      remove the mixed related-record owners, and migrate direct consumers without
      compatibility properties.

- [x] Split live dataset queries from audited dataset writes, remove the mixed dataset catalog,
      and migrate ingestion consumers without compatibility exports.

- [x] Split Scout event reads from visibility mutation, remove the aggregate repository, and
      migrate private/public and owner-write routes to direct repositories without
      compatibility exports.

- [x] Split review-action client/head transport from guarded write/delete operations, remove
      the aggregate Python S3 owner, and migrate direct consumers without compatibility
      exports.

- [x] Split GDD widget construction from layout placement, remove the typed aggregate bundle,
      and migrate the generator without re-exports.

- [x] Split raw sorted-mismatch AWS transport from destination verification, remove the
      aggregate S3 owner, and migrate direct consumers without compatibility exports.

- [x] Split Apogee replay device/history acquisition from write and checkpoint orchestration,
      migrating direct consumers without compatibility exports.

- [x] Split live spatial-reference CLI loaders from dataset catalog commands, and compose their
      parser and dispatch registries directly without forwarding exports.

- [x] Split field-capture block calibration/ranking from tier and weekly-cadence policy, remove
      the aggregate schedule planner, and migrate direct consumers with cached-payload parity.

- [x] Make Nerfstudio notebook cell IDs deterministic and reconcile the tracked artifact to its
      direct source spec.

- [x] Split Nerfstudio notebook environment bootstrap from S3 input configuration, remove the
      setup-cell aggregate, and migrate direct consumers without re-exports.

- [x] Split block-GDD telemetry key/materialization ownership from corrected-series planning,
      migrating direct consumers without re-exports.

- [x] Split multi-year GDD template presentation from the JavaScript SVG controller, remove the
      aggregate renderer, and migrate direct consumers without re-exports.

- [x] Split KML geometry conversion and coordinate counting from GIS hierarchy and metadata
      normalization, migrating direct consumers without re-exports.

- [x] Split Milesight profile contracts, gRPC access, and decoder execution from guarded
      transaction/CLI orchestration, migrating direct consumers without re-exports.

- [x] Split the static local-alignment Bash template and approved-move rendering from
      executable file output, with byte-for-byte artifact parity and direct coverage.

- [x] Split mixed Scout owner-scope behavior and source-boundary regression, with deterministic
      module-level test doubles and unchanged private/public coverage.

- [x] Split CVAT shim contracts and focused route registrars from application factory
      lifecycle/backend composition, including deployed image sources and direct coverage.

- [x] Split ExifTool GPS command and expanded-track selection policy from runtime
      filesystem/subprocess handling, with direct coverage and no forwarding APIs.

- [x] Split i360 embedded-field category/format policy from summary-row assembly, migrate
      direct coverage, and remove summary forwarding APIs.

- [x] Split GitLab registry probe acquisition from report rendering, reduce the CLI to
      composition, and migrate direct coverage without forwarding APIs.

- [x] Split public Scout media playback from authenticated upload/playback routes, migrate
      application composition directly, and remove the mixed media registrar.

- [x] Split Weather.gov observation-page decoding from bounded history orchestration, stage the
      direct owner in Kubernetes, and migrate coverage without forwarding APIs.

- [x] Split grouped ThingsBoard exact-layout reuse from default-grid placement, migrate the
      generator directly, and remove the mixed placement module.

- [x] Split ThingsBoard device-block live inventory and preview rendering from the sync CLI,
      then migrate direct coverage without forwarding APIs.

- [x] Decompose corrected GDD daily component resolution, provenance, and point materialization
      while retaining complete-until-gap output and later unresolved-date auditing.

- [x] Split PurpleAir local telemetry from real-time/historical API record ownership, share
      only finite-number normalization, and migrate direct consumers without compatibility
      exports.

- [x] Split reusable sensor-location identity and mismatch policy from dashboard comparison CLI
      I/O and reporting, then migrate direct coverage.

- [x] Split i360 sorter-report parsing from ffprobe duration sources, remove their aggregate
      module, and migrate direct ownership coverage.

- [x] Split sorter timestamp/GPS seam-boundary evidence from hard block-transition summary
      policy and migrate direct coverage.

- [x] Split unsorted-intake capture grouping from path identity, migrate direct consumers, and
      remove the retired Mini fallback from sorting documentation.

- [x] Split MCP code metadata from Python AST symbol extraction and remove the duplicate symbol
      contract.

- [x] Split KSTS NOAA daily-observation recovery from telemetry and cumulative-GDD
      serialization.

- [x] Split I360 stitch manifest validation and execution ordering from kubectl runtime behind
      typed planned Jobs.

- [x] Split sensor-sheet source matching from row projection behind a typed enrichment
      reference.

- [x] Promote sorted-mismatch plan-state and generated-object ownership, and decompose split
      and combination lineage planning.

- [x] Consolidate PostGIS GeoJSON polygon decoding in one map-owned contract and migrate sorter
      and reference consumers.

- [x] Split polygon interior-search ownership from KML parsing and decompose per-placemark
      block-label planning.

- [x] Split the pure I360 metadata-attachment codec and validation contract from filesystem and
      CLI ownership, then migrate processor imports and image packaging.

- [x] Split the soil-block widget entry contract from template discovery and quad enrichment,
      and consolidate datasource decoding.

- [x] Split spatial-assignment contract serialization from decision payload builders and
      migrate all direct consumers.

- [x] Split unsorted embedded-GPS record policy from cache/loader orchestration and replace the
      extraction argument bundle with typed settings.

- [x] Split pure I360 MediaSDK command planning from runtime adapter orchestration and remove
      ignored CLI options.

- [x] Consolidate ATMOS 41 rule-node reconciliation in a direct metadata-plan owner separate
      from tenant command orchestration.

- [x] Split Apogee UV record planning from bounded replay orchestration and replace the replay
      argument bundle with typed settings.

- [x] Split EM500 DR2 uplink evidence from extension runtime orchestration.

- [x] Split EM500 RF window analysis and extension-audit ownership from command orchestration.

- [x] Split PurpleAir historical replay and live-tail restoration from command orchestration.

- [x] Split EM500 status stream and retained-report resume ownership from query orchestration.

- [x] Split sequential and spatially tiled direct-ODM recovery strategies from validated
      dispatch.

- [x] Split EM500 local-history comparison and resume ownership from fleet orchestration.

- [x] Split review-action block mutation and split-set materialization from top-level decision
      application, with all callers migrated to direct owners.

- [x] Split route-footprint evidence and disconnected-boundary fallback from split-candidate
      payload assembly without compatibility exports.

- [x] Split sorted-mismatch S3 plan execution from report lifecycle coordination behind a typed
      direct owner with destructive-operation coverage.

- [x] Split immutable PurpleAir chart specifications from mutable ThingsBoard dashboard
      generation and migrate callers to the direct owner.

- [x] Split direct-ODM publication retry and registration ownership so the durable state
      registry retains only workspace-upload and COG observation.

- [x] Updated INFLUXDB_TOKEN added to .env; verify that it is working and that we can
      read/write to the ihv bucket in influxdb; finish pending tasks that are waiting for
      updated influxdb credentials
  - [x] Prove the least-privilege split without exposing the token: a uniquely tagged point
        returned HTTP 204 on write and exact readback through the in-cluster owner credential;
        the integration token itself correctly rejects Flux queries with HTTP 401.
  - [x] Preflight and update all 11 ChirpStack InfluxDB v2 integrations, then reread every
        application and re-probe the installed credential. All preflight and post-apply writes
        returned HTTP 204, with no rollback required.
  - [x] Correlate fresh post-rotation values and frame counters in both sinks for EM500-CO2
        unit 6, ATMOS 41, and Apogee UV. Credential-free evidence is retained in
        `dashboard/chirpstack/reconciliation/influxdb-token-recovery.json` and
        `dashboard/chirpstack/reconciliation/influxdb-live-recovery.json`.

- [x] audit the lorawan devices signal strength and assess options for improvement if needed;
      make sure that the devices are transmitting at the correct power levels and that they are
      not being affected by any interference; if there are any issues, investigate and resolve
      them
  - [x] Audit all 27 registered devices over a current 72-hour ThingsBoard window, including
        counter-proven loss, resets, DR, RSSI, SNR, assigned profile, and ADR algorithm. The
        result is 13 healthy, five marginal, eight weak, and the never-joined seismic node
        inactive. Evidence is retained in
        `dashboard/chirpstack/reconciliation/lorawan-fleet-rf-audit.json`.
  - [x] Complete the independent DR2 gates. Unit 6 improved from 21/148 missing uplinks
        (14.19%) at DR3 to 15/143 (10.49%) at DR2; unit 8 improved from 25/148 (16.89%) to
        20/142 (14.08%). Unit 5's completed 17.01% to 8.72% result remains valid. All three
        still have roughly -111 dBm median RSSI and weak longer-window delivery, so keep the
        bounded DR2 profiles and prioritize a nearer or second gateway over broader ADR
        changes.
  - [x] Check gateway/channel and power-control evidence. The sole Kona gateway is online and
        received 6,201 packets across all eight US915 uplink frequencies; per-frequency totals
        span 671-819 rather than showing a dead channel. Strong-link devices remain healthy, so
        there is no fleet-wide interference signature. Every device profile has an ADR
        algorithm, but LoRaWAN uplinks do not expose actual radio output power; retain physical
        ToolBox or spectrum-analyzer verification if exact conducted/radiated power is needed.
  - [x] Preserve the existing remote-safety boundary. Do not extend the unit-5/6/8 DR2
        allowlist or clone new Dragino profiles without a family-specific dry run, transition
        proof, and explicit approval. Current additional weak paths are EM300-DI, CO2 unit 2,
        SDI-12 unit 4, and SE0X units 2 and 4; a better-sited gateway addresses all of them
        without increasing airtime or changing healthy nodes.

- [x] CO2 sensors in the blocks record temperature; add a GDD chart card with each block's GDD
      (avg the 2 CO2 readings) and the weatherstation/ksts lines so we can see any trends; add
      a card for each block with lines for upslope/downslope air temp GDD and soil temp GDD
      (avg the quad temp readings); for the CO2 and soil temp calculations, generate fields
      that fill in the gaps with ksts data (mark them as 'corrected')
  - [x] Resolve the exact two CO2 and two soil-temperature sources for each of B North, F,
        Ca-Cc, and P. Materialize 216 vineyard-local days through August 4 across all 16
        devices, including block averages and one direct corrected soil curve per slope, and
        verify all 3,456 written records with zero readback mismatches.
  - [x] Quantify the soil-minus-KSTS behavior before filling gaps, then simplify it to one
        operator-readable rule. All 23 gaps occur during May 9–18 or June 25–July 7; the
        combined May–July physical-probe median and mean are both +4.18 °C. Apply `KSTS + 4 °C`
        to every missing soil component in every block/date and mark it `KSTS-corrected(+4C)`.
        Air gaps remain unshifted.
  - [x] Publish and anonymously verify `Block Growing Degree Days` with the four requested
        slope/source lines plus Weather Station GDD in every block card. Embed synchronized
        season-year selectors in both existing single-season cards, and add browser-proven
        hover/focus emphasis and per-line visibility toggles to the multi-year comparison.
  - [x] Use KSTS + 0 °C as each CO2 curve's pre-start baseline: units 5, 7, 6, and 8 begin
        March 26 (84 baseline days each), while units 3, 4, 2, and 1 begin January 1 (zero).
        Record the exact native start and baseline interval per device. Add the corrected
        block-soil overview, dash every air-derived line, and explain every line family in a
        bottom dashboard card.

- [x] investigate and plan for upgrading the deployed cluster Thingsboard to the latest stable
      version; we need to make sure that the upgrade process is well-documented and that we
      have a rollback plan in case of any issues; also make sure that we have a backup of the
      current configuration and data before proceeding with the upgrade; we cannot disrupt any
      of the existing data in Thingsboard
  - [x] Confirm the active production path is the nested Compose stack in
        `nrp-thingsboard/thingsboard-dind-auto`, not the scaled-to-zero Kubernetes-native
        services, and verify the current official 4.2.1 image digest, PostgreSQL 16 database,
        Kafka queue, public HTTP health, and tenant inventory.
  - [x] Select official ThingsBoard CE 4.3.1.3 as the current stable target and document its
        direct 4.2.1.x transition, one-time `UPGRADE_TB=true` requirement, Angular 20 staging
        gate, exact production sequence, and database-aware rollback in
        `dashboard/thingsboard/UPGRADE.md`.
  - [x] Create a transaction-consistent 637,828,181-byte logical dump plus configuration
        snapshot and SHA-256 manifest on the separate backup PVC. The full archive restored
        into an isolated PostgreSQL clone and its 4.3.1.3 migration finished successfully; all
        tenant entity counts and both tenant widget types remained exact while the expected
        system widget catalog changed from 682 to 1,047 entries. Credential-free evidence is
        retained in `dashboard/thingsboard/reconciliation/thingsboard-upgrade-readiness.json`.
        Production remained on 4.2.1 and HTTP 200. The production rollout remains gated on a
        staging browser pass, named maintenance/rollback ownership, and a fresh cutover backup.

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
    `device_frmpayload_data_uv_a_irradiance_w_m2`. After the fleet token repair, frame 76673
    wrote 18.5823 W/m² to InfluxDB at `2026-08-09T15:43:17.406847815Z` and reached ThingsBoard
    20 ms later with the same value and frame counter. No Apogee-specific decoder work remains.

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

- [/] there are gaps in thingsboard sensor values due to chirpstack outages; did the sensors
  eventually transmit those missing packets when chirpstack went back online? if so, can we
  backfill influxdb/thingsboard with the missing values?
  - [x] Audit retained ThingsBoard `f_cnt` history. The 2026-05-07 through 2026-05-19 window
        has 2,086 skipped counters and 35 backwards transitions; 2026-06-24 through 2026-07-08
        has 1,716 skips and 33 backwards transitions. Backwards counters alone do not prove
        delayed uplinks because they are indistinguishable from device counter resets.
  - [ ] Obtain ChirpStack uplink retention/export access for each outage window. A gap can only
        be backfilled when its original uplink payload survived there; ThingsBoard has no
        late-delivered source packet to replay. InfluxDB writes are restored, but that cannot
        recreate missing source payloads or their original observation timestamps.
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
    - Corrected on 2026-08-09: all 11 applications now use the verified replacement write token
      and fresh rows reach InfluxDB. No retained uplink history source is exposed by the tenant
      API, so the May and June source gaps remain independently blocked.

## Maintenance

- [x] Split block-GDD series math from per-device materialization planning.
  - [x] Move telemetry key families and block/slope composition into a typed plan owner,
        leaving corrected-series and KSTS fallback mathematics in the numerical core.
  - [x] Migrate every producer, verifier, dashboard consumer, and focused test without
        compatibility exports; document and validate the boundary.

- [x] Split GIS reference KML parsing from KMZ archive ownership.
  - [x] Move feature, container, geometry, style, and schema normalization into a typed KML
        parser while keeping ZIP integrity and embedded-resource retention in the archive
        owner.
  - [x] Migrate direct-owner tests, document the boundary, and run repository-native
        validation.

- [x] Split Dagster run-pod health analysis from command orchestration.
  - [x] Move payload loading, argument parsing, process output, and exit-status handling into a
        deployed CLI owner while keeping pod/event classification pure.
  - [x] Mount both direct owners, migrate focused tests, document the boundary, and run
        repository-native validation.

- [x] Consolidate Milesight profile synchronization ownership.
  - [x] Move shared ChirpStack discovery, decoder execution, guarded mutation, rollback, and
        report assembly out of the EM300-DI and EM500-PP commands into one direct owner.
  - [x] Keep device-specific payload validation in each command, migrate tests without
        compatibility exports, document the boundary, and run repository-native validation.

- [x] Split live-catalog SQL audit, record-query, and spatial ownership.
  - [x] Replace the mixed SQL aggregate with direct audit, record-query, and spatial-write
        modules, then migrate every production caller without compatibility exports.
  - [x] Document the new persistence boundaries and run focused plus repository-native
        validation.

- [x] Consolidate generated ThingsBoard dashboard composition across production builders.
  - [x] Make the shared helper own chart-template selection and removal of server-assigned
        export fields.
  - [x] Migrate PurpleAir, device-health, block-GDD, and vineyard-GDD builders to the canonical
        composition flow without changing their generated payloads.
  - [x] Document the direct ownership boundary and run focused plus repository-native
        validation.

- [x] Split block GDD chart, correction-guide, and dashboard composition ownership.
  - [x] Move timeseries construction and the static guide payload into direct production owners
        while reducing duplicated overview construction.
  - [x] Keep dashboard generation deterministic, migrate consumers without compatibility
        exports, and document and validate the new boundaries.

- [x] Retire completed ATMOS 41 historical replay and legacy reconciliation tooling.
  - [x] Remove the one-time replay command, orchestration, planning, and shifted-row matching
        modules while preserving the deployed telemetry normalizer and durable reconciliation
        evidence.
  - [x] Migrate shared telemetry-write coverage, add source-absence boundaries, reconcile
        operator/test documentation, and run repository-native validation.

- [x] Retire review-sheet action aliases and accept only canonical decision tokens.
  - [x] Remove migration-era synonyms, blank-action inference, and token normalization from the
        decision parser and refresh consumer.
  - [x] Migrate tests and operator documentation to the five canonical actions, with
        source-absence coverage for the retired tokens.

- [x] Retire completed patch-based ChirpStack codec migration tooling.
  - [x] Remove the deployed SE0X strict-JavaScript and Apogee UV legacy-codec transformation
        commands while preserving their durable rollout evidence and current runtime audits.
  - [x] Replace old-codec migration tests with source-absence coverage and run
        repository-native validation.

- [x] Add canonical `make format`, `make lint`, `make build`, and ordered `make all` targets
      with first-party-only scopes, restore repository-wide formatter compliance, and resolve
      all configured lint warnings.

- [x] Retire the obsolete `_sorted_data` upload and correction-report compatibility paths.
  - [x] Remove the migration-era local directory gate and reject every report URI outside the
        canonical `IHV/SORTED/` root through the standard parser contract.
  - [x] Migrate focused tests, add source-absence coverage, and run repository-native checks.

- [x] Consolidate ChirpStack downlink event correlation and split EM500 status capture from CLI
      orchestration.
  - [x] Give streamed-event parsing, freshness checks, payload decoding, and queue-item
        delivery evidence one shared production owner used by history, status, and reliability
        commands.
  - [x] Move the duplicated initial/resume EM500 status state machine into a documented pure
        capture module while preserving the report schema and guarded queue lifecycle.
  - [x] Protect the direct module boundaries and run focused plus repository-native validation.
