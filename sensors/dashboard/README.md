# Dashboard

[Sensor overview](../README.md) · [Sensor architecture](../ARCHITECTURE.md) ·
[Sensor TODO](../TODO.md)

**Service links:** [ThingsBoard](https://tb.nrp-nautilus.io/) ·
[InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/). Sign in with a project account.
See [public dashboards](../../ACCESS.md#thingsboard-public-dashboards) for anonymous viewing.

This directory tracks the current dashboard assets for the IHV telemetry stack:

- ThingsBoard dashboard exports under `sensors/dashboard/thingsboard/`
- the InfluxDB OSS v2 API reference under `sensors/influxdb/`
- dashboard-specific planning in `sensors/dashboard/DASHBOARD.md`

ThingsBoard production upgrade planning, verified backup commands, no-go gates, and rollback
steps live in [`../thingsboard/UPGRADE.md`](../thingsboard/UPGRADE.md).

The repository stores dashboard definitions and access notes, but it does not store live
credentials.

## Current Assets

- `sensors/data/device_block_map.json`: a normalized device identity map that joins the GIS
  sensor sheet block assignments to live ThingsBoard `device_name` and `dev_eui` values, with
  lookups by device name, by dev_eui, and by block

- `sensors/dashboard/thingsboard/device_health.json`: a compact fleet-health ThingsBoard
  dashboard export with battery, battery telemetry, battery voltage, RSSI, SNR, link margin,
  frame counter, and device-status charts

- `sensors/dashboard/thingsboard/soil_sensors_by_block.json`: a block-grouped soil-sensor
  ThingsBoard dashboard export generated from the live `Soil Sensors` widget schema plus
  `sensors/data/device_block_map.json`

- `sensors/dashboard/thingsboard/soil_sensors_by_block_slope.json`: a soil-only ThingsBoard
  dashboard export grouped by canonical block/slope pairs while preserving the split slope
  layout

- `sensors/dashboard/thingsboard/matric_sensors_by_block.json`: a matric-only ThingsBoard
  dashboard export grouped by canonical vineyard blocks

- `sensors/dashboard/thingsboard/co2_by_block.json`: a CO2-only ThingsBoard dashboard export
  grouped by canonical vineyard blocks

- `sensors/thingsboard/VARIABLES`: a live-backed inventory of dashboard aliases, widget data
  keys, widget titles, and cross-dashboard links across the current ThingsBoard tenant

- `sensors/dashboard/thingsboard/soil_sensors_live.json`: the redacted live `Soil Sensors`
  export used as the template source for the grouped dashboard generators

- `sensors/dashboard/thingsboard/thingsboard_dashboard_helpers.py`: one typed, tolerant
  projection of optional existing-dashboard widgets, layout cells, titles, indexes, and
  dimensions used to preserve layouts

- `sensors/dashboard/thingsboard/thingsboard_template_payloads.py`: strict traversal of
  required template widgets, layout cells, datasources, and data keys used by generated
  dashboard builders over the repository decoded-container validator

- `sensors/dashboard/thingsboard/thingsboard_dashboard_templates.py`: exact composite
  chart-template selection for builders that consume a widget, layout, datasource, and data key
  together

- `sensors/dashboard/thingsboard/thingsboard_generated_dashboard_export.py`: canonical
  generated export normalization, live-server field removal, shared metadata, widget/layout
  replacement, and declarative object-JSON input/output CLI handling. PurpleAir, device-health,
  GDD, soil, matric, and CO2 builders reuse the payload owner. Device-health, GDD, soil,
  matric, and CO2 commands also reuse its CLI lifecycle, with typed command-owned policy for
  optional layouts and metric-derived destinations.

- `sensors/thingsboard/thingsboard_telemetry_keys.json`: a redacted live ThingsBoard device and
  telemetry-key inventory used by the grouped dashboard generators and related joins

- `sensors/thingsboard/thingsboard_device_queries.py`: authenticated device-info pagination,
  identity and name-index projection, server-scope attribute reads, and shared session/snapshot
  ownership

- `gis/sensor_sheet/generate_device_block_map.py`: complete live-device projection and GIS
  mapping. It selects attribute names before device-info names, excludes unusable and non-IHV
  identities, and preserves sorted duplicate precedence. It shares authenticated queries and
  text policy

- `sensors/thingsboard/sync_thingsboard_device_blocks.py`: complete live identity projection,
  target admission, mapping, and private planned previews. Bound plans retain ordered updates
  and unmatched names. The command retains the preview-only default and optional apply flag.

- `sensors/thingsboard/thingsboard_device_block_sync_execution.py`: typed update records,
  ordered authenticated `SERVER_SCOPE` cleanup/write, and conditional device label and
  description updates

- `sensors/thingsboard/thingsboard_telemetry_inventory.py`: redacted device and global
  telemetry-key report assembly for the telemetry inventory command

- `sensors/dashboard/thingsboard/weather_station.json`: the checked-in `Weather Station`
  dashboard export, bound to the ATMOS 41 and Apogee SU-221 UV telemetry devices and explicit
  about interval, rolling 24-hour, rolling 10-day, and UV-A irradiance units

- `sensors/dashboard/thingsboard/growing_degree_days.json`: the checked-in
  `Growing Degree Days` dashboard, with synchronized in-card 2020–2026 year dropdowns, a
  January 1–September 30 visible range, and two cumulative lines in 2026

- `sensors/dashboard/thingsboard/block_growing_degree_days.json`: the public five-card block
  GDD dashboard with an overview and four block-specific air/soil comparisons

- `sensors/thingsboard/gdd/block_sources.py`: the exact block, slope, CO2-temperature, and
  single- or four-probe soil-temperature source mapping owner

- `sensors/thingsboard/gdd/block_series.py`: corrected air/soil series mathematics. It resolves
  daily components directly over repository-wide finite-float normalization. It owns one typed
  KSTS fallback specification and builder for the exact CO2/soil offsets and provenance. Its
  complete-until-gap cumulative policy continues auditing later unresolved dates

- `sensors/thingsboard/gdd/block_plan.py`: complete season preparation binding deterministic
  block, slope, and quad-soil corrected telemetry to matching credential-free coverage and
  correction evidence

- `sensors/thingsboard/gdd/block_materialization.py`: one typed curve-kind materializer over
  the exact telemetry key families, plan contract, and deterministic per-device timestamp
  merging and ordering

- `sensors/thingsboard/gdd/block_telemetry.py`: exact vineyard-local server-side daily source
  averages plus derived-field readback verification over repository-wide finite-float
  normalization

- `sensors/thingsboard/gdd/backfill_block.py`: dry-run-first live collection, optional block
  GDD materialization, exact readback verification, intermediate failure persistence, and CLI
  orchestration over the repository JSON report emitter

- `sensors/dashboard/thingsboard/gdd/block_dashboard_widgets.py`: complete air, soil, block,
  reference, guide, and layout content. A private chart builder binds one template. IDs,
  correction descriptions, curve order, and matching layout cells share this owner.

- `sensors/dashboard/thingsboard/gdd/block_dashboard_generation.py`: source resolution, export
  metadata, timewindow configuration, generated-widget replacement, and declarations for the
  shared package-command JSON lifecycle and successful exit adapter

- `sensors/dashboard/thingsboard/gdd/dashboard_generation.py`: the stable builder for export
  metadata and timewindow policy, bound directly to the shared generated-dashboard command and
  JSON I/O

- `sensors/dashboard/thingsboard/gdd/dashboard_series.py`: the direct owner for GDD
  post-processing scripts, shared chart data-key construction behind the public temperature and
  materialized-GDD builders, complete cumulative datasources through `CumulativeGddSeries`, and
  chart-axis policy

- `sensors/dashboard/thingsboard/gdd/dashboard_widgets.py`: the direct owner for GDD stable
  widget IDs, chart construction, and synchronized selectors embedded in both single-season
  cards. It binds datasources with identities from the shared GDD contract

- `sensors/dashboard/thingsboard/gdd/dashboard_layout.py`: matching stable main-layout
  placement for the single-season charts, selectors, and multi-year comparison card

- `sensors/dashboard/thingsboard/gdd/dashboard_timewindow.py`: the shared exact vineyard-season
  dashboard timewindow owner used by both GDD generators

- `sensors/dashboard/thingsboard/gdd/year_selector_widget.py`: the typed tenant widget
  definition, instance defaults, renderer assets, and exact vineyard-local year windows used by
  the GDD season dropdown

- `sensors/dashboard/thingsboard/gdd/provision_year_selector.py`: the GDD selector definition
  binding for the shared widget-type provisioning command

- `sensors/dashboard/thingsboard/gdd/multi_year_template.py`: the tenant-owned accessible HTML
  and self-contained CSS presentation for the multi-year comparison card

- `sensors/dashboard/thingsboard/gdd/multi_year_series.py`: dependency-free vineyard-local
  timestamp, source/year admission, stable month/day-axis, and annual-series normalization

- `sensors/dashboard/thingsboard/gdd/multi_year_controller.py`: the SVG rendering lifecycle
  with per-line visibility toggles and hover/focus emphasis across normalized cumulative GDD
  series

- `sensors/dashboard/thingsboard/gdd/multi_year_widget.py`: the fixed comparison timewindow,
  default configuration, typed tenant widget definition, and generated dashboard-instance
  payload

- `sensors/dashboard/thingsboard/gdd/provision_multi_year_widget.py`: the multi-year definition
  binding for the shared widget-type provisioning command

- `sensors/dashboard/thingsboard/widget_type_payloads.py`: the pure typed-definition contract
  and shared tenant widget descriptor serializer

- `sensors/dashboard/thingsboard/widget_type_provisioning.py`: the shared authenticated
  widget-type persistence, save-response validation, CLI argument, and insertion-order report
  composition over the repository JSON emitter

- `sensors/thingsboard/patches/thingsboard-v4.2.1-us-date-format.patch`: the upstream
  ThingsBoard v4.2.1 frontend patch that retains the native time-window picker while changing
  its input locale and fixed-range label to U.S. month/day/year formatting

- `sensors/thingsboard/upgrade_backup/policy.py`: the pure upgrade-backup request validator and
  live Pod/reconstruction-resource selector

- `sensors/thingsboard/upgrade_backup/kubernetes_io.py`: namespace-scoped kubectl queries
  through `common.io.kubectl`, streamed remote helpers, and private reconstruction-resource
  snapshot writes

- `sensors/thingsboard/upgrade_backup/backup.py`: guarded backup sequencing, arguments,
  diagnostics, and output for the consistent PostgreSQL dump, full clone restore, and isolated
  target database migration rehearsal

- `sensors/thingsboard/public_transport_contract.py`: pure procfs/PostgreSQL parsing, Service
  normalization, and fail-closed public ThingsBoard cutover decisions

- `sensors/thingsboard/audit_public_transport_contract.py`: read-only Kubernetes, Docker,
  exact-log-signature, and external-connectivity collection plus report/CLI ownership for the
  public transport contract

- `sensors/thingsboard/UPGRADE.md`: the active 4.2.1-to-4.3.1.3 topology, staging gates,
  production cutover sequence, and database-aware rollback runbook

- `sensors/thingsboard/kafka/state.py`: pure Kafka topic/config/quorum parsing and the
  topic-state record

- `sensors/thingsboard/kafka/plan.py`: fail-closed three-broker validation and deterministic
  complete-inventory plan hashing

- `sensors/thingsboard/kafka/kubernetes_io.py`: checked live StatefulSet, broker, quorum, and
  topic capture plus bounded Kafka topic-config mutations

- `sensors/thingsboard/kafka/topic_durability.py`: dry-run-first, plan-hash-gated Kafka topic
  `min.insync.replicas` workflow with durable exact-override rollback reports and CLI
  sequencing

- `sensors/transport/http_transport.py`: shared request construction and response opening with
  an optional TLS context, JSON requests, JSON/text response decoding, and complete
  success/HTTP-error response capture for PurpleAir, Weather.gov, NOAA, InfluxDB
  query/mutation, ChirpStack replay, and the ThingsBoard and InfluxDB operator clients.
  Endpoints, headers, timeouts, credentials, payloads, stream decoding, empty-body behavior,
  and accepted-status policy remain caller-owned

- `common.values.numeric_values`: repository-wide value-preserving native finite-number
  validation. It also owns non-boolean finite-float coercion with optional inclusive bounds and
  finite exact-integer normalization. The PurpleAir, ChirpStack replay, ThingsBoard, fleet
  recovery, Weather.gov, NOAA, sensor history, UgCS, GPS, and altitude adapters reuse it

- `sensors/thingsboard/gdd/ksts_archive_normalization.py`: complete NOAA KSTS CSV
  normalization. It owns unit conversion, daily-summary selection, equal-weighted day/hour
  aggregation for temperature and humidity, trace rain, local-day timestamps, telemetry keys,
  rounding, and cumulative GDD over the shared calculation contract. Typed daily recovery
  remains private

- `sensors/thingsboard/gdd/ksts_archive_source.py`: official LCD version/URL selection, NOAA
  download, inclusive year-range orchestration, and normalized coverage reporting

- `sensors/thingsboard/gdd/backfill_ksts_historical.py`: the authenticated, idempotent KSTS
  archive backfill command and durable report owner over the repository JSON emitter

- `sensors/thingsboard/gdd/daily_contract.py`: canonical ATMOS/KSTS device IDs, tracked season
  range and ATMOS availability, vineyard timezone and exact day/season boundaries,
  base-temperature and unrounded daily/cumulative GDD calculation policy, and stable
  derived-record timestamps

- `sensors/thingsboard/gdd/cli_dates.py`: shared ISO date argument parsing and last-complete
  vineyard-day defaults for daily GDD materialization commands

- `sensors/thingsboard/gdd/hybrid_records.py`: pure source selection, output telemetry keys,
  and corrected ATMOS/KSTS record serialization

- `sensors/thingsboard/gdd/hybrid_temperatures.py`: ThingsBoard aggregate-shape adaptation and
  daily ATMOS/KSTS source collection over repository-wide finite-float coercion

- `sensors/thingsboard/gdd/backfill_hybrid.py`: the authenticated 2026 GDD materialization
  command for the ATMOS and KSTS devices, with optional reports delegated to the repository
  JSON emitter

- `sensors/thingsboard/gdd/ksts_daily_summary_gaps.py` and
  `backfill_ksts_daily_summary_gaps.py`: official NCEI Data Service recovery and exact-readback
  ownership for missing KSTS daily summary temperatures

- `sensors/thingsboard/weather_gov/station.py`: the station identity, GeoJSON adaptation,
  vineyard-distance ranking, and nearest-station owner over the repository shared unit-selected
  Haversine calculation

- `sensors/thingsboard/weather_gov/observation_pages.py`: Weather.gov observation feature,
  timestamp, and next-page adaptation with explicit response-shape validation

- `sensors/thingsboard/weather_gov/client.py`: shared Weather.gov base URL, request headers,
  timeout, and empty-response policy for station and observation requests

- `sensors/thingsboard/weather_gov/observations.py`: observation-window, bounded pagination,
  and timestamp-deduplication ownership over the repository aware-RFC3339 parser and renderer

- `sensors/thingsboard/weather_gov/telemetry.py`: the source-object temperature/humidity bounds
  and ThingsBoard telemetry-record adaptation owner using the repository strict
  RFC3339-to-Unix-millisecond conversion

- `sensors/thingsboard/thingsboard_telemetry_batches.py`: pure positive-size validation and
  order-preserving telemetry partitioning shared by tenant-authenticated and device-token write
  workflows

- `sensors/thingsboard/thingsboard_device_telemetry.py`: the least-privilege ThingsBoard
  device-token endpoint and batching adapter shared by rolling collection and the authenticated
  historical backfill. HTTP/JSON execution stays in `thingsboard_transport.py`

- `sensors/thingsboard/thingsboard_reference_device.py`: exact named-device lookup, idempotent
  creation, ID extraction, server-attribute writes, access-token reads, and explicit
  Public-customer assignment shared by repository-owned reference devices

- `sensors/thingsboard/weather_gov/observation_sync.py`: the thin package command for the
  rolling KSTS window. It selects that window through the repository aware-RFC3339 parser. It
  composes the source and sink owners. It emits the run report through the staged repository
  JSON owner

- `sensors/thingsboard/weather_gov/reference_device.py`: the immutable KSTS reference-device
  profile and station/distance provenance-attribute owner

- `common/io/kubectl.py`: checked, captured kubectl execution and stdin-only rendered-manifest
  application, shared by the collector deployments and other operator commands

- `sensors/thingsboard/weather_gov/sync_deployment.py`: the scoped device-token Secret, and
  hourly Kubernetes collector deployment composition owner

- `sensors/thingsboard/weather_gov/provision_reference.py`: the thin package command that
  composes station resolution, reference-device provisioning, and collector deployment

- `sensors/thingsboard/k8s/weather-gov-observation-sync.yaml`: the bounded, non-root hourly
  KSTS archive CronJob deployed in `ihv-cenic`

- `sensors/purpleair/`: the live and tiered historical PurpleAir API sources, the shared
  A/B-preserving telemetry contract, and least-privilege ThingsBoard and InfluxDB provisioning.
  It owns dual-sink replay verification. The historical command writes caches and reports
  directly through the shared atomic JSON writer; the cache owner loads, validates, and
  summarizes retained history. It owns insertion-order output through the repository JSON
  emitter, typed chart specifications, and public-dashboard generation/provisioning. It owns
  proximal ATMOS 41 environmental comparison and deployment commands. Live `DateTime` and
  local-sample `SensorId` validation reuse the strict decoded-text owner. Live, history, and
  comparison response shapes reuse its sibling object/list validator. The collector image
  contains that shared JSON owner, and each source retains its exact diagnostics.

- `sensors/purpleair/telemetry_values.py`: shared source timestamp and strict integer
  validation. Local collection and telemetry adaptation use the firmware timestamp parser
  directly, without a telemetry dependency on the HTTP source owner.

- `sensors/purpleair/atmos41/comparison_series.py`: ThingsBoard comparison-row adaptation over
  repository-wide finite-float coercion, PurpleAir corrections, and ATMOS temperature
  conversion

- `sensors/purpleair/atmos41/comparison.py`: complete source/window/correction/siting reports
  with private exact timestamp alignment, local-hour selection, error/correlation summaries,
  and hourly bias. Corrected summaries also supply the assessments

- `sensors/purpleair/environment.py`: literal dotenv and Kubernetes env-file parsing plus
  newline-safe private mode-0600 runtime-environment persistence

- `sensors/purpleair/provisioning/influxdb_authorization.py`: first-match PurpleAir token
  reuse, recoverable-token validation, and bucket-write authorization creation over the shared
  dedicated bucket-authorization type

- `sensors/purpleair/provisioning/runtime.py`: authenticated ThingsBoard/InfluxDB sink
  lifecycle, exact bucket resolution, runtime-environment handoff, and credential-free reports

- `sensors/purpleair/provisioning/provision.py`: dry-run-first defaults, arguments, credential
  admission, applied report composition over the repository JSON emitter, and process exit

- `sensors/dashboard/thingsboard/purpleair.json`: the live-exported public PurpleAir dashboard
  with seven charts for particulate A/B channels and raw, estimated, and ATMOS-referenced
  environmental readings

- [public_dashboard.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/purpleair/evidence/public_dashboard.json):
  credential-free dashboard, device, Public-customer, and anonymous-link reconciliation
  evidence

- [atmos41_comparison.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/purpleair/evidence/atmos41_comparison.json):
  credential-free aligned seven-day temperature/humidity error, correlation, hourly-bias, and
  siting evidence

- [historical_backfill.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/purpleair/evidence/historical_backfill.json):
  credential-free evidence for the completed 12,983-point coarse-to-fine replay and exact
  dual-sink value parity

- `sensors/purpleair/k8s/purpleair-sync.yaml`: the non-root PurpleAir collector Deployment in
  `ihv-cenic`, which runs the sync every 10 minutes. Its image stores every direct package
  dependency, including the shared JSON and time owners.

- `sensors/chirpstack/`: direct ChirpStack device/profile management, plus guarded Milesight
  history probing and timestamp-preserving reconciliation. It owns separate read-only DR2
  planning, guarded DR2 execution, pure fleet/feature policy, authenticated device-feature
  rollout, and thin package commands. It owns dedicated application-integration
  inventory/detail/mutation transport and the shared synchronization command lifecycle. It owns
  shared concurrent target-result collection, transactional Dragino decoder safety, and
  external-sink telemetry sentinel policy. It owns durable local receipt/replay ownership and
  current runtime audits. See the [ChirpStack runbook](../CHIRPSTACK.md)

- `sensors/chirpstack/guarded_profile_sync.py`: guarded device-profile change shared by the
  Dragino and Milesight synchronizers. It admits a profile only for its expected devices with
  empty downlink queues. It records the original snapshot once and updates each changed target.
  It reads every target back and restores the originals in reverse order on failure. It also
  runs the dry-run-first command.

- `sensors/chirpstack/dragino_codec_safety.py` and `sync_dragino_codec_safety.py`: idempotent
  SDI-12 FPort/battery and Dragino external-probe codec transforms plus fixed-sample
  validation, the four-profile snapshot shape, and the hardened-decoder read-back check over
  the guarded profile change

- `sensors/chirpstack/sensor_telemetry_safety.py`: value-preserving external-sink admission for
  invalid SDI-12 ports, Dragino probe state, TEROS-22 error codes, and Milesight EM500
  sentinels while leaving the exact raw archive unchanged

- `sensors/chirpstack/local_archive/` owns the local archive stack:

  - exact application and gateway MQTT persistence
  - native PostgreSQL receipt storage and per-sink delivery/attempt ledgers
  - timestamp-safe payload rendering
  - direct receipt, delivery-ledger, integration, schema, and external-sink delivery owners
  - one ordered Compose command builder shared by installation and watchdog execution
  - shared PostgreSQL installation execution and live rollout verification

  It also owns guarded direct-integration cutover/rollback, canonical shared JSON emission for
  installer and cutover reports, and continuous replay ownership. The minute-level Mac Studio
  watchdog in `storage/scripts/mac_watchdog/` checks this stack. It has separate shared
  contracts, Compose/database checks, host/state collection, and alert orchestration. It adds
  an authenticated cluster heartbeat and an independent external dead-man alert.

- [local-archive-rollout.json](../../tests/fixtures/operational_evidence/sensors/chirpstack/evidence/local-archive-rollout.json)
  and `local-archive-sink-parity.json`: credential-free broker durability, exact
  frozen-boundary parity, repair, cutover, and post-cutover live-delivery evidence

- [dragino-codec-safety-before.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/dragino-codec-safety-before.json)
  and `dragino-codec-safety-rollout.json`: credential-free complete-profile rollback state,
  exact assignments, live-derived decoder samples, and verified four-profile safety hashes

- `sensors/chirpstack/integrations/sync_postgres_http_integration.py`: preflighted,
  rollback-safe JSON HTTP integration policy bound directly to the shared synchronization
  command and application transport, with exact post-apply reread and no token material in
  reports

- [postgres-sensor-backfill.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/postgres-sensor-backfill.json)
  and `postgres-sensor-rollout.json`: credential-free source/target history parity and
  immutable deployment, integration, and live-write evidence for the Postgres sensor copy

- [em500-co2-1-history-proof.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-1-history-proof.json):
  redacted gateway transmission, confirmed device acknowledgement, ThingsBoard observation, and
  Milesight no-data response evidence for the bounded EM500-CO2 storage probe

- [milesight-fleet-history-proof.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/milesight-fleet-history-proof.json):
  redacted, queue-correlated proof that all eight EM500-CO2 devices and the active EM500-PP
  returned no-data for both a known ThingsBoard point and its hard-limited 20-minute window

- [milesight-reliability-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/milesight-reliability-rollout.json):
  redacted, queue-correlated proof that all nine active EM500 devices accepted storage,
  retransmission, and Rejoin Mode, plus the isolated unit-5 ADR profile assignment and
  effective DR2 readback

- [em500-co2-status-readback.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-status-readback.json):
  correlated status exchanges proving that all eight deployed replies omit calibration
  configuration

- [em500-co2-toolbox-calibration.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-toolbox-calibration.json):
  hashed physical ToolBox NFC evidence identifying all eight CO2 units and recording their
  common calibration configuration without retaining credentials or claiming calibration-action
  history

- [em500-co2-rf-pilot-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-rf-pilot-audit.json):
  reproducible matched and available 24-hour frame-counter windows around the completed unit-5
  DR2 pilot boundary

- [em500-co2-dr2-profile-reconciliation.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-dr2-profile-reconciliation.json)
  and `em500-co2-dr2-extension-apply.json`: exact-readback evidence for synchronizing the
  isolated profile with the current shared measurement contract and assigning it only to units
  6 and 8

- [em500-co2-dr2-extension-runtime.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-dr2-extension-runtime.json)
  and `em500-co2-dr2-extension-rf-audit.json`: correlated ChirpStack/ThingsBoard DR2 boundaries
  and independent pre/post RF windows for the two extension devices

- [em500-co2-history-integrity.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-history-integrity.json)
  and
  [em500-co2-local-history-verification.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-local-history-verification.json):
  complete ThingsBoard timestamp parity plus exact-value recent device-storage evidence for all
  eight EM500-CO2 units

- [dragino-datalog-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/dragino-datalog-rollout.json):
  credential-free, queue-correlated proof of the supported Dragino datalog settings,
  confirmed-uplink behavior, and the fleet restored 1,200-second interval

- [sensor-delivery-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/sensor-delivery-audit.json):
  credential-free correlation of the latest ChirpStack and ThingsBoard timestamps, with
  explicit inactive-device classification and the failed InfluxDB v2 authorization result

- [influxdb-token-creation-attempt.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/influxdb-token-creation-attempt.json):
  credential-free proof that the current operator session received HTTP 401 before a
  replacement token or ChirpStack mutation was created

- [chirpstack-upgrade.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/chirpstack-upgrade.json):
  credential-free proof of the 4.13.0-to-4.19.0 upgrade, `ihv` runtime ownership, rollback
  backup, and post-upgrade health

- [apogee-uv-codec-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/apogee-uv-codec-rollout.json):
  credential-free profile assignment, retained-payload decode, hash, and live codec-update
  evidence for the SU-221

- [apogee-uv-runtime-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/apogee-uv-runtime-audit.json):
  credential-free latest ChirpStack/ThingsBoard correlation and the separate InfluxDB token
  probe for the SU-221

- Historical EM300-DI evidence from August 2026. EM300-DI has no IHV deployment. See the
  [historical EM300-DI record](../CHIRPSTACK.md#historical-em300-di-record).
  - [em300-di-profile-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/6cc63578e342d56874e582eacf3ddef120337f04/tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em300-di-profile-rollout.json)
    and `em300-di-profile-before.json`: profile apply, readback and pre-apply rollback profile
  - [em300-di-source-admin-verification.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/6cc63578e342d56874e582eacf3ddef120337f04/tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em300-di-source-admin-verification.json):
    authenticated tenant and application lookup. It proves that the canonical device was
    assigned to Iron Horse and that the live alternate application was absent from the current
    server

- `sensors/chirpstack/milesight/device_profiles/profile_contracts.py`: typed device/profile
  identity, validator contracts shared by isolated Milesight commands

- `sensors/chirpstack/client.py`: one bearer-metadata and bounded-deadline RPC invocation.
  Authenticated application, device, tenant, integration, queue, complete-profile, mutation,
  audit, and event-stream operations share it. It also owns tenant-device traversal for
  recovery, audits, profile management, and fleet backfill discovery

- `sensors/chirpstack/device_management.py`: exact profile discovery, assignment inventory, and
  complete device/profile mutation owner

- `sensors/chirpstack/codec_runner.py`: isolated single-payload and labeled sample-set
  JavaScript decoder execution. The Milesight, Dragino, and TEROS 22 validators share it

- `sensors/chirpstack/milesight/device_profiles/profile_contracts.py`: the Milesight profile
  contract and the reviewed decoder hash verification

- `sensors/chirpstack/milesight/device_profiles/profile_sync.py`: the Milesight decoder and
  uplink-interval target, its read-back checks, and the evidence report over the guarded
  profile change and the exact Milesight contract

- [em500-pp-profile-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-pp-profile-rollout.json)
  and `em500-pp-profile-before.json`: exact isolated Iron Horse assignment, pinned Milesight
  decoder, 600-second cadence, complete decode fixtures and readback evidence, plus the
  pre-apply rollback profile for EM500-PP

- [em500-pp-runtime-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-pp-runtime-audit.json):
  credential-free first post-update three-sink correlation, retained-payload legacy/current
  equivalence, and the evidence-backed no-historical-redecode decision

- `sensors/chirpstack/milesight/device_profiles/sync_em500_pp_profile.py`: EM500-PP identity
  and retained-payload validator bound directly to the shared profile synchronization command

- [apogee-uv-historical-backfill.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/thingsboard/evidence/apogee-uv-historical-backfill.json):
  credential-free 150,210-row write result and complete zero-missing post-apply reread for
  retained SU-221 raw telemetry

- `sensors/thingsboard/apogee_uv/records.py`: pure SU-221 response decoding, duplicate and
  conflict policy, bounded invalid-row evidence, and timestamp-preserving missing-record plans

- `sensors/thingsboard/apogee_uv/replay_sources.py`: exact device discovery, first-retained
  timestamp lookup, bounded dual-key ThingsBoard reads, row-limit protection, and chunk plans

- `sensors/thingsboard/apogee_uv/replay_execution.py`: typed replay settings, batched writes,
  retry accounting, and resumable checkpoint state over direct source plans

- `sensors/thingsboard/apogee_uv/backfill.py`: dry-run-first replay, apply verification, final
  result classification, and report command orchestration

- `sensors/thingsboard/rule_chains/atmos41_telemetry_normalizer.js`: the versioned ATMOS 41
  Gen2 `R0!` decoder used by the scoped ThingsBoard rule-chain branch

- `sensors/thingsboard/rule_chains/atmos41_normalizer_plan.py`: checked-in script and
  fail-closed filter ownership plus consolidated, idempotent filter/transform node and
  connection planning

- `sensors/thingsboard/rule_chains/command.py`: complete authenticated command lifecycle,
  tenant-test JSON output, root readback, dry-run/apply classification, required recovery
  snapshot before mutation, and exact terminal status selection

- `sensors/thingsboard/rule_chains/sync_atmos41_normalizer.py`: ATMOS tenant test input,
  graph-planner selection, and exact operator messages configured through the shared command
  owner

- `sensors/thingsboard/rule_chains/sensor_telemetry_sanitizer.js`: the versioned transform that
  removes documented unavailable-value sentinels before telemetry persistence

- `sensors/thingsboard/rule_chains/sensor_sanitizer_plan.py`: checked-in script ownership,
  idempotent sanitizer-node/connection planning, and guarded obsolete-TEROS route removal

- `sensors/thingsboard/rule_chains/sync_sensor_sanitizer.py`: sanitizer tenant test inputs and
  validation, graph-planner selection, and exact operator messages configured through the
  shared command owner

- `sensors/thingsboard/rainfall/contract.py`: immutable ThingsBoard 4.3 owner for the ATMOS 41
  rolling 24-hour and 10-day rainfall arguments, payloads, and point/state/TBEL capacity
  contracts

- `sensors/thingsboard/rainfall/backfill.py`: direct owner for pure rolling totals,
  missing-only planning, approval hashes, bounded writes, and exact readback verification

- `sensors/thingsboard/rainfall/calculated_field.py`: live capacity/expression preflights,
  idempotent calculated-field reconciliation, evidence output, and CLI composition

- `sensors/dashboard/thingsboard/weather_station/chart_specs.py`: immutable owner for ATMOS
  telemetry series, imperial conversion scripts, and stable chart-axis assignments

- `sensors/dashboard/thingsboard/weather_station/dashboard_widgets.py`: complete ATMOS widget
  construction with private template validation, data-key cloning, axis and legend mutation,
  and ordered interval/rolling rainfall binding. Immutable specifications and live templates
  supply the chart contracts

- `sensors/dashboard/thingsboard/weather_station/dashboard_generation.py`: the
  export-composition owner. It validates the live weather templates, applies the unaggregated
  global time window, and preserves the user-owned layout. It binds that builder directly to
  the shared generated-dashboard command and source/output JSON I/O

- `tmp/tasks/sensors/thingsboard/evidence/thingsboard_inventory.json`: the last redacted live
  auth/dashboard inventory snapshot from the current ThingsBoard tenant

- `tmp/tasks/sensors/thingsboard/evidence/thingsboard_variables.json`: the last redacted live
  widget-key and alias inventory snapshot from the current ThingsBoard tenant

- `tmp/tasks/sensors/thingsboard/evidence/`: live-vs-import comparison snapshots plus
  import/update baselines for the tracked ThingsBoard dashboard exports

- `sensors/dashboard/thingsboard/thingsboard_dashboard_payloads.py`: pure create/update payload
  ownership for repository-controlled fields, shared strict title normalization with
  caller-specific diagnostics, and Weather Station live-layout preservation

- `sensors/dashboard/thingsboard/thingsboard_dashboard_reconciliation.py`: checked-in export
  loading, optional live-definition fetch, payload preparation, authenticated save, and
  returned-ID extraction shared by dashboard mutation commands

- `sensors/dashboard/thingsboard/thingsboard_dashboard_command.py`: shared dashboard-mutation
  config, page-size, live-layout, and output arguments plus HTTP-aware failure mapping,
  operator-line emission, and canonical JSON result writes

- `sensors/thingsboard/thingsboard_datasource_payloads.py`: cloned telemetry data-key,
  canonical optional post-processing state, and datasource retargeting policy for generated
  dashboards

- `sensors/dashboard/thingsboard/thingsboard_widget_shells.py`: deterministic widget IDs,
  cloned widget shells, shared timeseries settings, and detached layout-cell placement

- `sensors/dashboard/thingsboard/thingsboard_import_dashboard.py`: multi-dashboard
  create-or-replace-by-title policy, result payloads, and exact operator lines configured
  through the shared command owner

- `sensors/dashboard/thingsboard/replace_thingsboard_dashboard.py`: rename-by-current-title
  policy and strict preservation of an existing live dashboard ID, configured through the
  shared command owner

- `sensors/thingsboard/thingsboard_auth.py`: credential-mode selection, login, configured
  session construction, and current-user identity validation for ThingsBoard scripts

- `sensors/thingsboard/thingsboard_transport.py`: typed authenticated sessions, generic JSON
  REST dispatch through `http_transport.request_json`, and the repository-owned strict
  object/list response validator shared by authenticated domain clients and device-token
  telemetry sinks

- `sensors/thingsboard/thingsboard_entities.py`: strict flat-or-nested entity-ID normalization
  plus whole-item ID projection shared by device and dashboard consumers

- `sensors/thingsboard/thingsboard_telemetry_snapshot_reads.py`: telemetry-key discovery and
  latest-value normalization used by inventory, GIS, and audit workflows

- `sensors/thingsboard/thingsboard_telemetry_window_reads.py`: shared inclusive windows,
  device-timeseries query construction, authenticated dispatch, and row normalization used by
  replay, audit, PurpleAir, and GDD workflows

- `sensors/thingsboard/thingsboard_telemetry_writes.py`: bounded exponential retry transport
  for authenticated replay, correction, and GDD batch writes. It also writes one device's
  records in batches to the device telemetry path and stops after the first failed batch. The
  two ChirpStack repair reconcilers share its report counter loop

- `sensors/thingsboard/rule_chains/metadata.py`: root-rule-chain discovery plus canonical node
  and missing-connection insertion primitives used by the ATMOS normalizer and telemetry
  sanitizer while each keeps its branch-specific update policy

- `sensors/thingsboard/rule_chains/scripts.py`: typed checked-in normalizer and sanitizer
  script selection/loading plus the shared tenant JavaScript test-engine request and
  object-result validation used by both rule-chain synchronizers

- `sensors/thingsboard/thingsboard_dashboards.py`: direct dashboard endpoint operations for
  summary/definition reads, exact-title lookup, and create/update saves. The ThingsBoard
  inventory commands and the dashboard tools share it

- `sensors/inventory/inventory_command.py`: shared service-configuration arguments, expected
  collection failures, canonical JSON writes, and summary/Markdown output dispatch for InfluxDB
  and ThingsBoard inventory commands

- `sensors/thingsboard/thingsboard_inventory.py`: redacted access/dashboard collection and
  summary policy, composed by the shared command owner without re-exporting client internals

- `sensors/influxdb/management/influxdb_auth.py`: credential loading, token-or-session
  authentication, TLS setup, organization selection, and authenticated request contexts. Its
  `token_request_context` builds a context for one given token with no sign-in, for the
  operator token of the PurpleAir provisioning, the token rotation, and the public API
  provisioner

- `sensors/influxdb/management/influxdb_api.py`: generic object-shaped JSON and empty-response
  InfluxDB API requests through `http_transport`, over the repository strict object validator.
  `resolve_bucket_id` finds one exact bucket with a server-side organization and name filter

- `sensors/influxdb/management/influxdb_flux.py`: allowlisted annotated-CSV Flux-query
  transport plus shared measurement and response-value extraction for operator inventories

- `sensors/influxdb/management/bucket_authorization.py`: dedicated single-bucket authorization
  type that builds the creation request, finds active copies by description, and checks
  contained or exact scope for the PurpleAir, operator-read, and public API token flows

- `sensors/influxdb/management/operator_read_token.py` and `rotate_operator_read_token.py`:
  exact bucket-read authorization policy. They own dry-run-first, rollback-safe local
  credential rotation and canonical artifact/stdout JSON emission. Every rotation call, the
  empty write probe too, uses the TLS context of the run. The shared strict-text owner
  normalizes their decoded URL, organization, bucket, and authorization fields

- [operator-read-token-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/influxdb/evidence/operator-read-token-rollout.json):
  credential-free authorization scope, token-only local installation, fresh-query,
  negative-write, and superseded-token evidence

- `sensors/influxdb/influxdb-oss-v2-api.yml`: the upstream InfluxDB OSS v2 API reference for
  bucket, query, auth, and dashboard endpoints

- `tmp/tasks/sensors/influxdb/evidence/influxdb_inventory.json`: the last redacted live
  bucket/measurement inventory snapshot from the current InfluxDB tenant

- `tmp/tasks/sensors/influxdb/evidence/influxdb_variables.json`: the last redacted live
  measurement/tag-value inventory snapshot from the current InfluxDB tenant

- `sensors/influxdb/VARIABLES`: a live-backed inventory of measurement tag keys and variable
  values for the `ihv` bucket, useful for dashboard filters, aliases, and review work

## Access Checklist

Request access through the current dashboard or platform administrator. Prefer dedicated
service accounts for automation or scripted inspection.

### ThingsBoard

We need:

- the base URL for the ThingsBoard tenant
- a tenant or customer login with dashboard view or edit rights
- permission to export and import dashboards if we will modify JSON definitions
- access to device, asset, and entity aliases used by the live dashboards

If we want a local handoff file, copy
`sensors/dashboard/thingsboard-credentials.secret.yaml.example` to
`_private/credentials/thingsboard-credentials.secret.yaml`, fill in the live values, and keep
the populated `.secret.yaml` file out of git.

ThingsBoard supports two practical auth paths for this repo:

- API key, which the ThingsBoard docs now recommend for REST usage via
  `X-Authorization: ApiKey ...`
- username/password login through `POST /api/auth/login`, which returns JWT access and refresh
  tokens for `X-Authorization: Bearer ...`

Swagger UI does not generate that API key for us. It either reuses our current logged-in UI
session or lets us supply an existing auth value. For this repo, username/password is enough to
bootstrap a JWT for read-only inspection, so an API key is optional unless we want a long-lived
automation credential.

For the current dashboard review pass, the minimum useful ThingsBoard fields are:

- `url`
- either `auth.api_key` or `auth.username` plus `auth.password`
- whether the account can export dashboards
- the dashboard IDs or names we want compared against the checked-in JSON exports

Recommended workflow:

1. Export the live dashboard JSON before editing.
2. Save the export under `sensors/thingsboard/` with a descriptive name.
3. Make changes in the live UI only after the current JSON baseline is captured.
4. Use `sensors/dashboard/thingsboard/thingsboard_import_dashboard.py` to import checked-in
   dashboard exports into the live tenant and capture the returned dashboard IDs.

### InfluxDB

We need:

- the base URL for the InfluxDB OSS v2 instance
- the organization name or ID
- the bucket name or ID that backs the dashboard queries
- a read token for schema and query inspection
- a write-capable token only if we will create checks, tasks, or dashboards in InfluxDB

If we want a local handoff file, copy
`sensors/dashboard/influxdb-credentials.secret.yaml.example` to
`_private/credentials/influxdb-credentials.secret.yaml`, fill in the live values, and keep the
populated `.secret.yaml` file out of git.

If we only have a username and password, the shared request context can try
`POST /api/v2/signin` with HTTP Basic auth. Prefer the dedicated bucket-read token below for
this deployment. Restored InfluxDB organizations can invalidate an older password or session.

After an InfluxDB credential or restored-organization rotation, update both authentication
consumers before treating ingestion as recovered:

1. Run `sensors.influxdb.management.rotate_operator_read_token` first without `--apply`,
   passing the primary owner token only through `INFLUXDB_ADMIN_TOKEN`. Apply mode creates one
   `read` permission scoped to the exact `ihv` bucket. It proves a fresh query and requires the
   server to reject an empty write. It atomically replaces stale session credentials in the
   ignored mode-`0600` file. It then revokes the superseded dedicated authorization. It never
   prints or reports either token.
2. Keep the local probe credential and archive write token independent. The current archive
   worker owns Influx delivery, so do not recreate or update per-application direct
   integrations during an operator-read rotation. The guarded
   `sensors.chirpstack.integrations.sync_influxdb_integration_token` command is retained only
   for a planned direct-integration rollback. Dashboard collectors and recovery commands share
   `sensors.influxdb.write_transport` for InfluxDB token policy, media-type policy, and the
   `/api/v2/write` endpoint shape over the canonical dashboard HTTP transport. A caller can
   pass a TLS context for an endpoint with a private CA. Its `write_bucket_lines` also owns the
   accepted-status policy of the nanosecond bucket writers. Those writers are the
   numeric-history mutation, fleet backfill, and primary-device replay. The PurpleAir collector
   shares only `bucket_write_endpoint`, because it accepts every status below 400.

   Fleet backfill, primary-replica replay, and PurpleAir exact-history verification share
   `sensors.influxdb.query_transport`. That owner supplies token-authenticated JSON-dialect
   Flux policy and streamed CSV decoding over the same canonical request executor.

3. Verify both a successful inventory query and a new device timestamp in InfluxDB. A healthy
   `/health` response proves service availability, not authenticated ingestion.

The live read proxy keeps ordinary `/api/v2/query` traffic standby-first. Newly created
authorizations exist only in primary metadata, so the ignored operator configuration selects
the allowlisted `/primary/api/v2/query` route, which remains token-authenticated and targets
the primary. Arbitrary query paths are rejected by the shared request context.

Keep tokens out of git. Use environment variables, a password manager, or the team secret
store.

The checked-in API spec explains the request and response shapes, but it does not contain the
deployment-specific URL, org, bucket, or token values.

For the current dashboard review pass, the minimum useful fields are:

- `url`
- `org` or `org_id`
- at least one dashboard bucket name
- a read token

Helpful extras if we have them:

- bucket IDs
- measurement names used by the exported dashboards
- retention policy notes
- a write token if we expect dashboard or task changes

## Safe Usage Examples

Use placeholders or environment variables instead of hard-coded secrets:

```bash
export INFLUX_URL='https://influx.example.invalid'
export INFLUX_ORG='replace-with-org'
export INFLUX_BUCKET='replace-with-bucket'
export INFLUX_TOKEN='replace-with-token'

curl --request GET "$INFLUX_URL/api/v2/buckets?org=$INFLUX_ORG" \
  --header "Authorization: Token $INFLUX_TOKEN"

curl --request POST "$INFLUX_URL/api/v2/query?org=$INFLUX_ORG" \
  --header "Authorization: Token $INFLUX_TOKEN" \
  --header 'Content-Type: application/vnd.flux' \
  --header 'Accept: application/csv' \
  --data 'from(bucket: "'"$INFLUX_BUCKET"'" ) |> range(start: -7d) |> limit(n: 10)'
```

For ThingsBoard, sign in through the live UI, confirm we can open the dashboard, and export a
fresh JSON snapshot before changing widgets, datasources, or aliases.

To skip Swagger for the first hop, use `thingsboard_auth.py`. It reads
`_private/credentials/thingsboard-credentials.secret.yaml` and creates an API-key, static-JWT,
or username/password `thingsboard_transport.py` session. The `thingsboard_inventory.py` module
uses that session to confirm the current user through `/api/auth/user`. It normalizes
tenant/customer IDs through `thingsboard_entities.py`. It delegates dashboard reads to
`thingsboard_dashboards.py`.

If we are using the REST API directly, prefer an API key header:

```bash
export TB_URL='https://thingsboard.example.invalid'
export TB_API_KEY='replace-with-api-key'

curl --request GET "$TB_URL/api/auth/user" \
  --header "X-Authorization: ApiKey $TB_API_KEY"
```

If we only have username/password, exchange them for a JWT first:

```bash
export TB_URL='https://thingsboard.example.invalid'

curl --request POST "$TB_URL/api/auth/login" \
  --header 'Content-Type: application/json' \
  --data '{"username":"replace-with-login", "password":"replace-with-password"}'
```

Then take the returned `token` value and use it as:

```text
X-Authorization: Bearer YOUR_JWT_TOKEN
```

If we open Swagger UI after logging into the normal ThingsBoard web UI, it can also reuse that
browser session automatically.

## Current Dashboard Baselines

The baseline source is the checked-in redacted live `Soil Sensors` export at
`sensors/dashboard/thingsboard/soil_sensors_live.json`. It confirms the repeated
`system.line_chart` schema, direct-device datasources, and layout state that ThingsBoard
expects.

That review produced two tracked outputs. The
`sensors/dashboard/thingsboard/device_health.json` export stages a compact operations dashboard
for fleet battery, uplink quality, and device-health telemetry. The
`sensors/dashboard/thingsboard/soil_sensors_by_block.json` export reuses the live
`Soil Sensors` widget schema. It now keeps one graph per block while preserving the current
live dashboard layout.

The tracked/live dashboard currently renders four widgets: `P`, `Ca-Cc`, `B North`, and `F`.
One widget combines `Ca` and `Cc`. The dashboard drops `I` and includes only standard and quad
soil sensors.

The `device_health.json` artifact is generated by
`sensors/dashboard/thingsboard/device_health/generate_dashboard.py`, which reuses one live
ThingsBoard widget schema to emit a compact battery, uplink, and status dashboard from the
checked-in telemetry inventory export. Its two required object inputs, canonical
parent-creating output, and command argument lifecycle reuse
`thingsboard_generated_dashboard_export.run_generated_dashboard_main`. That shared adapter
delegates parsing and JSON I/O to `run_generated_dashboard_cli` and returns the successful zero
status, while the device-health builder retains widget and metric policy.

The two layout-preserving soil generators retain their metric-derived output and optional-path
policy through a typed extension of
`thingsboard_generated_dashboard_export.run_generated_dashboard_main`. Parser construction,
ordered template/inventory/mapping reads, builder dispatch, parent creation, canonical output,
and successful zero status now use the same lifecycle as the device-health and block-GDD
commands. The repository JSON helper remains the validation and formatting owner beneath that
direct generated-dashboard owner. The generator family has no forwarding I/O facade or local
`main` wrapper.

`sensors/dashboard/thingsboard/soil/generate_sensors_by_block_dashboard.py` generates the
`soil_sensors_by_block.json` artifact. It joins the live `Soil Sensors` export
(`sensors/dashboard/thingsboard/soil_sensors_live.json`) to the live telemetry inventory
(`sensors/thingsboard/thingsboard_telemetry_keys.json`). That join gives the generator four
capabilities:

- resolve each source widget back to a canonical ThingsBoard device
- add quad devices from their numbered soil telemetry keys
- merge the configured block groups, currently `Ca` plus `Cc`, into one rendered widget
- preserve the existing checked-in/live layout on regeneration instead of flattening it back to
  the default stacked layout

Internally, six modules split the generation:

- `soil.block_entries` owns the immutable record that each generation stage exchanges,
  template-widget resolution, block grouping, and soil eligibility.
- `soil.block_quad_entries` owns cloning the standard soil datasource and expanding live
  numbered quad telemetry keys.
- `thingsboard_dashboard_helpers.dashboard_layout_source` decodes the existing main layout once
  for both layout-preserving generator families. It decodes widgets, titles, layout cells, the
  reverse title index, and preferred dimensions.
- `soil.block_dashboard_existing` owns only stable group anchors and grid-setting preservation.
- `soil.block_dashboard_widgets` owns deterministic IDs, merged datasources, and configured
  chart payloads.
- `soil.block_dashboard_layout` composes those direct owners into final widget/layout maps.

The shared strict template decoder validates datasource lists once. The CLI generator retains
only export preparation and stage orchestration.

The repo also now tracks three additional exports from
`sensors/dashboard/thingsboard/soil/generate_matric_co2_by_block_slope_dashboard.py`. The
`sensors/dashboard/thingsboard/soil_sensors_by_block_slope.json` export keeps the same
two-column `14x10` block layout pattern as the old mixed block/slope dashboard. It now renders
only soil sensor datasources across eight widgets: `B North / upslope`, `B North / downslope`,
`F / upslope`, `F / downslope`, `Ca-Cc / upslope`, `Ca-Cc / downslope`, `P / upslope`, and
`P / downslope`.

`sensors/dashboard/thingsboard/matric_sensors_by_block.json` reuses the block-grouped layout
pattern from `Soil Sensors by Block`, but emits only matric sensor datasources for the
currently instrumented block set `B North`, `F`, `Ca-Cc`, and `P`.

`sensors/dashboard/thingsboard/co2_by_block.json` reuses that same block-grouped layout and
emits only CO2 sensor datasources for the current block set `B North`, `F`, `Ca-Cc`, and `P`.

The shared typed dashboard layout source reads optional export titles, cells, and widget
dimensions once. `soil.grouped_layout.grouped_layout_positions` then returns the render order
and the grid position of each widget group. Groups keep the cell of the same title in the
existing dashboard. The other groups go below the placed widgets of a reused or synthetic
column. Focused tests cover the layout, shared template payload extraction, and soil widget
grouping. Those tests stay separate from the full metric-dashboard generation contract.

The dashboard-only modules live in `sensors/dashboard/thingsboard/`. They import shared code
from `sensors/thingsboard/`, for example the transport, the datasource payloads, and the block
groups in `thingsboard_block_groups.py`, which the GDD calculations also use. No
`sensors/thingsboard` module imports a dashboard module, and a test keeps that direction.

Those dashboards are now live in the current ThingsBoard tenant as:

- `Soil Sensors by Block` (`0f2c97f0-5981-11f1-8f07-39f8212df08f`) - updated in place to
  preserve the live `14x10` widget layout, remove matric series, remove block `I`, add the quad
  soil sensors, and combine `Ca` + `Cc` into one `Ca-Cc` widget
- `Soil Sensors by Block/Slope` (`0f8cb950-5981-11f1-8f07-39f8212df08f`) - replaced the old
  `Soil, Matric, and CO2 by Block/Slope` dashboard in place, preserving the existing dashboard
  ID and eight block/slope widgets while keeping only soil sensor datasources
- `Matric Sensors by Block` (`809e06b0-59ec-11f1-8f07-39f8212df08f`) - created with grouped
  widgets for `B North`, `F`, and `P`
- `CO2 by Block` (`810be3b0-59ec-11f1-8f07-39f8212df08f`) - created with grouped widgets for
  `B North`, `F`, `Ca-Cc`, and `P`
- `PurpleAir - Iron Horse Vineyards` (`09f51bc0-8f75-11f1-8f07-39f8212df08f`) - public,
  read-only seven-chart view of sensor `286076`, with the PurpleAir device separately assigned
  to the Public customer so anonymous viewers receive telemetry

The live soil-dashboard replacement used the current-title and identity policy in
`sensors/dashboard/thingsboard/replace_thingsboard_dashboard.py`. The renamed dashboard
therefore kept its existing live ID. The new matric and CO2 dashboards used the create policy
in `sensors/dashboard/thingsboard/thingsboard_import_dashboard.py`. Both commands compose the
shared checked-in export save lifecycle and shared mutation-command error/output dispatch.

`sensors/dashboard/thingsboard/thingsboard_export_dashboard.py` then exported all three
dashboards back out. `sensors/dashboard/thingsboard/compare_thingsboard_dashboard_exports.py`
compared them with the checked-in JSON on the repo-controlled dashboard fields. Those fields
are `title`, `name`, `image`, `mobileHide`, `mobileOrder`, `configuration`, and `resources`.

The live tenant already has a matching `Device Health` dashboard
(`2fe6c2e0-562f-11f1-8f07-39f8212df08f`). Exporting it through the REST API showed only
server-assigned metadata differences, not functional dashboard drift.

## Device Block Mapping

`sensors/data/device_block_map.json` is the current normalized join between vineyard block
labels and telemetry-facing device identifiers.

It is generated by `gis/sensor_sheet/generate_device_block_map.py`, which reads
`gis/data/IHV Sensors.csv` for block, label, and slope assignments plus live ThingsBoard device
metadata for canonical `device_name` and `dev_eui` values. Canonical device coordinates now
come from `gis.map_catalog_sensors` via the enriched `PostGIS coords` column in
`gis/data/IHV Sensors.csv`, and the artifact records them as `latitude` / `longitude` fields on
resolved device entries. The artifact exposes:

- `by_device_name` for dashboard builders who already have ThingsBoard or InfluxDB device names
- `by_dev_eui` for joins against LoRaWAN-oriented telemetry or raw device attributes
- `by_block` for grouping widgets or labels by vineyard block when laying out dashboards
- `unresolved` for placeholder GIS rows or devices that are not currently represented in the
  live tenant

This avoids re-parsing the GIS sheet or manually reconciling short EUI suffixes every time a
dashboard needs block-aware grouping. The `RS485-LS-US915` and `WT201-915M` devices sit at
another location. The `EM300-DI` registration has no IHV deployment. The shared
sensor-inventory policy therefore excludes all three by name or immutable DevEUI from the GIS
sheet, this mapping, the device-health dashboard, and the ThingsBoard sync. That exclusion
holds even after a live entity rename. The checked-in mapping, GIS sheet and device-health
dashboard still list `EM300-DI` until their next regeneration.

To add that GIS metadata into ThingsBoard itself, write it as `SERVER_SCOPE` device attributes.

The repo now includes `sensors/thingsboard/sync_thingsboard_device_blocks.py`. It composes
direct live-device inventory, typed planning, and pure preview owners from
`sensors/data/device_block_map.json` and the authenticated device snapshot. It then optionally
delegates the reviewed plan to the direct execution owner. The plan matches live ThingsBoard
devices by canonical `device_name`. It falls back to the immutable DevEUI when an
integration-facing name differs.

Execution deletes stale pre-canonical block/coordinate keys from `SERVER_SCOPE`. It removes
managed keys that the mapping no longer holds. It updates the ThingsBoard device entity label
and description from GIS. It writes these `SERVER_SCOPE` attributes for each matched device:

- `block`
- `slope` (`upslope`/`downslope`. Omitted if unset)
- `fix` (for example, `RTK`. Omitted if unset)
- `latitude` / `longitude` sourced from `gis.map_catalog_sensors`
- `location_source` (`postgresql://gis.map_catalog_sensors`)
- `altitude_asl_m` / `altitude_vertical_datum` (`NAVD88`)

The sync also deletes stale pre-canonical `lat` / `lon` keys before writing the canonical
`latitude` / `longitude` attributes.

The sync updates the actual ThingsBoard device entity label and `additionalInfo.description`,
so the Devices table and `${entityLabel}` widget templates use the GIS metadata directly.

Reconcile the checked-in dashboard map with the PostGIS-enriched sensor sheet before making
location updates:

```bash
python3 -m sensors.inventory.compare_sensor_locations
```

`sensor_location_comparison.py` directly owns name/EUI identity resolution and coordinate-drift
classification. The command module owns only checked-in source loading and human-readable
reporting, and does not forward the comparison API.

Refresh `gis/data/IHV Sensors.csv` with `python3 -m gis.sensor_sheet.enrich`. That command
reads canonical field coordinates and altitude directly from PostGIS.

Recommended workflow:

Run dashboard command modules from the repository root with canonical package entrypoints:
`python3 -m sensors.inventory.<module>` for coordinate tools and
`python3 -m sensors.thingsboard.<module>` for ThingsBoard tools. Direct file execution is not
supported.

1. Preview the write plan first:

```bash
python3 -m sensors.thingsboard.sync_thingsboard_device_blocks
```

2. Confirm the matched and unmatched devices look correct.

3. Apply the updates to the live tenant:

```bash
python3 -m sensors.thingsboard.sync_thingsboard_device_blocks --apply
```

For a reviewed repair affecting only named devices, repeat `--device-name` to keep the live
write narrow:

```bash
python3 -m sensors.thingsboard.sync_thingsboard_device_blocks \
  --device-name SDI-12-LS-US915-2 \
  --device-name SDI-12-LS-US915-3 --apply
```

Under the hood, the script uses the ThingsBoard Attributes API endpoint:

```text
POST /api/plugins/telemetry/DEVICE/{deviceId}/attributes/SERVER_SCOPE
```

The current live verification pass matches 25 devices from the GIS-backed map and leaves 1 live
device untouched (`RAK12027 WisBlock Seismic Sensor`) because it is not in
`sensors/data/device_block_map.json`.

## Gaps To Confirm With Live Access

- Are battery, signal-strength, or device-health metrics collected but not visualized?
- Do the live ThingsBoard dashboards match the exported JSON snapshots in this repo?
- Are there thresholds, alarms, or notification flows that should be surfaced in future
  dashboard work?

Treat this README as the access and discovery runbook for the next dashboard pass.

## Live InfluxDB Findings

The live InfluxDB reviews on 2026-05-22 and 2026-06-13 confirmed the following historical
identity:

- base URL: `https://nrp-thingsboard-influxdb.nrp-nautilus.io`
- organization: `Iron Horse Vineyards`
- org ID: `ca58d1c1f7b18b27`
- auth bootstrap: username/password can create a short-lived session cookie through
  `POST /api/v2/signin`

After the 2026-07-31 service recovery, `/health` returns HTTP 200 and `/ping` returns 204. An
authenticated browser session on 2026-07-31 confirmed that the current `Iron Horse Vineyards`
organization ID is `af6e77dd17a07794`, and that its `ihv`, `ihv-lsn50`, `_monitoring`, and
`_tasks` buckets remained available then. The previous `ca58d1c1f7b18b27` ID authenticated but
returned an empty bucket inventory. On 2026-08-09 the in-cluster owner authorization queried
the current `ihv` bucket and exactly reread a uniquely tagged write-token verification point.

The 2026-07-31 browser probe read the ATMOS raw series as `device_frmpayload_data_data_sum`
with field `value`, tagged as `SDI-12-LS-US915-3` / `a8404166ab5c5efb`. Its latest row then was
`2026-07-31T16:07:43.804Z`, while ThingsBoard has both raw and decoded precipitation rows
through `2026-07-31T22:43:40.172Z`. That window holds 782 ATMOS observations after the InfluxDB
cutoff in that probe. All 11 ChirpStack applications currently expose one shared InfluxDB v2
contract targeting the `ihv` bucket. The replacement write token was preflighted, installed,
and reread across all 11 applications with HTTP 204. ATMOS frame 76680 produced a fresh raw
InfluxDB row at `2026-08-09T15:42:38.38351118Z` and the same ThingsBoard value and counter 18
ms later.

The bounded gap contained 10,486 ATMOS raw packets retained only in ThingsBoard between frames
66094 and 76680, plus one counter-only packet. All 4,668 paired pre-upgrade frames had exact
millisecond timestamp parity. The 140 paired post-upgrade frames had non-constant sink timing,
so the backfill applied no synthetic delta and used each retained ThingsBoard timestamp
unchanged. On 2026-08-11 it restored 52,430 canonical payload points: 10,486 rows each for raw
`data_sum`, `BatV`, `EXTI_Trigger`, `Node_type`, and `Payver`. In-cluster readback verified
exact counts, timestamp sets, values, and tags. `device_uplink` remains intentionally absent
because ThingsBoard did not retain its canonical per-packet frequency tag. The counter-only
frame has no surviving payload measurement. See
[atmos41-influx-auth-gap.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/atmos41-influx-auth-gap.json)
and
[atmos41-influx-payload-backfill.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/atmos41-influx-payload-backfill.json).
The dependency-free `sensors.replay.atmos41.payload_plan` owns the exact source-window,
timestamp-parity, line-rendering, exclusion, and report contracts. The ChirpStack command owns
only live service discovery, guarded writes, report persistence, and CLI diagnostics.

The default public sensor notebook uses only the sanitized anonymous API. It returns time,
stable sensor aliases, approved measurement names, and numeric values. Add
`include_metadata=True` to its `load_public_readings` call to export eleven approved device
identity, description and location fields. The HTTP API uses `include_metadata=true`. Metadata
lookup applies across all inventory devices and supported measurements. Missing inventory
values, unmatched devices and PurpleAir metadata remain null.

The former shared raw notebook token is inactive, and `/public/api/v2/query` is blocked. The
separate authenticated exploration and raw export notebooks require a personal read token. The
authenticated `/primary/api/v2/query` route queries the primary. Ordinary `/api/v2/query` keeps
its standby-first behavior. See the
[sensor notebook guide](../../notebooks/sensor-notebooks/README.md) for selectors and setup.

The two InfluxDB Pods stay online because the primary continuously accepts sensor writes and
the standby is the first target for normal authenticated reads. Their periodic heavy work is
already separated into the `influxdb-backup`, `influxdb-standby-reconcile`,
`influxdb-metadata-snapshot`, `influxdb-restore-drill`, and `influxdb-watchdog` Jobs. The
maintained resource patches request one CPU and 2 GiB of memory per Pod. The primary memory
limit is 2400 MiB. The standby keeps equal requests and limits for Guaranteed QoS. Query memory
and compaction concurrency are bounded, and the bridge reads through the standby-first proxy.
The watchdog runs at minutes 7 and 37, after the quarter-hour metadata snapshot has finished
writing its `OK` marker. Run `sensors/influxdb/reconcile_influxdb_resources.sh` to retain that
contract. The hourly standby reconcile allows three fresh-pod retries so one transient Influx
API error or node-local startup failure does not create a terminally failed run.

The [InfluxDB runtime directory](../influxdb/runtime/README.md) owns the recovered bridge,
metadata snapshot, restore drill, standby reconciliation, and watchdog programs. Their
manifests use immutable images with installed dependencies and no source ConfigMap mounts.

Run `make thingsboard-influxdb-monitoring-reconcile` to install the central Prometheus scrape
and alert contract. It warns at 70% memory, becomes critical at 85%, detects OOM kills,
evictions, and restarts, and monitors Influx query HTTP 5xx responses plus persistent
compaction queues. Its two email notification owners retain UUID-keyed prepared and
SMTP-accepted delivery records in the authenticated PostgreSQL event archive. See
`k8s/monitoring/README.md` for thresholds, audit queries, and live verification.

The 2026-08-11 replica repair removed the Dragino float/string split rather than preserving it.
SE01-LS and SE0X-LS now emit numeric fixed-point sensor values. Those values match ThingsBoard
numeric storage and canonical Influx floats. After a verified backup, the repair rebuilt
14,212,738 affected historical soil points on primary and standby with identical counts and
float types.

The fleet recovery replayed 895,613 ThingsBoard-retained payload points. It then replayed
859,576 exact primary Influx device fields to restore uplink RF/status rows that ThingsBoard
does not retain. The affected window now has exact 859,576-point parity across 72 series.
Replication has zero pending bytes on the direct standby URL and the temporary normalization
proxy is gone. A live 49-key payload audit found zero ThingsBoard/Influx type mismatches.

Three reports hold the evidence:

- [dragino-numeric-influx-rebuild.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/dragino-numeric-influx-rebuild.json)
- [thingsboard-fleet-influx-backfill.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/thingsboard-fleet-influx-backfill.json)
- [influx-device-replica-replay.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/influx-device-replica-replay.json)

Fleet recovery splits across direct owners:

- `sensors/thingsboard/ts_kv.py` owns the typed ThingsBoard value columns, their row decode,
  and the key-ID lookups.
- `sensors/replay/fleet/packets.py` owns source-packet projection over that decode.
- `sensors/replay/fleet/planning.py` owns safe frame-counter correlation and missing-point
  selection.
- `common.values.time_helpers` owns direct shared RFC 3339 and Unix-millisecond rendering.
- `sensors/reconciliation/sensor_store/payload_reads.py` shares frame conversion and payload
  grouping across both stores. Readers retain their key mappings; only ThingsBoard skips null
  encoded values.
- `payload_scalars.py` owns shared repair-safe scalar semantics, including scalar admission for
  sensor-store parity projection. The projection retains null skipping and key-conflict checks.
- `sensors/replay/fleet/execution.py` owns matched-source composition inside its
  open-connection plan. Source reads, typed packet projection, and missing-point policy share
  that context.
- `sensors/replay/fleet/serialization.py` owns canonical Influx rendering.

Packet and line-protocol owners share finite exact-integer normalization from
`common.values.numeric_values`. They retain ThingsBoard storage and diagnostic policy. Fleet
query, report, and Dragino artifact owners select their exact precision directly. They use no
fleet-local timestamp facade.

`sensors/replay/fleet/sources.py` projects the shared ChirpStack tenant-device traversal into
recovery targets. It retains ThingsBoard source reads and identity matching. Its ChirpStack
import remains discovery-local, so the database-only helpers stay available in the slim
sensor-reconciliation image. Primary-device line-protocol replay uses the same shared parser to
retain full nanosecond identity without a second regex contract.

Primitive Influx transport stays in `sensors/replay/fleet/influx.py`.
`sensors/replay/fleet/reconciliation.py` shares ordinary and selected-device read selection
across frame-time and payload-presence reads. It owns exact post-write identity comparison.
`sensors/replay/fleet/execution.py` retains ThingsBoard orchestration and guarded writes, with
private source planning and credential-free reports bound to its typed execution plan. It
closes ThingsBoard before Influx writes. Focused tests keep pure packet, source, time, point,
and line policy separate from effectful execution, replay admission, and direct-owner source
guards.

### In-cluster sensor-store reconciliation

The manual reconciliation Job names its image by digest. Keep its apply flag false for an
audit.

```bash
kubectl -n ihv-cenic create --dry-run=server \
  -f sensors/reconciliation/k8s/sensor-store-reconciliation.job.yaml
```

Production parity scans and repairs have one executable owner:
`sensors.reconciliation.sensor_store_reconciliation_job`, deployed with
`sensors/reconciliation/k8s/sensor-store-reconciliation.job.yaml`. The underlying comparison
modules are import-only libraries and cannot be launched as workstation CLIs. The Job uses
cluster DNS, non-root/read-only filesystem controls, and read-only database transactions. An
apply also requires an approved report SHA-256. ThingsBoard writes require the separately
mounted API Secret. PostgreSQL payload additions instead require an explicit device and key
plus the exact live candidate-plan SHA-256 and value count. The
`sensors.reconciliation.sensor_store.sources` module owns the ThingsBoard source lookup every
reconciler starts from. Its `ThingsBoardSourceIndex` resolves a parity device by DevEUI first
and by name second. The `f_cnt` key that the frame reads join on comes from
`sensors.thingsboard.ts_kv.frame_counter_key_id`. No reconciler builds its own device index.
`sensors.reconciliation.sensor_store.frame_identity` owns ordered frame records,
counter-reset-aware nearest matching, timestamp tolerance, and frame report projection for
parity, classification, and both repair directions.
`sensors.reconciliation.sensor_store.payload_reads` owns ThingsBoard/PostgreSQL payload reads
and cross-store key aliases. `sensors.reconciliation.sensor_store.payload_queries` owns shared
canonical-value expressions, multiset digest SQL, and source-specific query filters.
`sensors.reconciliation.sensor_store.parity` retains frame reads and audit assembly.
`sensors.reconciliation.sensor_store.payload_classification` owns packet-pair value
classification, redacted samples, and repair decisions.
`classify_sensor_store_payload_mismatches` retains live source discovery, reads, parity-drift
rejection, and report assembly. `sensors.reconciliation.thingsboard_repair.plan` owns pure
repair records, selected report scope, missing/equal/conflict classification, value-bound
hashing, and redacted samples. `sensors.reconciliation.thingsboard_repair.reads` owns bounded
SQL, exact packet readback, cursor lifetime, and scalar validation.
`sensors.reconciliation.thingsboard_repair.writes` owns transactional no-overwrite writes.
`reconcile_thingsboard_payload_fields` coordinates readers, planning, approval checks, writes,
and post-write re-planning. `postgres_payload_repair_plan` owns count-based authoritative-key
selection and matched scalar additions in the reverse direction for frames already selected as
missing the target key. Existing keys are excluded by the frame query. Each query carries one
selected scalar directly to the planner, which adds the telemetry key when it builds output
records. `reconcile_postgres_payload_fields` retains source reads, batched ThingsBoard writes,
and retry policy. Neither reconciler re-exports its planning surface.
`reconcile_thingsboard_only_frames` keeps its two drift guards named and separately tested:
`reported_frame_identities` rejects malformed or duplicate parity entries, and
`recovered_packets` refuses to plan when the recovered identities no longer match the frozen
report. It reads packet key IDs through `ts_kv.packet_key_ids` and takes its Influx destination
as one `InfluxWriteTarget`.

The default `payload-mismatch-classification` action rechecks every mismatch from the frozen
parity report against complete packet pairs. Value lookup is keyed by both timestamp and frame
counter so distinct uplinks collapsed into the same millisecond cannot reuse one another
payload. Runtime reports contain only canonical-value fingerprints, lengths, and
multiplicities. The live owner imports that pure policy directly without re-exporting it, and
reports contain neither source values nor credentials. The normalized live 2026-08-22 evidence
omits even those samples and is retained at
[sensor-store-payload-mismatch-classification.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/sensor-store-payload-mismatch-classification.json).

Apply `sensors/reconciliation/k8s/reconciliation-rbac.yaml`, then run the bounded
`sync-thingsboard-postgres-secret.job.yaml` credential copy before submitting the Job. Build
the image with `FIELD_CAPTURE_COMPONENT=sensor-reconciliation` through
`k8s/images/build_runtime_image_in_k8s.sh`. The build stages only the files in
[reconciliation-sources.list](../reconciliation/k8s/reconciliation-sources.list): the modules
that the Job and `ingestion.sensors.backfill_influx` import, and the parity report. The Mac may
package uncommitted source for submission, but Kaniko builds and publishes on a Kubernetes
node. Do not restore the deleted local CLI, database port-forward, credential-copy helper, or
persistent tunnel workflow.

The 2026-08-22 dry run completed in `ihv-cenic` on immutable digest
`sha256:4183afc1114b6f519fc492f3ac37e4d60b4c9300b1358130c64726d2a1b61f1c`. It evaluated 10
devices, planned and wrote zero values, and skipped the two nested `data_messages` objects as
non-scalars. The older payload digests therefore do not prove an exact-timestamp scalar gap
that this repair can safely fill.

The subsequent classifier on immutable digest
`sha256:ed8d944a375b45a90c8d7470fb8b58ff6287117d7e104ab1b769998d0d218a8f` classified all 31
reported mismatches across 11 devices without writing either store. Eleven mismatch groups now
resolve exactly. Fifteen contain 120,225 ThingsBoard-only scalar values on matched packets.
Three contain 67 conflicting matched-frame values. Two contain 43 PostgreSQL-only nested
`data_messages` objects with no scalar ThingsBoard target. There are still zero PostgreSQL-only
scalar candidates for a ThingsBoard write.

The reviewed UV-A slice then selected only `SDI-12-LS-US915-6` and `data_uv_a_irradiance_w_m2`.
A read-only plan found 120,211 missing PostgreSQL fields, 31,162 already-equal values, and zero
conflicts. The apply locked both the frozen parity-report hash and the exact typed plan hash.
It added all 120,211 fields in one transaction without overwriting an existing object key. It
immediately replanned to zero candidates with all 151,373 values equal.

An independent read-only classifier confirmed the UV-A mismatch resolved on immutable image
digest `sha256:b1a40d97548c037bc2a206698d9d941202dbc3ec4d31228273a90cb40461a190`. The apply
intentionally left three groups unchanged. Those are the 14 small SE01/SE0X scalar gaps, the 67
existing value conflicts, and the 43 PostgreSQL-only nested objects.
`tmp/tasks/sensors/chirpstack/evidence/sensor-store-uv-a-postgres-repair-*.json` retains the
credential-free plan, apply, and verification evidence.

The Dragino rebuild command keeps read-only and destructive responsibilities separate. Six
modules split it:

- `sensors/replay/dragino_numeric/schema.py` owns the numeric field names shared by source
  selection, packet planning, and fleet serialization.
- `sensors/replay/dragino_numeric/planning.py` owns numeric value validation and timestamp
  policy.
- `sensors/replay/dragino_numeric/sources.py` owns bounded ThingsBoard cursors.
- `sensors/replay/dragino_numeric/artifact.py` owns per-target database lifecycles, concurrent
  gzip-member construction, deterministic joining, and partial-file cleanup. One typed source
  plan binds target order, matches, key IDs, inclusive bounds, and frame timestamps across
  every worker. The independent connection factory stays outside that credential-free plan.
- `sensors/replay/dragino_numeric/materialization.py` discovers the eight exact sources and
  collects canonical frame timestamps. It hashes and reports the assembled artifact without
  mutation.
- `sensors/replay/dragino_numeric/mutation.py` admits apply or replay only after it verifies
  the persisted report state and artifact digest. It then owns the primary/standby delete and
  primary write ordering.

The shared Influx mutation transport executes both authenticated POST shapes.

The production watchdog now checks ingest freshness only for the canonical `ihv` bucket. The
dormant `ihv-lsn50` recovery bucket is not targeted by any current ChirpStack integration and
had been causing false failed Jobs. A post-repair run passed all eight primary, standby,
replication, snapshot, and ingest checks. Both read-proxy replicas were also ready with zero
restarts after replacing the pod OOM-killed during the bulk reconciliation.

The fleet-wide 2026-08-04 correlation found all 25 then-active project LoRaWAN devices current
in both ChirpStack and ThingsBoard, with corresponding latest timestamps under one second
apart. The seismic device has never joined. EM300-DI has no IHV deployment and is not part of
this fleet result. The
[sensor-delivery-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/sensor-delivery-audit.json)
report keeps the fleet evidence.

The following EM300-DI notes are historical and date from August 2026. The
[historical EM300-DI record](../CHIRPSTACK.md#historical-em300-di-record) owns its current
status. The 2026-08-09 refresh found a frame-counter reset and decoded ThingsBoard uplinks
through `2026-08-09T17:14:51.873Z` at a ten-minute cadence. The ThingsBoard device kept
application `2f81b6fd-c77d-433b-b33f-27abbd28effc`. The configured tenant exposed EM300-DI
under `384349c9-7ae9-4520-90d6-8332c7fe0dd9`, last seen in 2025. The audit therefore reported
`alternate-chirpstack-source-requires-reconciliation` rather than clearing delivery.

Its configured profile, OTAA keys, unique ThingsBoard token, empty queue, all three application
integrations, and HTTP-204 Influx token probe were healthy. Active traffic bypassed them. The
isolated Iron Horse profile used the pinned Milesight decoder and declared the observed
600-second interval instead of 3,600 seconds. The audit report is
[em300-di-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/6cc63578e342d56874e582eacf3ddef120337f04/tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em300-di-audit.json).

Authenticated global-admin readback found one ChirpStack tenant, resolved the canonical DevEUI
only to Iron Horse, and returned `Object does not exist` for the live ThingsBoard application
UUID. The device was not unassigned on the current server. A second ChirpStack route owned the
active session. That proof is in
[em300-di-source-admin-verification.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/6cc63578e342d56874e582eacf3ddef120337f04/tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em300-di-source-admin-verification.json).

On December 4, 2026, the repository removed the EM300-DI synchronizer and audit. Git history
keeps them. Do not schedule profile, delivery or reconciliation work for this device.

The Apogee SU-221 audit targets `SDI-12-LS-US915-6` / `a8404117585fd05d`. Its isolated profile
now preserves the raw SDI-12 response and emits `uv_a_irradiance_w_m2`. The sink keys are
`data_uv_a_irradiance_w_m2` in ThingsBoard and `device_frmpayload_data_uv_a_irradiance_w_m2` in
InfluxDB. The deployed codec correction is complete and retained in
`tmp/tasks/sensors/chirpstack/evidence/apogee-uv-codec-rollout.json`. The direct
`sensors.chirpstack.retained_uplinks` owner selects the retained ChirpStack uplink for this
audit and the EM500 DR2 extension audit, while `sensors.chirpstack.apogee_uv_runtime_sources`
reads the latest ThingsBoard keys and configured InfluxDB token-probe status.
`sensors.chirpstack.audit_apogee_uv` owns pure cross-sink correlation, credential-free report
assembly, and the CLI.

The missing-only `sensors.thingsboard.apogee_uv.backfill` command replayed all 150,210
decodable raw rows that lacked the canonical key. It proved zero remained missing. ThingsBoard
has no earlier source. The current device appeared 47.834 seconds before its first packet on
2026-05-28.

The repaired integration has fresh exact-value/frame-counter correlations for EM500-CO2 unit 6,
ATMOS 41, and Apogee UV in
[influxdb-live-recovery.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/influxdb-live-recovery.json).
This result excludes EM300-DI, which has no IHV deployment. In August 2026 its active uplinks
bypassed the configured application. The project accepted that route split and plans no
reconciliation. Removal of its live registration and integrations needs our approval.

The earlier authorized least-privilege token-creation attempt failed safely: the operator
session can resolve the `ihv` bucket and list the authorization surface, but creation returns
HTTP 401. No token was issued and no ChirpStack application changed. An operator token or a
user session with `write-authorizations` and `write-user` is required to create the requested
bucket-write-only token. A separately supplied replacement was installed successfully on
2026-08-09.

### Buckets And Retention

- `_monitoring`: 7-day retention, currently showing the `write_errors` measurement
- `_tasks`: 3-day retention, no measurements returned in the current probe window
- `ihv`: no retention expiry, primary dashboard data bucket

### Confirmed Measurement Coverage

The June 13, 2026 probe used the repo InfluxDB credentials file, authenticated through the
session-cookie bootstrap path, and queried the previous seven days of the `ihv` bucket.

The exported ThingsBoard dashboards align with live `ihv` measurements for:

- soil moisture: `device_frmpayload_data_water_SOIL` and `..._SOIL1` through `..._SOIL4`
- soil temperature: `device_frmpayload_data_temp_SOIL` and `..._SOIL1` through `..._SOIL4`
- soil conductivity: `device_frmpayload_data_conduct_SOIL` and `..._SOIL1` through `..._SOIL4`
- air and ambient telemetry: `device_frmpayload_data_co2`, `device_frmpayload_data_humidity`,
  `device_frmpayload_data_temperature`, and `device_frmpayload_data_pressure`

### Metrics Not Obviously Surfaced In Current Exports

The live `ihv` bucket also exposes metrics that do not appear to be primary widgets in the
current exports:

- battery and power: `device_frmpayload_data_BAT`, `device_frmpayload_data_BatV`,
  `device_frmpayload_data_battery`, `device_status_battery_level`
- uplink quality: `device_status_margin`, `device_uplink` with `rssi`, `snr`, and `f_cnt`
- device and payload metadata: firmware, hardware, payload version, node type, sensor model,
  error/status, and message-level decoded payload fields

These metrics now back `sensors/dashboard/thingsboard/device_health.json`, a new
operations-focused dashboard export with fleet-wide charts for battery level, raw battery
telemetry, battery voltage, RSSI, SNR, link margin, frame counter, and device status.

### Confirmed Dashboard Variable Keys

The current `ihv` bucket exposes stable tag-based variable dimensions that are useful for
dashboard filters and aliasing:

- `application_name`
- `dev_eui`
- `device_name`
- `f_port`
- `device_uplink` also adds `dr` and `frequency`

The full live-backed measurement-by-measurement value inventory is tracked in
`sensors/influxdb/VARIABLES`.

The June 13, 2026 variable probe returned 25 live `dev_eui` tag values. The dashboard bridge
now maps all 25 telemetry identities to coordinate-bearing sensor references. EUI
`a8404117585fd05d` appears in InfluxDB as `SDI-12-LS-US915-6` and is represented canonically as
`Apogee SU-221 UV`, co-mounted with ATMOS 41 in block `I`.

### ThingsBoard Probe Artifacts

The last redacted live inventory reports are stored at
`tmp/tasks/sensors/influxdb/evidence/influxdb_inventory.json` and
`tmp/tasks/sensors/influxdb/evidence/influxdb_variables.json`. The human-readable variable
inventory checked into this repo is `sensors/influxdb/VARIABLES`, refreshed by
`sensors/influxdb/management/influxdb_variables.py`. That complete owner collects live
measurements and non-system tag inventories. A private schema window binds authenticated
context, bucket, and range once, with key/value query choice derived from the requested tag.
The real `influxdb_variable_markdown` adapter retains report rendering. Common JSON/Markdown
output and the handled-failure lifecycle are shared with the ThingsBoard variable probe through
`sensors.inventory.inventory_command`. Likewise,
`sensors/influxdb/management/influxdb_inventory.py` composes `influxdb_bucket_inventory` for
live bucket, measurement, and field collection with `influxdb_inventory_summary` for console
output, then uses the same command owner for configuration parsing, expected failures, and
optional canonical JSON output.

### ChirpStack Outage Recovery

The May 7–19 and June 24–July 8, 2026 ThingsBoard gaps cannot be reconstructed from frame
counter jumps alone. A skipped `f_cnt` can mean an uplink was lost before integration, while a
backwards transition can also be a device reset. Neither contains the original payload or
observation timestamp needed for a timestamp-preserving backfill.

The 2026-07-31 tenant API recheck authenticated successfully and confirmed that all 11
applications still use InfluxDB v2, ThingsBoard, and `MQTT_GLOBAL` integrations. The exposed
ChirpStack frame/event methods are live streams whose request messages contain only a device
EUI. There is no historical event, payload, start-time, or end-time field. The recovered
InfluxDB endpoint now accepts the replacement ChirpStack integration token and fresh writes are
proven. This credential repair does not expose historical frame retention. The tenant
integration API also does not expose the global broker address or retained archive.

The 2026-08-03 device-capability audit found no late-delivered historical packet in ThingsBoard
after either outage: no Dragino FPort 3 / `DATALOG`, Milesight `history`, or SenseCAP offline
`0x7f` record. The original unconfirmed Milesight query had only gateway-transmission evidence.
A confirmed repeat then proved device receipt and returned the documented point no-data reply.
The same confirmed proof then covered all nine active EM500 devices. Each exact known point
returned `fc6b02`. Each hard-limited 20-minute tolerance window returned `fc6c02`, with matched
device ACKs and empty queues.

Some hardware has a conditional device-storage path that the earlier server-retention audit did
not cover. Milesight EM500 history queries are now decoded by the guarded repository workflow.
Confirmed downlinks enabled synchronized datalog and `PNACKMD=1` on firmware-capable SDI-12
units 4-6 and all four SE01 units. Status responses and the resulting confirmed uplinks give
behavioral verification. Their deployed FPort 3 codecs must still preserve embedded timestamps
before replay is safe. SDI-12 units 1-3 are below the documented datalog firmware minimum, and
the SE0X guide has no datalog contract. The SenseCAP guide offline `0x7f` examples are
S2107-specific. Its S2103 section and downlink list carry no storage control/readback contract.
See [CHIRPSTACK.md](../CHIRPSTACK.md) for the live fleet matrix, safe commands, and firmware
results.

On 2026-08-04, confirmed commands enabled Data Storage, Data Retransmission, and Rejoin Mode on
all nine active EM500 devices. Every device returned the exact feature response and ended with
an empty queue. Unit 5 also moved to a cloned default-ADR profile with a registered
v4.19-default-equivalent algorithm and explicit DR2 ceiling. Its completed matched 24-hour
frame-counter loss improved from 25/147 (17.01%) at DR3 to 13/149 (8.72%) at DR2. RSSI stayed
at -111 dBm, so this is link-budget improvement rather than a better physical path.

On 2026-08-05, the guarded workflow reconciled that profile with the current shared measurement
map, then assigned it only to units 6 and 8 after a clean dry run. Unit 8 frame 4038
established its correlated ThingsBoard DR2 boundary at `2026-08-05T18:50:06.070Z`. Unit 6 frame
4038 did the same at `2026-08-05T18:52:39.112Z`. Both independent 24-hour windows are complete:
unit 6 improved from 14.19% loss at DR3 to 10.49% at DR2, and unit 8 improved from 16.89% to
14.08%. Every Milesight queue is empty. A nearer or better-sited second gateway remains the
strongest physical fix. The server was upgraded from ChirpStack 4.13.0 to 4.19.0 and the live
Docker Desktop runtime was migrated from `johngraham` to admin account `ihv`, with an
`ihv`-owned rollback bundle and automatic login/start configured on the backup Mac. A confirmed
status read reached all eight EM500-CO2 devices but returned measurements only, so their
manual/automatic CO2 calibration configuration is not readable OTA. The physical ToolBox NFC
follow-up identified all eight units and found one common configuration: CO2 and barometric
pressure compensation enabled, with automatic-background and numerical calibration disabled. No
calibration action or write was applied. The retained ThingsBoard record itself is structurally
intact: 181,113 observations across the eight devices have exact
CO2/pressure/temperature/humidity timestamp parity with no partial or duplicate bundles.
Current storage and retransmission echoes are enabled, and a bounded recent device-history
readback matched retained values on all eight. This does not fill the known sitewide or
per-device RF gaps, nor prove that storage existed before it was enabled.

The current 72-hour fleet RF artifact covers all 27 registered devices: 13 healthy, five
marginal, eight weak, and one inactive. The sole Kona gateway is online and received traffic on
all eight US915 uplink frequencies with no dead-channel or fleet-wide interference signature.
Every assigned device profile has an ADR algorithm, but actual radio output power is not
reported by LoRaWAN uplinks or ThingsBoard. Exact power verification still requires physical
ToolBox or RF measurement. See
[lorawan-fleet-rf-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/lorawan-fleet-rf-audit.json).

Do not synthesize missing telemetry from counter gaps. For an old observation, use either a
timestamp-bearing stored device record or an operator export from ChirpStack PostgreSQL/Redis
frame-log retention or the original MQTT/HTTP integration archive. Preserve original uplink
timestamps and raw payloads before replaying through the same decoder.

## Live ThingsBoard Findings

The initial live ThingsBoard review on 2026-05-22 established the access contract below. The
dashboard inventory was refreshed on 2026-08-17:

- normalized base URL: `http://thingsboard.nrp-nautilus.io:8080`
- auth bootstrap: username/password login through `POST /api/auth/login` returns a JWT that is
  sufficient for REST inspection
- current authority: `TENANT_ADMIN`
- live dashboard count: 15

### Live Dashboards

- `PurpleAir - Iron Horse Vineyards`
- `Soil Sensors by Block`
- `Soil Sensors by Block/Slope`
- `Water Sensors`
- `Office CO2 Sensors`
- `Device Health`
- `Block Growing Degree Days`
- `SE0X Soil Sensors`
- `Sensors Map`
- `Growing Degree Days`
- `Matric Sensors by Block`
- `CO2 by Block`
- `Weather Station`
- `Milesight CO2 Sensors`
- `Soil Sensors`

### Confirmed Dashboard Variables And Aliases

The live ThingsBoard dashboard definitions currently expose:

- two explicit entity aliases on `Sensors Map`: `SE01-LS-1` and `SE01-LS-2`
- shared timeseries widget keys for soil, weather, CO2, and power telemetry, including
  `data_water_SOIL*`, `data_temp_SOIL*`, `data_conduct_SOIL*`, `data_co2`, `data_humidity`,
  `data_pressure`, `data_temperature`, `data_BatV`, and weather keys such as `Precipitation`,
  `Solar`, `windDirection`, and `windSpeed`
- map attribute keys `latitude`, `longitude`, and the currently misspelled live key `longitute`
- cross-dashboard links from `Sensors Map` into `Water Sensors`, `Office CO2 Sensors`,
  `SE0X Soil Sensors`, `Weather Station`, `Milesight CO2 Sensors`, and `Soil Sensors`

The full live-backed inventory is tracked in `sensors/thingsboard/VARIABLES`, refreshed by
`sensors/thingsboard/thingsboard_variables.py`. That complete owner keeps dashboard redaction
and fleet-wide alias/data-key aggregation private. The collected payload goes to
`thingsboard_variable_markdown.py` for review output. `thingsboard_variable_traversal.py`
collects data keys, alias IDs, widget titles, and navigation targets in one configuration walk.
It retains data-key bucket policy and shares sorted unique string handling with the inventory
owner through `common.values.text_values`. Raw alias IDs retain empty strings until private
redaction resolves their names. The InfluxDB and ThingsBoard variable probes share only their
output arguments, expected-failure handling, canonical JSON, and Markdown destination behavior
through `sensors.inventory.inventory_command`. Their direct collection and rendering owners
remain separate from authenticated client and transport behavior.

### Root Rule-Chain Health

The canonical telemetry route is `Message Type Switch` → `Documented sensor sentinel sanitizer`
→ `Save Timeseries`. The direct sanitizer rule-chain owner plans that branch and guarded
removal of the obsolete post-save `TEROS-22` child route. The shared reconciliation owner owns
authenticated readback and snapshot-protected apply. The shared command owner supplies common
credentials/snapshot/apply arguments, authentication, test-result JSON, and status dispatch,
while the synchronizer retains sanitizer test validation, planner selection, and exact
messages. The retired child inspected a stale `temperature` key, received every device
telemetry after it had already been saved, and omitted the JavaScript transform return
envelope, causing one rule-engine failure per message without contributing current telemetry.

Preview or apply the idempotent repair from the repository root:

```bash
PYTHONPATH=. .venv/bin/python -m sensors.thingsboard.rule_chains.sync_sensor_sanitizer
PYTHONPATH=. .venv/bin/python -m sensors.thingsboard.rule_chains.sync_sensor_sanitizer \
  --apply --snapshot tmp/thingsboard-root-rule-chain-before-sanitizer.json
```

The apply path refuses an unexpected `TEROS-22` node type or inbound route and always requires
the complete pre-change root metadata snapshot.

### Native Time-Window Date Format

Dashboard JSON can configure whether the shared toolbar time window is visible, but the native
picker input order is compiled into the ThingsBoard frontend. For v4.2.1, apply the tracked
patch from the root of a matching ThingsBoard source checkout:

```bash
git apply /path/to/ihv/sensors/thingsboard/patches/thingsboard-v4.2.1-us-date-format.patch
```

The patch changes the shared Material date locale from `en-GB` to `en-US` and renders the
native fixed-window toolbar label as `MM/dd/yyyy HH:mm:ss`. It does not add dashboard widgets,
hide the standard toolbar control, or alter stored timestamps. Build and deploy the patched
`ui-ngx` frontend through the owner of the `nrp-thingsboard` workload, then verify a dashboard
History → Range fields and its closed fixed-range label in the browser.

### ATMOS 41 Weather Station Contract

The `Weather Station` dashboard is bound to `SDI-12-LS-US915-3` (`a8404166ab5c5efb`), the ATMOS
41 device at block `I`. Its rule-chain normalizer parses the Dragino `data_data_sum` raw `R0!`
response into `Solar`, `Precipitation`, `atmos41Precipitation`, `Strikes`, `StrikeDistance`,
`windSpeed`, `windDirection`, `gustWindSpeed`, `airTemperature`, `vaporPressure`,
`atmosphericPressure`, `relativeHumidity`, `relativeHumidityFraction`,
`humiditySensorTemperature`, `xOrientation`, `yOrientation`, `northWindSpeed`, and
`eastWindSpeed`. The Gen2 guide reports humidity as a 0–1 fraction. `relativeHumidity` is the
dashboard-friendly percent and the raw fraction remains in `relativeHumidityFraction`.

The predecessor calculated-field decoders for `solar`, `windSpeed`, `windDirection`, and
`airTemperature` were intended partial `data_data_sum` splits. They have been retired because
the live normalizer emits the same keys with signed-number parsing, the full documented
contract, and error-code handling. The legacy `airTemperature` expression was not behaviorally
exact for non-positive values: splitting only on `+` removed the signed temperature field and
made `parts[8]` return vapor pressure. That tenant cleanup is complete, so the one-time
calculated-field definitions, deletion owner, and destructive normalizer CLI flag are retired
from the repository. The normalizer command now owns only tenant-side script testing, its ATMOS
graph plan, and exact messages. The shared command and reconciliation owners handle
authentication and snapshot-protected root rule-chain installation. Rolling rainfall is a
separate, current ThingsBoard 4.3 Script calculated field and is not part of the packet
decoder.

`sensors/thingsboard/rule_chains/atmos41_normalizer_plan.py` directly owns the checked-in
transform, fail-closed device filter, consolidated node reconciliation, and required graph
connections. The sync command consumes that plan without forwarding its symbols and retains
only tenant test input and exact operator messages. Common CLI and mutation dispatch stay in
the shared command owners.

The tracked dashboard surfaces every non-compatibility ATMOS measurement in separate air,
solar, wind, pressure/humidity, rain/lightning, and orientation widgets. `Air Temperature`
compares local `ATMOS 41 air temperature` with `KSTS air temperature (5.43 mi)` from the
dedicated `NWS KSTS Reference` device. `Solar Radiation` compares
`ATMOS 41 solar radiation (broadband)` with `Apogee SU-221 irradiance (UV-A)` from the
dedicated `Apogee SU-221 UV` device. Source telemetry remains in manufacturer-defined metric
units, while dashboard data-key post-processing converts both air-temperature sources to °F,
wind to mph, pressure to inHg, rainfall to inches, and lightning distance to miles. Humidity,
both radiation series, strike counts, wind direction, and orientation retain their native
percent, W/m², count, and degree units.

The radiation lines share units but do not measure the same quantity. The ATMOS 41 Gen 2
pyranometer measures total incoming direct and diffuse broadband solar radiation across an
approximately 360–1,120 nm response. Its documented `R0!` response reports that value first in
W/m², so the normalizer maps the first signed value directly to `Solar` without scaling. The
Apogee SU-221 responds only to UV-A at 305–390 nm. Its default SDI-12 measurement command
returns factory-calibrated watts, so the decoder maps the first value after the one-character
address directly to `uv_a_irradiance_w_m2`, again without scaling. Co-location should therefore
produce correlated curve shapes but substantially smaller UV-A values, not equal readings. The
official references are the
[ATMOS 41 Gen 2 manual](https://publications.metergroup.com/Manuals/20937_ATMOS41_Gen2_Manual_Web.pdf)
and [Apogee SU-221 manual](https://www.apogeeinstruments.com/content/SU-221-SS.pdf).

The 2026-08-18 live audit in
[weather_station_radiation_audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/thingsboard/evidence/weather_station_radiation_audit.json)
checked seven days of retained raw and canonical telemetry. All 498 ATMOS values and all 491
SU-221 values matched their raw SDI-12 responses exactly. Across 235 aligned daylight pairs,
broadband solar had a 467.2 W/m² median, UV-A had a 22.5661 W/m² median, UV-A was a median
5.02% of broadband, and the two series had a 0.967 Pearson correlation. Those results support
the documented wavelength-band explanation and show no decoding or unit defect.

`Weather Station` is assigned to the ThingsBoard built-in `Public` customer. The Apogee device
must retain that same public assignment or anonymous viewers can see the UV-A card but
ThingsBoard returns no series data. The 2026-08-03 rollout assigned only the device now named
`Apogee SU-221 UV` to `Public`. A browser readback then rendered the seven-day UV-A line and
its Min, Max, Avg, and Latest values without console warnings or errors.

Precipitation remains an interval quantity because the guide defines it as rainfall accumulated
since the prior measurement, not a rate. The dashboard converts each raw millimetre interval to
inches. Do not label it `in/hr` unless an explicit rate transform is added upstream.

The clean `atmos41Precipitation` key has been replayed across all retained, decodable raw
packets. The 2026-07-29 run wrote 477,311 missing values without retries, and a fresh
full-range reconciliation found zero remaining gaps across 608,530 decoded packets. February
contains 77,630 timestamp- and value-matched points totaling 146.217 mm / 5.756575 in. The
durable apply, verification, and February audit counts are recorded in
[atmos41_historical_replay.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/thingsboard/evidence/atmos41_historical_replay.json).
Periods with no retained raw packet remain absent. The replay does not invent zero-rainfall
observations.

The final missing-only replay also covered the existing `Solar`, `windSpeed`, `windDirection`,
and `airTemperature` series. Their retired calculated fields stored values a few milliseconds
after the source packet and sometimes produced delayed duplicates, so the completed
reconciliation used a 10-second nearby-timestamp match plus a value-identical delayed match
bounded to 10 minutes. The 2026-07-29 apply wrote 6,687 values across 3,413 source timestamps
with zero retries: 1,075 solar, 1,115 wind speed, 1,139 wind direction, and 3,358 air
temperature values. A fresh full-range pass found zero missing values across every replay key
and all 608,615 decodable packets. This missing-only pass did not overwrite already-present
temperature points whose stored value disagrees with the nearby raw packet.

The final 2026-07-29 preflight compared 608,938 decoded temperatures and snapshotted all 3,468
nearby-value disagreements. Of those, 3,414 stored values exactly equal the same raw the packet
vapor pressure when air temperature was non-positive, proving the legacy plus-split defect.
Investigation of the other 54 found that every stored timestamp has exactly one raw-packet
candidate inside the retired calculated the field 10-second write window. Each stored value
also appears in a different raw packet within ten minutes, consistent with a stale or raced
cross-packet value. No timestamp mapping remained ambiguous.

The authorized `--apply` run overwrote only `airTemperature` at the 3,468 existing stored
timestamps. Seven batches completed with zero retries or failures. The durable apply report at
[atmos41_air_temperature_correction_apply.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/thingsboard/evidence/atmos41_air_temperature_correction_apply.json)
is bound to the applied source bytes and the semantically identical, Prettier-normalized
tracked snapshot by separate SHA-256 values. It also contains an inverse record for every
corrected row. A fresh full-history audit at
[atmos41_air_temperature_post_correction.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/thingsboard/evidence/atmos41_air_temperature_post_correction.json)
found zero remaining nearby-value disagreements. The completed audit and correction executables
are retired. The pre-correction snapshot, applied report with inverse records, and
post-correction verification remain tracked as durable historical evidence.

The shared dashboard time window defaults to unaggregated telemetry so rain-gauge tips are not
silently averaged into a fractional interval. The dedicated `Rainfall` widget plots the clean
normalizer-owned interval value on its left axis and persisted `rainfallRolling24h` and
`rainfallRolling10d` totals on its right axis. Two ThingsBoard 4.3 Script calculated fields
parameterize `TS_ROLLING` `atmos41Precipitation` arguments with 86,400,000-ms and
864,000,000-ms windows, sum the source intervals, and persist each result at `ctx.latestTs`.
The immutable field/capacity policy lives in `sensors/thingsboard/rainfall/contract.py`.
Reusable pure totals, missing-only plans, approved writes, and readback verification live in
`sensors/thingsboard/rainfall/backfill.py`. `sensors/thingsboard/rainfall/calculated_field.py`
composes them with live field preflights and reconciliation. No aggregate compatibility surface
is retained. The dashboard converts all three millimetre series to inches with three decimals.
`Latest` is independent of the selected dashboard time window, and the legend suppresses
`Total` because summing an already rolling line is not meaningful. Lightning has separate count
and distance axes rather than sharing the rainfall scale.

The 4,000- and 40,000-point argument limits cover the observed 2,849-point daily maximum and a
complete 10-day window. The owner refuses to create or update either field unless the tenant
reports at least 40,000 rolling points. A complete 40,000-point TBEL argument consumes
1,280,044 units under the ThingsBoard accounting, so the native runtime manifest sets
`TBEL_MAX_TOTAL_ARGS_SIZE=1300000`. The live default tenant profile also retains
`maxDataPointsPerRollingArg=40000` and `maxStateSizeInKBytes=1024`. The latter two settings are
system-tenant-profile data and cannot be reconciled by the tenant-admin calculated-field API.
Reduce them only when also removing or shrinking the rolling fields.

Reconcile the calculated fields before regenerating and importing the dashboard. For a
historical repair, first freeze the source latest timestamp and run without `--apply`. Inspect
the reported missing-only SHA-256 and value count, then repeat the exact boundary and
approvals:

```bash
python -m sensors.thingsboard.rainfall.calculated_field \
  --backfill-end-ts <frozen-source-latest-ts> \
  --backfill-window-days 7 \
  --report tmp/tasks/sensors/thingsboard/evidence/rolling_rainfall_calculated_fields_10d_plan.json
python -m sensors.thingsboard.rainfall.calculated_field \
  --apply \
  --snapshot tmp/tasks/sensors/thingsboard/evidence/rolling_rainfall_calculated_fields_runtime_repair_before.json \
  --report tmp/tasks/sensors/thingsboard/evidence/rolling_rainfall_calculated_fields_10d_live.json \
  --backfill-end-ts <same-frozen-source-latest-ts> \
  --backfill-window-days 7 \
  --approved-backfill-plan-sha256 <reviewed-sha256> \
  --approved-backfill-value-count <reviewed-value-count>
python -m sensors.dashboard.thingsboard.weather_station.dashboard_generation \
  --source sensors/dashboard/thingsboard/weather_station.json \
  --output sensors/dashboard/thingsboard/weather_station.json
python -m sensors.dashboard.thingsboard.thingsboard_import_dashboard \
  --dashboard sensors/dashboard/thingsboard/weather_station.json \
  --replace-existing
```

The tracked plan, apply report, and same-boundary verification record the 2026-08-22 seven-day
repair. The final verification found 12,920 matching values and zero planned values. Subsequent
live samples showed source, 24-hour, and 10-day series advancing at the same timestamp.

Widget layout is user-owned. Before revising this dashboard, export the live `Weather Station`
definition into `weather_station.json`. The generator preserves its saved main-layout
coordinates, and normal imports/replacements preserve the live layout even if an export is
stale. Use `--replace-layout` only with an explicit request to move, resize, add, or remove
widgets.

The nearby `SDI-12-LS-US915-2` is a Cc matric-sensor device. It must not receive the weather
station label or dashboard datasource. Regenerate `sensors/data/device_block_map.json` after
any GIS inventory correction, review a targeted sync, and apply it only to the affected device
names when repairing this pair.

### Growing Degree Days and Weather.gov Comparison Contract

The `Growing Degree Days` dashboard is bound to the same ATMOS 41 device as `Weather Station`
and to the dedicated `NWS KSTS Reference` device. Synchronized season-year dropdowns are
embedded directly in the Growing Degree Days and Daily Mean Air Temperature cards. Both cover
2020–2026 and apply the exact vineyard-local January 1 through September 30 window, excluding
October 1. The GDD chart contains `Corrected ATMOS cumulative GDD` and `KSTS cumulative GDD`
lines plus matching daily GDD bars. Years without vineyard sensor data plot KSTS values alone,
while 2026 compares both sources. Daily GDD is `max(0, daily mean °C - 10) * 1.8`, producing
base-50 °F degree-days without an upper cap. The companion temperature chart exposes the
independent ATMOS and KSTS daily means.

The separate `Multi-year Cumulative GDD Comparison` card ignores the dropdown selected year and
uses its own fixed 2020–2026 history subscription. It normalizes each timestamp to a common
January 1–September 30 month/day axis, draws one solid KSTS line per year, and adds a dashed
corrected-ATMOS line only where in-season vineyard coverage exists. That currently means seven
KSTS lines and one 2026 ATMOS line. Each legend entry is a pressed-state visibility button.
Pointer or keyboard focus thickens that line and mutes the others. The renderer is a
tenant-owned SVG widget with no CDN or external chart-library dependency. Internally,
`gdd/multi_year_series.py` owns vineyard-local timestamp and annual-series normalization,
`gdd/multi_year_template.py` owns the accessible HTML and CSS presentation, and
`gdd/multi_year_controller.py` privately composes the normalization asset while owning the SVG
lifecycle. `gdd/multi_year_widget.py` consumes the assembled controller and template owners
directly and owns the fixed subscription, default configuration, typed widget definition, and
dashboard-instance payload without re-exporting their asset surfaces. The shared
`widget_type_payloads.py` owner serializes that definition and the year selector definition
into the identical tenant widget-type descriptor envelope.

Internally, `gdd/dashboard_series.py` owns the post-processing scripts, telemetry data-key
construction, complete cumulative datasource cloning, and daily-versus-cumulative axis policy.
`gdd/dashboard_widgets.py` consumes that owner directly and retains stable widget IDs and chart
payloads. `gdd/dashboard_layout.py` independently owns their matching main-layout cells.
`sensors/thingsboard/gdd/daily_contract.py` is the direct owner for the tracked 2020–2026
season range, exact January-through-September bounds, vineyard timezone, ATMOS/KSTS device
identities, and unrounded base-50-F accumulation consumed by the Python generators and embedded
JavaScript assets. `gdd/dashboard_generation.py` remains the composition root for the
selected-year timewindow. Strict chart selection belongs to
`thingsboard_dashboard_templates.py`, while `thingsboard_generated_dashboard_export.py` owns
export metadata, server-assigned field cleanup, and the shared source/output CLI. The generator
consumes those owners and both direct widget/layout maps without re-exporting any lower-level
construction surface.

Corrected ATMOS uses the vineyard sensor whenever a local calendar day has any valid
`airTemperature` telemetry and consults KSTS only when ATMOS is missing. Through August 4, all
216 complete days resolve: 193 use ATMOS and 23 use KSTS. Each local-noon record includes
`dailyGddKstsGapFilled`, `cumulativeGddKstsGapFilled`, `gddDailyMeanTemperature`, and
`gddTemperatureSource`, so the substitution is never silent.

The vineyard point at `38.455323544,-122.899242712` resolves through Weather.gov `/points` to
the MTR `74,139` station collection. Independent distance ranking selects KSTS at 8.738 km /
5.429 mi. The NWS point-forecast page near the vineyard also names KSTS as its current-
conditions source. KF6YUA Sebastopol (`AR323`) is 10.625 km / 6.602 mi away and is an APRS
weather-network source, while KSTS is ASOS.

The official NOAA Local Climatological Data archive supplies 2,392 KSTS daily records from 2020
through July 19, 2026. All 2,392 include temperature, 2,389 include humidity, and 2,351 include
precipitation plus trace-rain state. The KSTS ASOS schema has no UV measurement, so the
importer does not create a UV telemetry key. For a missing NOAA daily temperature summary, the
importer uses the equal-weighted mean of that day available hourly observations rather than
fabricating a value.

Internally, `ksts_archive_source.py` owns only the NOAA generation/URL boundary, source request
policy, multi-year orchestration, and coverage report. `http_transport.py` performs the shared
GET and UTF-8-SIG decode. `ksts_archive_normalization.py` converts decoded CSV rows into daily
observations and serializes them with telemetry keys, local timestamps, and cumulative GDD. Its
daily observation types and recovery helpers stay private. The historical backfill command
consumes the source owner, while hybrid GDD imports its KSTS telemetry keys from the
normalization owner. KSTS coverage, hybrid and block GDD evidence, and fleet-backfill reports
reuse `common.values.summary_values` for deterministic string-count mappings while retaining
their own report fields and value selection. The normalization owner does not expose the
internal observation API.

The current KSTS cumulative telemetry contains 216 contiguous January 1–August 4 daily points.
The two handoff gaps on July 20–21 were recovered from the official NCEI Data Service daily
summary response: `TAVG` is preferred and the equal-weighted `TMIN`/`TMAX` mean is used when
`TAVG` is absent. The source label is retained on each recovered local-noon record. The
gap-recovery command refuses to write any date already present and verifies every exact
timestamp/value after apply.

Backfill or refresh the daily archive with:

```bash
python -m sensors.thingsboard.gdd.backfill_ksts_historical \
  --start-year 2020 \
  --end-year 2026 \
  --apply \
  --report tmp/tasks/sensors/thingsboard/evidence/ksts_historical_backfill.json
```

Materialize both 2026 GDD series with:

```bash
python -m sensors.thingsboard.gdd.backfill_hybrid \
  --apply \
  --report tmp/tasks/sensors/thingsboard/evidence/hybrid_gdd_2026_backfill.json
```

### Block Air and Soil Growing Degree Days Contract

`Block Growing Degree Days` resolves the operational mapping into two EM500-CO2 temperature
sources and two soil-temperature devices per block for B North, F, Ca-Cc, and P. Its air
overview plots the equal-weighted upslope/downslope air-temperature GDD for each block beside
corrected ATMOS 41 and KSTS. Its soil overview plots each equal-slope block-soil curve against
the same air references. Each block card then contains exactly five cumulative lines: upslope
CO2 temperature, upslope soil temperature, downslope CO2 temperature, downslope soil
temperature, and Weather Station GDD. SE0X devices contribute the equal-weighted mean of their
four physical temperature probes. SE01 devices contribute their one direct soil-temperature
channel. Air curves are dashed and soil curves are solid. The bottom
`Corrected GDD Line Descriptions` card states the source and fallback rule for every line
family.

All source collection uses one exact ThingsBoard `AVG` interval per vineyard-local day, so
high-frequency soil rows cannot be truncated by a raw-row limit. Missing CO2 temperature uses
the unshifted KSTS daily mean before each sensor first native date and for any later gap. It is
labeled `KSTS-corrected(+0C)` or `EM500-CO2+KSTS-corrected(+0C)`. Units 3, 4, 2, and 1 start on
January 1 and therefore have zero pre-start baseline days. Units 5, 7, 6, and 8 start on March
26 and have 84 January 1–March 25 baseline days each. The durable report makes each device
`nativeDataStartDate`, baseline start/end dates, `preStartBaselineDays`, and later-gap fallback
count explicit. Every soil gap is in the May 9–18 or June 25–July 7 summer windows. Across the
physical probes, the combined May–July monthly-median distribution has a +4.18 °C median and
+4.18 °C mean, so every missing soil component uses the intentionally simple `KSTS + 4 °C`
rule. Soil gap records are labeled `KSTS-corrected(+4C)` or `SE01/SE0X+KSTS-corrected(+4C)`,
and the durable report records the single `soilKstsOffsetC: 4` policy. Each block-soil overview
curve is the equal-weighted mean of its already corrected upslope and downslope soil daily
temperatures. Cumulative curves stop rather than resume after any unresolved day.

Refresh or backfill the complete current season with:

```bash
python -m sensors.thingsboard.gdd.backfill_block \
  --apply \
  --report tmp/tasks/sensors/thingsboard/evidence/block_gdd_2026_backfill.json
```

Regenerate and import the block dashboard with:

```bash
python -m sensors.dashboard.thingsboard.gdd.block_dashboard_generation \
  --source sensors/dashboard/thingsboard/growing_degree_days.json \
  --output sensors/dashboard/thingsboard/block_growing_degree_days.json
python -m sensors.dashboard.thingsboard.thingsboard_import_dashboard \
  --dashboard sensors/dashboard/thingsboard/block_growing_degree_days.json \
  --replace-existing
```

The public dashboard ID is `491eb6e0-90eb-11f1-8f07-39f8212df08f`. All 16 direct CO2 and soil
sources plus ATMOS 41 were already public. Anonymous viewers use
`http://thingsboard.nrp-nautilus.io:8080/dashboard/491eb6e0-90eb-11f1-8f07-39f8212df08f?publicId=de1e7540-2995-11f1-8f07-39f8212df08f`.

`api.weather.gov` returned only July 22 onward when queried for the full March-through-July
range. The dedicated collector therefore re-fetches the last eight days hourly and writes
timestamped batches through the scoped HTTP token of the reference device. Its verification Job
archived 2,166 observations with valid Celsius temperature and relative humidity. The hourly
IHV archive preserves that rolling window forward.
`sensors.thingsboard.weather_gov.observation_pages` owns response-shape and pagination-link
adaptation, while `sensors.thingsboard.weather_gov.observations` owns the bounded page loop and
timestamp deduplication. `sensors.thingsboard.weather_gov.client` owns shared source request
policy. Shared GET/JSON mechanics live in `http_transport`, without a compatibility export from
the source owner. `sensors.thingsboard.weather_gov.telemetry` owns source-object shape and
physical bounds, while `common.values.numeric_values` owns repository-wide non-boolean
finite-float coercion. `common.values.time_helpers` owns strict timezone-qualified parsing, UTC
query rendering, and exact Unix-millisecond conversion. Weather.gov owners retain malformed-row
skipping, source-window bounds, and CLI diagnostics. `thingsboard_telemetry_batches` owns
positive-size validation and order-preserving request partitioning.
`thingsboard_device_telemetry` owns device-scoped endpoint adaptation and is also consumed
directly by the historical archive backfill, while `thingsboard_transport` owns its bounded
HTTP/JSON execution. Station discovery and vineyard-distance ranking remain in
`sensors.thingsboard.weather_gov.station`, which reuses the exact kilometre policy in
`common.values.geographic_distance`. Sorter and map-ingestion distance consumers select the
same owner metre policy. The collector CLI retains only time-window selection and report
composition, with insertion-order emission delegated to `common.io.json_helpers`. Its image
contains every direct Python owner used by the package command, including the shared
geographic-distance, JSON, numeric, time, source-transport, and ThingsBoard-transport
dependencies.

Provision or refresh the device-scoped collector with:

```bash
python -m sensors.thingsboard.weather_gov.provision_reference \
  --apply \
  --make-public
```

The command never checks the access token into the repository. It stores it in the
`ihv-weather-gov-reference` Kubernetes Secret and applies the hourly package-module CronJob.
The shared collector image contains the Python modules. See the
[collector build instructions](../purpleair/README.md#deploy-the-collector) before changing
source. `thingsboard_reference_device` owns the shared ThingsBoard lifecycle and is consumed
directly by both provisioning and historical backfills.
`sensors.thingsboard.weather_gov.reference_device` owns only the KSTS profile and provenance
attributes, while `sensors.thingsboard.weather_gov.sync_deployment` alone handles the
secret-bearing kubectl flow. The live reference device ID is
`30ce38f0-8b72-11f1-8f07-39f8212df08f`. The explicit `--make-public` flag keeps this public
NOAA source visible on the already-public comparison dashboard. Omit it for a private
dashboard.

Regenerate the dashboard from the tracked Weather Station schema with:

```bash
python -m sensors.dashboard.thingsboard.gdd.dashboard_generation \
  --source sensors/dashboard/thingsboard/weather_station.json \
  --output sensors/dashboard/thingsboard/growing_degree_days.json
```

Provision the two tenant-owned dashboard controls before importing the generated dashboard:

```bash
python -m sensors.dashboard.thingsboard.gdd.provision_year_selector \
  --apply \
  --report tmp/tasks/sensors/thingsboard/evidence/gdd_year_selector_widget.json
python -m sensors.dashboard.thingsboard.gdd.provision_multi_year_widget \
  --apply \
  --report tmp/tasks/sensors/thingsboard/evidence/gdd_multi_year_widget.json
```

Both package commands pass their domain-owned typed definitions through
`widget_type_payloads.py` for shared descriptor serialization, then
`widget_type_provisioning.py` owns authentication, the idempotent save endpoint, returned
widget-ID validation, and the report contract. This keeps the operational commands unchanged
without duplicating payload or tenant-write policy.

The live dashboard ID is `7268efb0-8b6a-11f1-8f07-39f8212df08f`. It was initially tenant-only,
then was explicitly assigned to the built-in `Public` customer and Iron Horse Vineyards. Both
the ATMOS and KSTS source devices are public so anonymous viewers receive the complete
read-only chart. The public link must include the Public customer ID:
`http://thingsboard.nrp-nautilus.io:8080/dashboard/7268efb0-8b6a-11f1-8f07-39f8212df08f?publicId=de1e7540-2995-11f1-8f07-39f8212df08f`.
Before adding a later season, extend the selector windows, materialize the new January 1-based
GDD telemetry, then rerun the generator and tests.

The completed ATMOS historical replay and shifted calculated-field reconciliation tools have
been retired. Their durable result remains in
[atmos41_historical_replay.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/thingsboard/evidence/atmos41_historical_replay.json).
Current packets use only the deployed `atmos41_telemetry_normalizer.js` rule-chain transform.
Shared authenticated timeseries reads, timestamped-record partitioning, and retrying writes
remain available to current GDD, Apogee, and Milesight workflows through
`sensors/thingsboard/thingsboard_telemetry_window_reads.py`,
`sensors/thingsboard/thingsboard_telemetry_batches.py`, and
`sensors/thingsboard/thingsboard_telemetry_writes.py`.

### Probe Artifact

The last redacted live ThingsBoard inventory reports are stored at
`tmp/tasks/sensors/thingsboard/evidence/thingsboard_inventory.json` and
`tmp/tasks/sensors/thingsboard/evidence/thingsboard_variables.json`. The human-readable
dashboard variable inventory checked into this repo is `sensors/thingsboard/VARIABLES`,
refreshed by `sensors/thingsboard/thingsboard_variables.py`.

The live-vs-import comparison snapshots and import/update baseline payloads for the tracked
dashboard exports now live under `tmp/tasks/sensors/thingsboard/evidence/`.

The remaining ThingsBoard comparison work is to export fresh live JSON and diff the full
payloads against the checked-in snapshots.
