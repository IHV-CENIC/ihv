# IHV - TODO Tasklist

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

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

- `EM300-DI` is a device outside the IHV project scope. Retain its existing audit evidence and
  tooling until it is retired, but do not schedule further source reconciliation or recovery
  work. Remove the device and its remaining integration and inventory entries in a future
  legacy-device retirement.

- Resolve the four SE0X-LS devices. Their deployed 1.0.0 firmware has no documented history
  protocol. Obtain a vendor-supported firmware/protocol and validate it. Undocumented Dragino
  commands should not be tried on the live fleet.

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
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

- configure chirpstack/mqtt to also output to sage node

## Pending Tasks

- [x] Restore strict Mypy coverage for map PostgreSQL entrypoints.
  - Declare the `psycopg2` stubs and resolve the generic `error_type` defaults in
    `map.environment` so direct Mypy checks no longer require import suppression or stop in
    imported settings/repository modules.

## Maintenance

- [x] Share Field Capture media playback fulfillment across private and public routes.
  - Keep owner/public SQL predicates and authenticated/unauthenticated endpoints independent
    while `media_records` shares query normalization, `media_service` shares completed-upload
    presigning, and `api_http` shares identical 404/409 response mapping.

- [x] Share file-level GPS metadata summaries across embedded and sidecar ingestion.
  - Keep embedded full-point serialization and sidecar bounded sampling plus format-specific
    parsing independent while `gps_metadata_summary` owns their common parsed state, point
    count/endpoints, reason, and altitude-provenance fields.

- [x] Share ThingsBoard data-key post-processing normalization.
  - Keep PurpleAir, Weather Station, and GDD series specifications, scripts, labels, axes,
    units, and layout policy independent while `thingsboard_datasource_payloads` owns their
    common enabled-state update and stale `postFuncBody` removal.

- [x] Share one-container rclone transfer Job assembly across map pipelines.
  - Keep Direct ODM and I360 names, labels, container scripts/resources, PVCs, validation, and
    node-selection policy independent while `map.ingestion.kubernetes_rclone_container` owns
    their shared 12-hour single-container Job envelope and rclone configuration volume.

- [x] Share map repository migration bootstrapping.
  - Keep Field Capture and sensor-ingestion settings, repositories, and schemas independent
    while `map.postgres_runtime` owns environment-to-repository construction and the existing
    initialize/always-close lifecycle.

- [x] Share delivery-validation CLI parsing across alert monitors.
  - Preserve each monitor's flag spelling, help text, configuration, and delivery policy while
    the shared alert owner handles their common one-flag argument parser.

- [x] Share compact and expanded ExifTool GPS pass execution.
  - Keep command construction, text parsing, and track-selection policy independent while one
    runtime owner handles bounded execution, usable-output selection, and parser dispatch.

- [x] Share InfluxDB measurement tag schema queries.
  - Keep key/value schema functions and tag arguments explicit while one private query owner
    handles their common bucket, measurement, range, transport, and annotated-CSV parsing.

- [x] Share exact required environment values across operational commands.
  - Preserve raw secret and DSN bytes plus existing error text while `scripts.environment` owns
    missing-value validation used by ChirpStack, Influx recovery, and sensor-report tools.

- [x] Share EM500 fleet and ThingsBoard snapshot projections.
  - Keep each audit and query policy independent while the fleet policy owns the canonical
    EM500-CO2 subset and the device-query snapshot owns display-name indexing used by readers.

- [x] Share GIS sensor-sheet command lifecycle.
  - Keep enrichment inputs and mapping/output construction independent while one command owner
    handles the shared sensor CSV, ThingsBoard configuration, page-size and output arguments,
    expected source failures, and exit status.

- [x] Share sensor-repository historical-window query scoping.
  - Keep aggregate projections and result normalization independent while one private query
    owner handles the half-open Influx-source window, optional device filter, parameter order,
    and row fetch.

- [x] Share ElementTree KMZ command lifecycle.
  - Keep mutation logic, extra flags, result types, and exact operator text independent while
    one KMZ command owner handles common input/output arguments, expected archive/XML failures,
    and ordered success-line emission.

- [x] Share ThingsBoard dashboard mutation command lifecycle.
  - Keep create-versus-replace selection, title policy, result shapes, identity safeguards, and
    exact operator text independent while one command owner handles common config/page/layout/
    output arguments, HTTP-aware errors, result emission, and canonical JSON writes.

- [x] Share ThingsBoard rule-chain command lifecycle.
  - Keep normalizer and sanitizer test inputs, graph planners, and exact operator messages
    independent while one command owner handles common credentials/snapshot/apply arguments,
    authenticated session setup, test-result JSON, reconciliation dispatch, and status output.

- [x] Share dashboard inventory command lifecycle across InfluxDB and ThingsBoard.
  - Keep service credentials, domain arguments, collectors, console summaries, and Markdown
    renderers independent while one dashboard owner handles configuration arguments, parsing,
    expected collection failures, canonical JSON, and output dispatch.

- [x] Share direct CVAT shim backend selection.
  - Keep SAM3 and YOLO26 backend classes, defaults, environment names, and exact unknown-value
    errors independent while the existing CVAT support owner normalizes values and dispatches
    constructors.

- [x] Share ThingsBoard dashboard widget selectors across regression suites.
  - Keep dashboard-specific assertions local while the existing ThingsBoard test-support owner
    validates the exported configuration/widgets shape and selects widgets by stable ID/title.

- [x] Correlate and stop the overnight Prometheus alert stream at its actual delivery source.
  - Exclude completed retrying Jobs from failure recording, move the InfluxDB watchdog after
    snapshot finalization, and give the geographically distributed Kafka quorum bounded WAN
    election, request, and fetch headroom.

- [x] Share local file-backed alert setup and JSON diagnostic dispatch across Mac monitors.
  - Keep the archive watchdog's notification suppression and the external cluster monitor's
    delivery enabled while one sender-owned path configures file state, recovery transitions,
    stable local identity defaults, and temporary JSON details.

- [x] Share unsigned projected-service-account JWT fixtures across Dagster health tests.
  - Keep freshness and shell integration scenarios independent while one test-support owner
    renders their compact, unpadded header and claims segments.

- [x] Share positive numeric environment selection and validation.
  - Public integer and float readers retain their typed conversion behavior while one private
    core owns environment/default selection, optional blank fallback, and strict-positive
    validation.

- [x] Share UgCS route CLI parsing, source loading, and canonical JSON reporting.
  - Keep boundary KML and summary CSV options/results independent while one focused owner
    composes their shared source, output, and coordinate arguments and loads selected sources.

- [x] Share required-field validation across map dataset and note contracts.
  - Keep each contract's required-field list, record type, schema rules, and exact diagnostics
    while the existing validation owner performs ordered missing/falsey-field detection.

- [x] Share ChirpStack integration synchronization command lifecycle.
  - Keep InfluxDB and Postgres HTTP preflight, mutation, verification, and rollback policies
    independent while one command owner handles common arguments, exact secret lookup,
    authenticated client construction, operator errors, and canonical JSON reports.

- [x] Share stem-based media and sidecar key lookup.
  - Explicit public functions retain both relationship directions while one private primitive
    owns parent/stem normalization, deterministic extension casing/order, prefix assembly, and
    candidate membership.

- [x] Share equal-weighted hourly KSTS aggregation across temperature and humidity.
  - Temperature conversion/bounds and humidity bounds remain independent extractors while one
    helper owns date validation, day/hour bucketing, duplicate-report averaging, and
    mean-of-hourly-means projection.

- [x] Share finite KSTS offset projection across GDD fallback series.
  - The soil and CO2 public builders retain their named offset contracts while one private
    projector owns finite-value filtering and per-day Celsius adjustment.

- [x] Share comma-separated environment parsing across runtime owners.
  - `scripts.environment` now owns trimming, empty-item removal, default selection, and
    optional blank-as-missing and stable de-duplication for Prometheus, ChirpStack, Field
    Capture, and Dagster settings. Format-specific CSV/Kafka/GIS parsers and isolated MCP/Yolo
    packages retain their independent contracts.

- [x] Share the rclone configuration volume contract across map transfer Jobs.
  - The shared Kubernetes rclone renderer now appends its own `/config/rclone` mount and owns
    the matching `emptyDir`; direct ODM, full-resolution COG, and I360 Jobs retain only their
    workspace volumes and stage commands.

- [x] Centralize finite numeric normalization across dashboard source adapters.
  - `dashboard.numeric_values` now owns bool rejection, float coercion, finiteness, and
    optional inclusive bounds while PurpleAir, ThingsBoard, Weather.gov, and NOAA adapters
    retain their source shapes and domain limits.

- [x] Share ThingsBoard frame reads across sensor reconciliation workflows.
  - Packet parity now owns frame-counter SQL, typed decoding, and optional missing-key
    filtering; Postgres payload repair retains only its scalar-source and write-planning
    policy.

- [x] Reuse the strict aware-UTC parser for ChirpStack recovery query timestamps.
  - The history module now retains only its Unix-second adapter and vendor query API while
    `scripts.time_helpers` owns ISO-8601 decoding and timezone validation.

- [x] Share Dagster per-set discovery and partial-report persistence across media jobs.
  - `map.ingestion.dagster_parallel_report_sets` now owns dynamic mapping and run-isolated
    artifact mechanics while sorted and unsorted op names, configs, callbacks, and merge policy
    remain separate.

- [x] Reuse the canonical object-JSON loader for sensor backfill report merging.
  - Every report part now passes through `scripts.json_helpers.load_json_object` while the
    merger retains its ordering, contiguity, persisted-parity, and error-exit policy.

- [x] Reuse the canonical aware RFC 3339 parser in the shared S3 operation lock.
  - `storage.scripts.s3_operation_lock` now routes server ordering and lease-expiry timestamps
    through `scripts.time_helpers` while retaining fail-closed handling for malformed expiry
    candidates.

- [x] Centralize structured failure-alert transition dispatch across Python monitors.
  - `scripts.send_k8s_failure_alert.AlertTransition` now carries logical identity, state,
    diagnostics, and persistence ownership for the Prometheus bridge, ChirpStack dead-man, Mac
    archive watchdog, and external cluster monitor. The stable shell CLI dispatches the same
    request owner.

- [x] Centralize the repeated nested-key assertion used by credential-free ChirpStack
      reconciliation tests.
  - `tests.chirpstack_reconciliation_test_support` now owns recursive JSON-key collection and a
    diagnostic assertion. Four evidence tests retain their artifact-specific forbidden-key sets
    without copying the traversal implementation.

- [x] Centralize the repeated recording embedded-GPS loader used by sorted and unsorted map
      report tests.
  - `tests.map_ingestion_unsorted_report_support` now owns the stable H4 GPS result and
    requested key capture used by five cache, extraction, and limit regressions.
    Scenario-specific embedded-GPS loaders remain local to the tests whose behavior differs.

- [x] Centralize operational environment text and positive-integer parsing across Prometheus
      and ChirpStack monitors while preserving blank/default and validation behavior.
  - `scripts.environment` now owns stripped/default text, required text, positive integers, and
    the existing positive floating-point policy. Five monitoring entrypoints import those
    owners directly, while an explicit blank-as-missing option preserves Prometheus behavior.
    Regenerating the deployment bundle also closed its drift from the already-committed
    Prometheus self-alert filtering and recovery-debounce sources.

- [x] Stop Prometheus email-alert recursion and per-Job near-deadline churn; keep the bridge
      within its live deadline.

<!-- working-on: Deploy the external Mac Studio monitor's 420-second bridge-freshness threshold after `ihv-mac-studio.localdomain` resolves again, then verify LaunchAgent state and one healthy observation. -->

- [/] Deploy the external Mac Studio monitor's 420-second bridge-freshness threshold after
  `ihv-mac-studio.localdomain` resolves again, then verify LaunchAgent state and one healthy
  observation.

- [x] Stop recovered CronJob failures and transient deadline diagnostics from generating
      continuing Prometheus mail, and keep affected monitoring Jobs off the observed unstable
      nodes.

- [x] Stop external cluster-monitor alert flapping when namespace email-bridge Jobs are
      delayed.

- [x] Audit Mac Studio nightly S3 deletions since delete-enabled sync was deployed, restore
      true deletions without reviving moved keys, and return the nightly upload to copy-only.
  - S3 phase complete: all 434,923 post-cutover delete markers are classified, and all 292
    Studio-sync-attributed missing objects (6,806,406,263 bytes) are restored and verified.
  - The separately attributed 47-photo CENIC-board batch was also restored at operator request
    and verified; total recovered objects are now 339 (7,041,639,549 bytes).
  - Restored and content-verified the same 339 objects in both Studio backup trees without
    overwriting local conflicts. The installed nightly wrapper was dry-run against both upload
    roots as copy-only, and the 02:00 nightly and 15-minute local-mirror LaunchAgents were
    reloaded without starting an unexpected transfer.

- [/] Replace the legacy VS Code default interpreter with explicit Python Environments projects
  for the repository root and `map`.

- [x] Debounce Prometheus recovery delivery across transient missing-series reads so one
      CronJob incident cannot restart a failure/recovery email loop.

- [x] Refresh sensor-event planner statistics during schema initialization and tune
      auto-analyze so the rare watchdog lookup keeps using its partial index.

- [x] Reconcile the VS Code interpreter validation with explicit per-workspace environments
      without reintroducing the global IHV interpreter.

- [x] Migrate existing monitors to Prometheus, retain `ihv-prometheus-alert-email` as the
      namespace delivery adapter, add independent freshness monitoring, dual-run suppression,
      verification, and an external Mac Studio cluster-health monitor.

- [x] Scope the Prometheus email bridge to IHV firing series and add retry/consecutive-failure
      handling.

- [x] Harden sensor ingestion against database stalls by offloading blocking repository calls,
      separating process liveness from database readiness, and bounding PostgreSQL operations;
      diagnose and safely recover the stuck Dagster run pod reported by the health CronJob.

- [x] Extract checked-in dashboard loading and authenticated fetch/prepare/save composition
      into a reusable ThingsBoard reconciliation owner. Keep create-versus-replace policy,
      exact errors, result payloads, CLI flags, and dashboard-ID safeguards in their direct
      commands, and keep layout-mapping validation type-safe.

- [x] Extract root-rule-chain fetch, dry-run/apply branching, recovery snapshot, and mutation
      transport into a reusable ThingsBoard reconciliation owner. Keep normalizer and sanitizer
      planning, tenant test inputs, CLI flags, and messages in their direct commands, and keep
      the underlying optional request-timeout branch type-safe.

- [x] Centralize the ElementTree KMZ parse, mutate, and serialize lifecycle in the shared
      archive owner. Migrate the five ElementTree commands directly while preserving payload
      sanitization, resource filtering, archive metadata, and CLI behavior.

- [x] Split application-integration inventory and mutation ownership out of the high-fan-in
      ChirpStack client into a dedicated reusable module. Migrate callers directly without
      compatibility exports and preserve authenticated request behavior.

- [x] Centralize filtered ChirpStack InfluxDB/HTTP integration detail inventories and mutation
      requests in the shared authenticated client. Remove the two synchronizer transport
      subclasses while preserving filtering, ordering, verification, and rollback policy.

- [x] Finish the canonical pretty JSON stdout migration for the remaining exact-match
      ChirpStack, InfluxDB, and map-ingestion commands while preserving separate artifact-path
      and process-exit policies.

- [x] Centralize ChirpStack tenant application and integration-kind traversal in the shared
      authenticated client while preserving synchronizer-specific filtering and ordering.

- [x] Centralize canonical dashboard JSON report emission in the shared JSON helper. Migrate
      ChirpStack, InfluxDB, and ThingsBoard operator commands without changing optional
      artifact writes, sorted pretty stdout, parent-directory creation, or command exit
      decisions.

- [x] Split `dashboard.influxdb.influxdb_common` into direct authentication/context, REST
      transport, and annotated-Flux owners. Migrate all inventory, token-rotation, and
      PurpleAir provisioning callers without a compatibility facade; preserve request,
      authentication, and query behavior with focused ownership coverage.
