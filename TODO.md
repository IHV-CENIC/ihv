# IHV - TODO Tasklist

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

- configure chirpstack to integrate with sage node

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

- `EM300-DI` is a legacy device outside the IHV project scope. Retain its existing audit
  evidence and tooling until it is retired, but do not schedule further source reconciliation
  or recovery work. Remove the device and its remaining integration and inventory entries in a
  future legacy-device retirement.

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

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

## Pending Tasks

- [x] lots of prometheus errors: investigate and fix
  - Confirmed the alert flood combined genuine memory warnings with an upstream Prometheus API
    outage: PostgreSQL reached 87% of its limit, two Kafka brokers crossed 70%, and the API
    returned HTTP 503 for more than two hours.
  - Raised native PostgreSQL memory to 12 GiB and Kafka memory to 3 GiB, then extended Kafka's
    startup allowance to 60 minutes for its 422 Ceph-backed partitions. All six pods rolled out
    healthy with PostgreSQL streaming at zero lag and Kafka quorum lag at zero.
  - Changed the email bridge to treat a durably recorded API-outage transition as a successful
    poll, stopping the minute-level failed-Job cascade while preserving failures for state or
    mail-delivery errors. Post-rollout working-set samples were below 46% with zero pressure or
    OOM events. After the external API recovered, Prometheus reported zero firing IHV alerts
    and the bridge durably recorded every affected alert and the API itself as recovered.

- [x] Expand anonymous read access from `IHV/PUBLISHED/COG/` to the entire `IHV/PUBLISHED/`
      prefix.
  - Changed the repository-owned policy default and live `ihv-cenic` bucket policy to anonymous
    `ListBucket`/`GetObject` for `IHV/PUBLISHED/` only. The completed policy Job used AWS CLI
    2.36.25, succeeded with zero failures or restarts, and exposed no credential values.
  - Credential-free verification returned HTTP 200 for the widened prefix list and a direct
    published-object GET, while root and `IHV/SORTED/` listing plus unsigned PUT and DELETE
    remained HTTP 403. The existing widened scope contains the `COG/` subtree and two macOS
    metadata files; no other nested published subtree exists yet.

- [x] confirm that public write access is disabled project-wide to protect data/storage
      integrity; verify the project documentation includes only read-only scoped credentials
      for end-user services that support/require them for data access and that write-access
      credentials are not published publicly; confirm that deployed services that don't require
      write access are using read-only credentials:
  - thingsboard
  - influxdb
  - chirpstack
  - postgis
  - mcp
  - ihv-cenic s3 bucket
  - Rechecked every named public route: unauthenticated or invalid writes returned `401`,
    `403`, or a GET-only `405`, while the Influx query token and published COG remained
    readable.
  - Replaced QGIS and stac-fastapi's shared PostGIS owner login with dedicated read roles; live
    privilege checks proved QGIS read-only transactions and no GIS insert privilege, and the
    STAC API returned root and collection HTTP 200 after rollout.
  - Split S3 read and read/write identities, moved TiTiler and MCP reference sync to the
    write-denied Secret, and narrowed live anonymous access from the entire bucket to
    `IHV/PUBLISHED/COG/`. The read identity remains bucket-wide read-only; prefix narrowing is
    an optional further least-privilege improvement.
  - Compared every live password/token/key value in both namespaces against tracked files with
    zero matches and retained only credential-redacted evidence in the repository.

- [x] thingsboard weather station dashboard: now that we have upgraded the version of
      thingsboard, we should be able to replace the cumulative rainfall line with a
      parameterized rolling 24-hr rainfall line
  - [x] this still isn't what i want: give me a line with the 24-hour rolling window total
        rainfall; what is there now just looks like the last 24 hrs; also add a 10-day rolling
        window line for comparison; make sure the units are correct and consistent with the
        other rainfall lines
  - Reconciled source-timestamped ThingsBoard 4.3 Script fields for explicit 24-hour and 10-day
    `TS_ROLLING` totals, with 4,000- and 40,000-point limits, live TBEL tests, and guarded
    missing-only seven-day backfill.
  - Raised the default tenant profile to 40,000 rolling points and 1,024 KiB of
    calculated-field state, then set the native runtime TBEL argument limit to 1,300,000 after
    failure-only debug events exposed the independent 32 KiB state and 100,000-unit
    script-input ceilings.
  - The live public dashboard now plots interval rainfall plus rolling 24-hour and 10-day
    totals, converts all three millimetre sources to inches with consistent precision, and
    preserves the user-owned saved layout.
  - The approved final repair wrote 79 missing values across 65 timestamps with zero retries or
    readback mismatches; its frozen re-plan found 12,920 matches and zero remaining writes.
    Twenty subsequent live samples advanced all three series at the same newest timestamp, and
    the public UI rendered both rolling lines without console warnings or errors.

- [x] Investigate and fix the `ihv-cenic` failures in `cronjob/map-dagster-run-pod-health`,
      `deployment/hub`, and `statefulset/qdrant` (ImagePullBackOff/context cancellation,
      `mktemp: Invalid argument`, and Python 3.14 Kubernetes API TLS verification).
  - Classified kubelet `context canceled` pulls as recoverable only within image-pull waiting
    states; both reported Dagster pods later pulled the immutable digest and succeeded.
  - Confirmed the BusyBox-portable temp-file fix and strict-CA compatibility helper are live.
    Fresh health and safe-restart Jobs passed; Qdrant returned green with 13,875 persisted
    points after its detach-safe restart, and Hub remained fully available.

- [x] there are tons of files in tmp/ that look like they should be promoted into the tracked
      repo; audit them all and determine if they should stay or be deleted
  - Audited 27,054 pre-existing scratch files beyond the tracked README (about 2.6 GiB).
    Consolidated four recurring Python duplicate, similarity, wrapper, and import-fan-in probes
    into `scripts.dev.audit_python_maintainability`; removed superseded one-off scripts,
    generated evidence, build contexts, dependency environments, credentials, and caches.

- [x] remove workstation-run production operations and require in-cluster execution, retaining
      only physically local backup, file-access, interactive UI, and development workflows
      where a workstation process is intrinsic to the feature
  - Removed the map and MCP workstation supervisors, persistent tunnels, and standalone
    production reconciliation/backfill CLIs; the installed map LaunchAgent is unloaded and its
    plist/runtime were moved to Trash.
  - Added fail-closed Kubernetes runtime guards, scoped in-cluster credential synchronization,
    immutable cluster-built reconciliation/backfill images, and documented only the narrow
    physical-storage, off-cluster-backup, development, and attached-interactive exceptions.
  - A live read-only Job on immutable digest
    `sha256:4183afc1114b6f519fc492f3ac37e4d60b4c9300b1358130c64726d2a1b61f1c` completed across
    10 devices with zero planned or written values; the final repository/process audit found no
    unreviewed workstation supervisor or map port-forward owner.

- [x] configure chirpstack to also write to the existing ihv-cenic postgres database; backfill
      the postgres database with the existing data in influxdb and thingsboard; this will allow
      us to use the data in the ihv-cenic dashboard and notebooks without having to query
      influxdb directly, and serve as a backup for the data in case of issues with influxdb or
      thingsboard;
  - Deployed a Bearer-authenticated HTTP ingestion service and synchronized it across all 11
    ChirpStack applications without replacing the existing InfluxDB, ThingsBoard, or MQTT
    integrations. Live health, unauthenticated rejection, authenticated preflight, and exact
    immutable image readback passed.
  - Backfilled and reread 3,960,740 Influx-derived uplinks across 26 devices from 2026-01-22
    through the exclusive 2026-08-20 18:00 UTC boundary; 3,960,417 contain decoded payload
    objects and 323 retain the source's empty-object boundary.
  - Merged 992 independently timestamped HTTP/Influx copies by one unambiguous DevEUI/frame-
    counter match within five seconds, retaining the richer HTTP event and both source labels;
    no overlap duplicates remain. Repaired future SE01 FPort 3 decoding and retained a typed,
    timestamp-preserving decoder for the three recoverable historical frames.
  - Classified all 31 retained decoded-payload digest mismatches against exact matched packet
    occurrences in a read-only Kubernetes Job. Eleven now resolve exactly; 15 are
    ThingsBoard-only scalar groups covering 120,225 matched frames and are candidates for a
    PostgreSQL payload repair; three are real value conflicts across 67 frames; and two retain
    43 PostgreSQL-only nested objects that do not map to ThingsBoard scalar telemetry. The
    prior missing-ThingsBoard-scalar direction still has zero candidates.
  - Added a no-overwrite, transaction-scoped ThingsBoard-to-PostgreSQL payload repair with
    explicit device/key selection and exact report-hash, candidate-plan-hash, and value-count
    approval. The reviewed UV-A-only apply wrote 120,211 fields; its immediate re-plan and an
    independent read-only classifier both found all 151,373 UV-A values equal with zero
    remaining candidates. Per review, the 14 small SE01/SE0X gaps, 67 existing conflicts, and
    43 PostgreSQL-only nested objects remain unchanged and require no action.

- [x] thingsboard weather station dashboard: move the atmos solar line from 'weather
      conditions' to 'UV-A Irradiance' and update the labels to differentiate between the atmos
      and su-221 sensors; why are the readings so different between the two? they are mounted
      at the same location; are they actually measuring different things? are we decoding the
      values properly and using the correct units for both?
  - Rename `Weather Conditions` to `Air Temperature` and add a KSTS comparison line.
  - Rename `UV-A Irradiance` to `Solar Radiation`; label the two lines as broadband and UV-A.

- [x] ihv-cenic s3 bucket: i moved '/IHV_UPLOAD/research papers' and '/IHV_UPLOAD/sensor
      reference' to IHV_UPLOAD/\_reference/research-papers and
      /IHV_UPLOAD/\_reference/sensor-reference, but the original folders are still showing; are
      they being reuploaded/synced by something, or did they not get deleted after the move?
      confirm all files are in the new locations in \_reference/ and delete the old folders; if
      something is reuploading them, fix that process to avoid duplicates

- [x] MCP: refactor to monitor the s3 bucket /IHV_UPLOAD/\_reference folder for new content;
      create a nightly job to ingest new files into the MCP database; add capability to exclude
      specific files/folders; exclude /IHV_UPLOAD/\_reference/research-papers/\_datasets;

- [x] audit all namespace deployments' configmaps and fold any code updates into the images;
      ensure that latest repo code is built/deployed to all deployments; fix any issues that
      arise from this
  - [x] Audit every `ihv-cenic` Deployment. Retire the CVAT runtime source ConfigMap; the
        remaining Deployment ConfigMaps contain only JupyterHub or Dagster configuration.
  - [x] Rebuild and deploy the repo-owned map, Dagster, MCP, and CVAT workloads by immutable
        digest, including intentionally scaled-to-zero worker and inference Deployments.
  - [x] Repair the missing field-capture environment module, CVAT Helm ownership conflict,
        reproducible SAM3 dependencies, and bounded digest-reusing registry uploads.

- [x] dashboard/sensor-notebooks: audit these notebooks and ensure they are wired to the
      correct influxdb data sources

## Maintenance

- [x] Split sensor-ingestion SQL write mechanics from the connection and query repository.
  - `repository_writes` now owns event/uplink persistence, source-aware conflict merging, and
    replay identity reuse; `repository` retains connection recovery, transactions, and reads.

- [x] Route compact UTC artifact and backup names through the shared time owner.
  - Failure-log bundles, map-alignment artifacts, local archive backups, ThingsBoard backups,
    and pre-upload reconciliation now consume `utc_now_compact`; standalone failure-logging
    and macOS nightly payloads package the owner explicitly.

- [x] Centralize static-map GeoJSON collection bounds and canonical writes for the boundary and
      sensor exporters.
  - `frontend_geojson` now owns combined FeatureCollection bounds, compact JSON persistence,
    and output-directory creation; both exporters retain their record projection and CLI
    messages without private collection helpers.

- [x] Route remaining dashboard report and heartbeat UTC timestamps through the shared current
      time owner.
  - Influx token rotation, archive installation and heartbeat, and public-transport audit paths
    now consume `utc_now_iso` directly instead of repeating its implementation.

- [x] Route the remaining primary-device replay nanosecond timestamp parser through the shared
      RFC 3339 owner.
  - Primary-device line-protocol reconstruction now consumes `parse_rfc3339_ns` directly; its
    private regex/parser and redundant datetime dependencies are removed without an alias.

- [x] Extract the shared sensor-history backfill report contract from producer and merger CLI
      orchestration.
  - `backfill_reports` now owns window/report construction, PostgreSQL range projection, and
    contiguous-part validation; the producer and merger retain their database, filesystem,
    retry, and command behavior without report compatibility exports.

- [x] Extract bounded sensor-history Flux query construction from HTTP streaming and canonical
      uplink materialization.
  - `influx_history_queries` now owns exact metadata, decoded-payload, and independent count
    Flux sources with safe device quoting; `influx_history` retains transport, typed row
    validation, record merging, and canonical uplink projection without query-builder exports.

- [x] Package the sensor notebook source-contract owner in the isolated sensor-ingestion image
      and its Kubernetes build context.
  - `Dockerfile.sensor-ingestion` and the in-cluster context builder now copy
    `sensor_notebook_sources.py` beside the runtime that imports it; the packaging regression
    guard covers both paths.

- [x] Extract packet-pair payload classification, redacted samples, and repair decisions from
      live sensor-store reads and reconciliation report assembly.
  - `sensor_store_payload_classification` now owns canonical pair comparison, classification
    counts, redacted fingerprints, and repair decisions; the live classifier retains device
    discovery, bounded reads, parity-drift rejection, and report assembly without re-exporting
    pure policy.

- [x] Extract verified sensor source contracts and ATMOS normalization from generic InfluxDB
      query, DataFrame, and plotting behavior while preserving every generated notebook.
  - `sensor_notebook_sources` now owns exact device/measurement mappings, display labels, and
    ATMOS 41 decoding/frame expansion; `sensor_notebook` retains public query configuration,
    bounded Flux, DataFrame loading, and plotting, and all generated notebooks import both
    direct owners without compatibility exports.

- [x] Extract pure Prometheus alert identity, owned-series selection, recovery-state decoding,
      and operator reason composition from API, SMTP, Kubernetes-state, and CLI orchestration
      while preserving filtering, deduplication, recovery delivery, and runtime packaging.
  - `prometheus_alert_contract` now owns series identity, IHV namespace/team filtering, prior
    firing-state reads, and operator reasons; the bridge retains API/SMTP/state orchestration,
    outage handling, delivery validation, and CLI behavior, and both ConfigMap packaging paths
    include the new direct owner without compatibility helpers.

- [x] Extract pure ThingsBoard public-transport parsing and fail-closed cutover decisions from
      live Kubernetes, Docker, socket, and CLI collection while preserving the checked-in
      report, read-only audit command, transport policy, and failure behavior.
  - `public_transport_contract` now owns procfs/PostgreSQL parsing, Service normalization, and
    the credential-free cutover decision; the audit command retains live evidence collection,
    socket probes, report persistence, and CLI failure policy without compatibility exports.

- [x] Split local-archive Compose execution, PostgreSQL setup, effective-config checks, and
      live rollout waits from installer filesystem mutation, then reuse the runtime in cutover
      while preserving command order, rollback safety, receipt/QoS proof, and CLI behavior.
  - `installation_runtime` now owns checked Compose and PostgreSQL execution, effective gateway
    QoS validation, status reads, and live MQTT waits; installer and cutover consume it
    directly without wrapper surfaces, while installer retains validation, backup, mutation,
    rollback, report, and CLI ownership.

- [x] Extract local-archive sink delivery adapters and bounded HTTP transport from replay queue
      orchestration while preserving payloads, configuration validation, retry classification,
      response evidence, and command behavior.
  - `delivery_sinks` now owns ThingsBoard, InfluxDB, and PostgreSQL HTTP configuration plus
    requests; `replay` retains settings, integration caching, lease outcomes, loop timing, and
    its command surface without delivery compatibility exports.

- [x] Split local-archive MQTT receipt persistence from replay delivery-ledger persistence
      while preserving schema initialization, durable acknowledgement, lease, retry,
      frozen-boundary verification, and credential-free status behavior.
  - `receipt_repository` now owns exact application/gateway commits; `delivery_repository` owns
    leases, attempts, outcomes, verified boundaries, and status reads; `schema` owns database
    initialization. The aggregate `repository` module is removed, and the MQTT, replay,
    cutover, and status commands compose only their direct owners.

- [x] Split local-archive integration snapshots and cutover persistence from the event/delivery
      repository while preserving credential handling, frozen-boundary verification, rollback,
      replay configuration refresh, and transaction behavior.
  - `postgres_connection` now owns bounded UUID-aware connections; `integration_repository`
    owns credential snapshots and guarded cutover/rollback persistence; `receipt_repository`
    and `delivery_repository` own MQTT receipts and the delivery ledger. Replay and cutover
    compose the direct owners without aggregate-repository or CLI compatibility surfaces.

- [x] Extract pure PostgreSQL-to-ThingsBoard payload repair policy from its reconciler while
      preserving count-based key selection, raw-payload exclusions, scalar-only additions,
      matched timestamps, and conflict reporting.
  - `postgres_payload_repair_plan` now owns authoritative-key selection and missing-value
    plans; `reconcile_postgres_payload_fields` retains bounded reads, batched writes, retries,
    and the existing command surface without compatibility exports.

- [x] Extract sensor-store payload reads and key canonicalization from parity and mismatch
      classification while preserving alias handling, typed canonical values, digest semantics,
      and frame-keyed comparison.
  - `sensor_store_payload_reads` now owns ThingsBoard/PostgreSQL digest and detailed-value
    reads, cross-store key aliases, and canonical scalar encoding; parity retains audit
    assembly while classification retains repair decisions and credential-free samples.

- [x] Extract the shared sensor-store frame identity and matching contract from parity I/O
      while preserving counter-reset disambiguation, timestamp tolerance, frame reports, and
      all reconciliation consumers.
  - `sensor_store_frame_identity` now owns ordered frame records, nearest unused matching,
    tolerance policy, and report projection; parity, classification, and both repair directions
    import it directly while `sensor_store_parity` retains store reads and audit assembly.

- [x] Extract pure ThingsBoard-to-PostgreSQL payload-repair planning from SQL reconciliation
      while preserving explicit scope, conflict handling, approval hashes, no-overwrite writes,
      and post-write verification.
  - `thingsboard_payload_repair_plan` now owns repair records, selected report scope,
    missing/equal/conflict classification, value-bound hashes, and redacted samples;
    `reconcile_thingsboard_payload_fields` retains reads, transactional writes, and
    re-planning.

- [x] Split rolling-rainfall contracts and missing-only backfill from calculated-field
      reconciliation while preserving field payloads, approval hashes, write safety, and the
      existing CLI.
  - `rolling_rainfall_contract` now owns immutable field/capacity policy and
    `rolling_rainfall_backfill` owns pure totals plus guarded telemetry reads/writes;
    `rolling_rainfall_calculated_field` retains live reconciliation and the unchanged CLI.

- [x] Extract sensor-ingestion event projection and historical/live identity reconciliation
      from the persistence repository while preserving raw-event IDs, replay merging, and SQL
      behavior.
  - `event_records` now owns searchable raw-event projection, reconstructed replay payloads,
    identity query bounds, and pure stored-ID reconciliation; `repository` retains connection,
    transaction, query, and write policy.

- [x] Give the ThingsBoard and InfluxDB credential file locations one owner each.
  - `thingsboard_auth` and `influxdb_common` now declare the paths their loaders consume; 31
    sites across GIS, ChirpStack, InfluxDB, PurpleAir, and ThingsBoard import them, and a
    per-file guard fails if either filename is spelled out anywhere else.

- [x] Give the local catalog one owner for its on-disk record layout.
  - `LocalCatalogLayout` now declares every record, log, and history directory once; the query,
    write, STAC, audit, and Dagster-reporting owners resolve through it, and a resurrection
    guard fails if another module spells the layout out again.

- [x] Consolidate the duplicated macOS backup-volume identity guard on one shared helper.
  - `mirror_backup_volume.sh` and `run-ihv-upload-bisync.sh` now source one `volume_guards.sh`,
    the installer ships it beside the LaunchAgent copy, and a branch-by-branch differential
    check plus `make all` pass.

- [x] Delete two dead helpers found while scanning for unreferenced surfaces:
      `GIS/scripts/enrich_sensor_sheet_blocks.py::nearest_block_suggestion` has no reference
      anywhere in the repo, and
      `scripts/ihv_sorter/gps_sidecar.py::has_sidecar_truncation_warning` is referenced only by
      its own `__all__`. Remove both plus the `__all__` entry, and confirm no notebook or shell
      caller depends on them first.
  - A tracked-source scan confirmed neither helper had a Python, notebook, or shell caller;
    both definitions and the stale GPS-sidecar export are removed, with absence regressions on
    their established test modules.

- [x] Retire the duplicate ATMOS 41 device identity and public-assignment flow in the PurpleAir
      provisioning package.
  - The ATMOS 41 UUID now has one declaration on `gdd_daily_contract`, and PurpleAir
    provisioning reuses `thingsboard_reference_device.ensure_device_public` instead of a
    private copy; an absence guard and `make all` pass.

- [x] Give the unsorted-intake CLI the embedded-GPS sampling and cache options its report
      contract already accepts. `UnsortedIntakeOptions` declares `embedded_gps_sample_every`,
      `skip_embedded_gps_when_sidecar_points`, `embedded_gps_cache_root`, and
      `set_report_cache_root`, and `dagster_asset_payloads.unsorted_intake_options` sets all
      four from op config, but `cli_unsorted_intake_commands` registers no arguments for them,
      so command-line runs are stuck on the defaults. The sorted-media CLI exposes the same
      four. Add the missing arguments, then consolidate the shared media-inspection settings
      block that is currently spelled out six times across `cli_sorted_media_commands`,
      `cli_unsorted_intake_commands`, and `dagster_asset_payloads`.
  - `MediaInspectionOptions` now owns the shared immutable fields, CLI registration, namespace
    translation, and Dagster mapping; both concrete report contracts inherit it, and the
    unsorted CLI exposes all four previously unreachable controls.

- [x] Collapse mirrored map-ingestion GPS summary and sidecar altitude variants onto
      parameterized owners.
  - Replaced the sidecar/embedded GPS summary pair with one typed evidence-kind owner and the
    SRT/MRK altitude parser pair with one labeled-line owner; a differential check over 4000
    randomized summary cases and 2639 sidecar parses plus `make all` pass.

- [x] Consolidate local catalog audited JSON record writes on the shared audit owner.
  - Moved previous-state capture and canonical JSON persistence onto `LocalCatalogAudit`,
    collapsing seven duplicated dataset, review, asset, product, and STAC write sequences;
    focused rewrite-audit coverage and `make all` pass.

- [x] Replace the MCP single-chunk 13-argument builder with a typed field contract.
  - Migrated paper, code, image, and video adapters to `ChunkRecordFields`, retired the unused
    public builder with an absence guard, and passed focused arity tests plus `make all`.

- [x] Split Dragino per-target artifact writing from live materialization orchestration.
  - Moved worker connections, concurrent gzip parts, deterministic assembly, and failure
    cleanup to a direct artifact owner; focused tests, the global complexity guard, and
    `make all` pass.

- [x] Split PurpleAir Influx authorization discovery from token creation.
  - Kept the public lifecycle stable while separating active-token recovery from exact
    bucket-write creation; focused failure tests, the complexity guard, and `make all` pass.

- [x] Split UgCS single-segment normalization from route-summary aggregation.
  - Moved segment-local action, polygon, and waypoint normalization into a typed direct owner;
    the route summary now only aggregates those values, with focused tests, the complexity
    guard, and `make all` passing.

- [x] Consolidate GDD season, timezone, and canonical device identity on the daily contract.
  - Moved dashboard, archive, block-chart, selector, and embedded-series consumers to the
    direct GDD contract; focused source and generated-artifact tests plus `make all` pass.

- [x] Split the map frontend production bundle so Vite no longer warns about its oversized
      application chunk without raising the warning threshold.
  - Split the production MapLibre source graph with native Rolldown ownership, preserved its
    worker/class-field/execution contracts, and enforced the default 500 kB output limit;
    focused build/browser proof and `make all` pass.

- [x] Pin all first-party Python images and one-shot workloads to the latest patch release in
      each supported interpreter line on the explicit Debian Trixie variant.

- [x] Upgrade production JavaScript images to the latest Node.js 24 LTS patch on Alpine 3.24.

- [x] Remove the undeployed legacy Kubernetes Dashboard 2 manifest; current Dashboard releases
      use a multi-component Helm architecture instead of the retired standalone deployment.

- [x] Upgrade immutable media and photogrammetry job templates to FFmpeg 8.1 and OpenDroneMap
      3.6.2.

- [x] Pin Python helper workloads to the latest 3.12 patch and Alpine 3.24 runtime.

- [x] Retire the private restart-tools image and reuse the current `alpine/k8s` helper across
      restart and failure-logging workloads.

- [x] Upgrade the production Coder stable channel to chart and runtime 2.35.4.

- [x] Upgrade maintained map-serving images to STAC API 6.3.1, TiTiler 2.2.1, GDAL 3.13.2, and
      unprivileged Nginx 1.29.4.

- [x] Upgrade maintained build, transfer, and validation helper images to current stable tags,
      and guard the repository against their superseded versions.

- [x] Apply the validated JupyterHub 4.4.1 chart after the NRP utilization admission policy
      permits Deployment updates; the profile image values are already live.
  - Live Helm revision 26 already has `jupyterhub-4.4.1` and JupyterHub 5.5.1 deployed. Its
    complete user-supplied values exactly match `notebooks/config.yaml`, including the
    immutable profile digests and corrected server-action schema overlay.
  - A warning-free server-side admission dry-run passed against the deployed manifest. The Hub
    health endpoint returned HTTP 200; Hub and proxy are both ready at 1/1, the Hub has zero
    restarts, and the preceding 24 hours of Hub logs contain no server-action schema coercion
    match. No redundant Helm revision or user restart was created.

- [x] Upgrade embedded container dependencies and Jupyter profile images to reviewed stable
      releases, and make Hadolint discover every nested first-party Dockerfile.

- [x] Discover and format or lint every tracked first-party text format under `make all`, with
      executable coverage for the maintained Windows PowerShell mount helpers.

- [x] Refresh maintained Python and JavaScript dependencies to latest stable releases and make
      the isolated Dagster suite mandatory under `make all`.

- [x] Upgrade the MCP runtime to warning-clean FastMCP 3.4.

- [x] Consolidate reusable RFC3339-to-Unix-millisecond conversion across workflows.

- [x] Consolidate reusable GDD CLI date parsing and complete-day defaults.

- [x] Consolidate reusable UTC report-time and RFC3339 parsing helpers across workflows.

- [x] Consolidate reusable Influx line-protocol scalar rendering on the shared owner.

- [x] Consolidate Milesight profile synchronization on the shared ChirpStack device manager.

- [x] Reuse shared AWS CLI execution for bounded S3 text objects.

- [x] Consolidate InfluxDB delete POSTs on the shared mutation transport.

- [x] Reuse the shared InfluxDB query transport for PurpleAir verification.

- [x] Reuse the shared InfluxDB JSON transport for PurpleAir authorization.

- [x] Reuse the shared ThingsBoard JSON transport for device-token telemetry sinks.

- [x] Consolidate remaining reusable JSON artifact persistence on the shared owner.

- [x] Reuse canonical JSON writing for backup pre-upload audits.

- [x] Consolidate canonical JSON artifact writing across GIS, dashboard, map, and YOLO
      workflows.

- [x] Stage the shared JSON owner in the isolated i360 MediaSDK image.

- [x] Reuse unique atomic JSON persistence for PurpleAir cache and reports.

- [x] Consolidate sorted-mismatch AWS execution and JSON decoding on the shared S3 CLI owner.

- [x] Consolidate object-shaped JSON file readers across dashboard, storage, GIS, and sorter
      workflows.

- [x] Consolidate Influx CSV query transport across recovery workflows.

- [x] Consolidate map ingestion object-report loading on the shared JSON owner.

- [x] Reuse canonical S3 parsing in full-resolution COG job rendering.

- [x] Reuse canonical S3 parsing in storage report and rclone adapters.

- [x] Route remaining operational S3 URI construction through the shared owner.

- [x] Consolidate reusable local filesystem mechanics across storage workflows.

- [x] Reuse shared paginated S3 listing in sorted-mismatch transport.

- [x] Consolidate raw S3 listing across GIS, storage alignment, and sorter on shared CLI
      transport.

- [x] Consolidate map boto3 client construction under a shared runtime owner.

- [x] Consolidate generic S3 URI classification and construction under the shared parser owner.

- [x] Consolidate map-ingestion mapping normalization on the shared value helper.

- [x] Consolidate remaining map-ingestion mapping guards on shared normalization.

- [x] Consolidate EM500 report timestamp serialization in the history contract.

- [x] Extract shared archive delivery/integration contracts and row normalization from the
      PostgreSQL repository while preserving replay payloads, leases, and sink configuration.
  - `delivery_contracts` now owns replay items, sink configuration, and pure row factories;
    repository, replay, payload, and test consumers use it directly while `repository` retains
    persistence and transaction policy.

- [x] Extract reusable local archive installation paths and rendered configuration from the
      installer CLI while preserving deployment, cutover, credentials, and database grants.
  - `installation_config` now owns the path contract, environment content, and database setup;
    installer orchestration and cutover consume it directly, and the full-directory deploy
    bundle includes the new owner without a compatibility surface.

- [x] Split the Mac archive watchdog health-check engine from alert/reporting orchestration
      while preserving thresholds, observation state, alerts, heartbeat, and runtime packaging.
  - `watchdog_checks` now owns runtime evaluation and owner-only restart observations;
    `watchdog` retains environment configuration, command execution, alerts, heartbeat, and the
    CLI, and the deployer packages both direct owners.

- [x] Centralize secure atomic JSON state persistence across failure-alert and ChirpStack
      watchdog paths while preserving fail-soft alerts and owner-only observation files.
  - `write_json_object_atomically` now supports explicit directory/file modes; both state
    owners reuse it, and the alert asset inventory plus generated ConfigMap include the
    dependency.

- [x] Centralize cross-service variable-inventory CLI output and failure handling while
      preserving the InfluxDB and ThingsBoard collectors, renderers, and domain arguments.
  - `dashboard.variable_inventory_command` now owns both output destinations, canonical JSON,
    stdout rendering, and expected collection failures; each probe retains its service policy.

- [x] Give ChirpStack recovery, device/profile management, and EM300 audit paths one shared
      application/device/tenant stub owner while preserving their specialized services.
  - `ChirpStackDeviceClient` now owns the three shared stubs; recovery adds its event service,
    management adds its profile service, and the EM300 audit reuses the shared tenant stub.

- [x] Centralize UUID-enabled map PostgreSQL connection construction while preserving the
      sensor-ingestion application name/timeout and Field Capture's existing defaults.
  - `map.postgres_runtime.open_postgres_connection` now owns structural settings adaptation and
    UUID registration; each repository retains reconnection and service-specific options.

- [x] Share the map service repository initialization/closure lifecycle while preserving each
      init container's settings, repository, schema, and failure propagation.
  - `map.postgres_runtime.initialize_repository` now owns initialize-and-always-close behavior;
    both runtime images package it while service-specific composition remains local.

- [x] Centralize shared ThingsBoard inventory command parsing, failure handling, summary
      dispatch, and optional JSON output while preserving both inventory collectors.
  - `thingsboard_inventory_command.run_inventory_cli` now owns the common command contract;
    dashboard-access and telemetry-key modules retain only collection and summary policy.

- [x] Centralize generated ThingsBoard dashboard source/output CLI handling while preserving
      each dashboard builder, JSON validation, canonical formatting, and command interface.
  - `run_generated_dashboard_cli` now owns `--source`/`--output` parsing and shared JSON I/O;
    Weather Station and GDD composition roots provide only their pure builders and
    descriptions.

- [x] Reuse the shared ChirpStack application-service stub in the EM300-DI audit reader without
      changing its read-only evidence collection or redaction contract.
  - `ChirpStackEm300Reader` now consumes `ChirpStackClient.applications` instead of
    constructing a second application stub on the same channel; profile and tenant access
    remain local.

- [x] Reuse the authenticated ChirpStack application client in device/profile management while
      preserving complete-resource reads, mutations, and caller-owned safety policy.
  - `ChirpStackDeviceManager` now extends `ChirpStackApplicationClient`; device, profile, and
    tenant stubs remain local while channel and application-stub construction have one owner.

- [x] Give ChirpStack application-integration synchronizers one authenticated gRPC client base
      without changing their discovery, mutation, rollback, or reporting policies.
  - `ChirpStackApplicationClient` now owns shared settings, channel, and application-stub
    construction; the InfluxDB-token and PostgreSQL-HTTP synchronizers inherit that transport
    while retaining their domain-specific policies.

- [x] Centralize positive floating-point environment parsing for both ChirpStack archive
      watchdogs while preserving default, conversion, and nonpositive failure behavior.
  - `scripts.environment.positive_float_env` now owns the shared policy; the Mac watchdog,
    cluster deadman, generated alert ConfigMap, and local-archive image all consume or package
    the direct owner.

- [x] Centralize required JSON text validation for the ChirpStack archive and sensor-ingestion
      contracts while preserving field errors and runtime image packaging.
  - `scripts.json_helpers.required_json_text` now owns strict string-type, whitespace, and
    error behavior; both contract modules import it directly, and both runtime images include
    it.

- [x] Centralize nanosecond RFC 3339 parsing for the local archive and sensor-ingestion
      contracts while preserving exact event identity and runtime image packaging.

- [x] Route strict RFC 3339 millisecond conversion through `scripts.time_helpers` and remove
      dashboard-local parser exports without changing timestamp correlation or rendering.

- [x] Centralize sensor-store scalar classification and equality semantics without changing
      no-overwrite reconciliation plans or conflict detection.

- [x] Route timezone-qualified replay and backfill windows through the shared aware-UTC parser
      without changing accepted offsets or naive-timestamp rejection.

- [x] Route Field Capture and sensor-ingestion required text settings through `map.environment`
      while retaining service-specific configuration exceptions.
