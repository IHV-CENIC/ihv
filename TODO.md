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

- [x] Add an external dead-man check for the Mac Studio archive watchdog.
  - The 60-second LaunchAgent now posts a Bearer-authenticated heartbeat after every local
    observation. The sensor-ingestion service stores it in PostgreSQL and reports age from the
    database receive clock, so client clock skew cannot make a stale Mac appear fresh.
  - A separate one-minute `nrp-thingsboard/ihv-chirpstack-archive-deadman` CronJob fails closed
    when that heartbeat is unreadable or older than 180 seconds. Its token-only Secret,
    resource-name-scoped state RBAC, transition deduplication, and failure/recovery SMTP path
    were reconciled live. A controlled stale transition reached `failing`; the next scheduled
    healthy evaluation sent recovery mail and restored `ok`. The Job deadline was raised to 120
    seconds after cold-image-pull validation proved 50 seconds too short for alert delivery.

- [x] Enable ChirpStack's built-in PostgreSQL integration against a new, separate database in
      the existing local Postgres container; add a replay/reconciliation worker that tracks
      delivery from this local archive to ThingsBoard, InfluxDB, and the external Postgres
      sink; separately archive gateway-level frames.
  - The live Kona MQTT Forwarder was the QoS-0 source and bypassed both local Gateway Bridge
    services. A persistent primary-to-private Mosquitto bridge now queues broker-received QoS-0
    frames and presents them to the archive at QoS 1. Live application and gateway receipts,
    subscriber-restart and private-broker-restart recovery, native PostgreSQL rows, 27 local
    configuration snapshots, and all 11 existing integrations per sink were verified before
    cutover. The archive worker now owns all three external deliveries; the exact direct
    integrations remain available in the local rollback table.

- [x] Reconcile every post-rollout local ChirpStack receipt against ThingsBoard, InfluxDB, and
      the external Postgres sink; repair verified gaps and prove exact parity without
      fabricating unavailable packets.
  - Froze the local archive at 335 application uplinks from 25 devices. DevEUI/frame-counter
    and decoded-field comparison found zero missing identities, conflicts, or duplicates in
    ThingsBoard and both Influx replicas. Exact UUID/nanosecond/object comparison found six
    missing direct-HTTP deliveries in external Postgres; replay and reread repaired all six.
  - Removed the controlled pilot's duplicate timestamp from ThingsBoard and both Influx
    replicas, backed up and removed all 33 direct sink integrations, enabled the replay worker,
    and proved a new SE01 FPort 3 event at its exact source timestamp in every sink. All 25
    active devices subsequently reported through the new owner; the stable 143-event boundary
    has all 429 delivery rows closed.
  - This closes the durable post-rollout boundary only. Full-history semantic reconciliation
    and packets never received by ChirpStack remain separate evidence boundaries.

- [x] Rotate the repository's stale operator Influx read token and prove authenticated readback
      without broadening the archive write token.
  - Replaced the invalid username/password fallback in the ignored mode-`0600` file with the
    dedicated `IHV repository operator readback` authorization: one read permission scoped to
    bucket `ihv`, no write or organization-management permissions.
  - Routed this newly created authorization through the primary-backed authenticated query
    path, reread a fresh `2026-08-21T06:43:23.096446673Z` device uplink through the canonical
    repository probe, received HTTP 403 from the empty write probe, and revoked the prior
    dedicated authorization after the verified replacement was installed.

- [x] Add a minute-level Mac Studio watchdog that checks bridge state, both broker processes,
      receipt freshness, post-rollout QoS, delivery backlog/age, restarts, and disk
      utilization, then feeds the existing email-alert path.
  - Installed `com.ihv.chirpstack-archive-watchdog` as a 60-second Mac Studio LaunchAgent with
    owner-only SMTP and state files. It checks both brokers, archive and replay processes, the
    persistent bridge, application and gateway freshness, QoS since the durable-handoff cutoff,
    blocked/count/age backlog, restart-count increases, and host plus Docker-volume disk use.
    Each check uses the existing transition/recovery email sender independently.
  - The first unattended minute completed with exit 0: bridge state 1, application/gateway
    receipts 17.6/8.1 seconds old, zero post-cutoff QoS-0 rows, three pending deliveries only
    17.6 seconds old, zero blocked rows or restart increases, 38% host use, and 1% use on each
    monitored broker/Postgres filesystem. A real startup failure and corrected-run recovery
    were both accepted by the established SMTP path without restarting any archive service.

- [x] Make InfluxDB and ThingsBoard production-resource-safe: upgrade InfluxDB past 2.7.4,
      eliminate repeated Flux query panics, give primary/standby Guaranteed QoS, and migrate
      the nested ThingsBoard/PostgreSQL/Kafka stack to separately accounted Kubernetes
      workloads with only stateless workers eligible for scaling.
  - Upgraded both InfluxDB replicas to digest-pinned 2.7.12, preserved their memory limits,
    raised requests to limits for Guaranteed QoS, routed the minute bridge query through the
    standby-first proxy, bounded query memory after an upgrade-window OOM, serialized
    compactions, colocated metadata snapshots with their single-node backup volume, and proved
    all eight watchdog checks plus the formerly panicking mixed-type aggregate on both
    replicas.
  - Restored the verified `20260820T224552Z` production bundle into a new three-instance
    synchronous CloudNativePG cluster and completed the one-time ThingsBoard 4.3.1.3 migration.
    The isolated native stack has a three-voter Kafka quorum, separately scalable core, rule
    engine, JavaScript, HTTP, MQTT, and CoAP workers, Guaranteed QoS throughout, zero current
    restarts, authenticated browser access to all 15 tenant dashboards, a live telemetry
    WebSocket, verified HTTP and MQTT QoS-1 ingestion through the rule engine, and a verified
    logical backup. Raised each PostgreSQL replica to 8 GiB after the restored database warmed
    about 6.4 GB of shared/file cache, preserving explicit connection and query-memory
    headroom.
  - Added live central Prometheus rules for 70%/85% memory thresholds, OOM kills, evictions,
    restarts, missing/down Influx scrapes, query HTTP 5xx responses, and persistent compaction
    queues. Both Influx replicas are scraped and all 11 alert rules evaluate healthy.
  - Routed every firing alert series and recovery through the existing transition-aware SMTP
    harness with persistent CronJob-annotation deduplication. The live minute bridge has
    Guaranteed QoS at 25 millicores/64 MiB, its scheduled runs succeed, and an intentional
    failure/recovery pair was accepted by the established SMTP service.
  - Resolved the public port contract with a reusable, fail-closed live audit. Native cutover
    retains HTTP `8080/TCP`, edge `7070/TCP`, MQTT `1883/TCP`, and CoAP `5683/UDP`. MQTT TLS
    has no listener or accepted connection; no LwM2M device-profile assignment or exact 30-day
    log signature shows use. The pre-cutover audit left routing unchanged; production now
    exposes exactly those four native gateway ports.
  - Refreshed from final verified bundle `20260821T193928Z`, preserved exact tenant entities
    and tenant widget types through the 4.3.1.3 migration, and moved both Ingresses plus the
    public Service to the native gateway. Authenticated tenant inventory, dashboard
    definitions, a live telemetry WebSocket, HTTPS writes, MQTT QoS-1 acknowledgement,
    rule-chain processing, and direct PostgreSQL persistence all passed on the production
    route. Authentik is not deployed and is intentionally outside the acceptance gate.
  - Corrected the JS executor's Kafka acknowledgement spelling after its Node runtime converted
    the Java value `all` to `NaN`: the JS-only value is now numeric `-1`. A live follow-up
    advanced four remote-JS requests, all 29 active consumer groups returned to aggregate lag
    zero, and no response-write timeout recurred.
  - Resumed the local ChirpStack replay and reached an exact zero-pending boundary at 5,662
    archived application events and 16,986 successful sink deliveries. The normal continuous
    worker is healthy, unblocked, and delivering new rows to ThingsBoard, InfluxDB, and the
    authenticated external PostgreSQL endpoint with their expected HTTP status codes.
  - Resumed the Weather.gov and PurpleAir CronJobs. PurpleAir persisted its exact post-cutover
    timestamp in native PostgreSQL. Corrected Weather.gov pagination so later source pages
    cannot escape the requested one-day window, and pace its idempotent writes five records at
    a time with a two-second gap. The final live run persisted exact 309/309 timestamp parity
    for both keys with zero missing or extra rows, zero new rule-engine timeouts, and zero
    final active Kafka consumer lag.
  - Closed the rollback window after correcting a native backup that had exceeded its two-hour
    deadline. The replacement zstd backup completed in 14m50s and independently passed
    archive-list and SHA-256 rereads. The retained-bundle helper now mounts the source PVC
    directly and verified the final cutover bundle without a legacy runtime Pod.
  - Removed `deployment/thingsboard-dind-auto`, leaving its six data/backup PVCs bound through
    normal retention. The legacy private Service has no endpoints; both production Ingresses
    and the public Service remain on the native gateway. Post-retirement validation passed with
    three ready PostgreSQL instances, two synchronous replicas, three Kafka voters at zero
    follower lag, Guaranteed QoS, a healthy gateway, and canonical HTTPS 200.
  - [x] Aligned the Prometheus email bridge with the repository-standard, digest-pinned
        `python:3.14.7-slim-trixie` runtime and strengthened its focused manifest assertion.
        Reconciled CronJob generation 2, proved validation Job
        `ihv-prometheus-alert-email-runtime-073701` completed on the exact reviewed digest with
        exit code 0, and passed `make all` with 2,132 main plus 81 Dagster tests.
  - [x] Raised the Prometheus email bridge's active deadline from 50 to 120 seconds after live
        `DeadlineExceeded` Jobs proved that its 20-second API and 30-second SMTP limits left no
        startup or state-update margin. Reconciled generation 3 and proved a fresh one-off Job
        completed successfully from the deployed CronJob.

- [x] Audit and right-size the named Kubernetes workloads; add safe demand scaling where
      possible and preserve continuously active services.
  - Removed the age-warning-triggering Coder Deployment while retaining its three ready
    PostgreSQL replicas and bound volumes; `make coder-stop` and `make coder-deploy` now own
    the off/on lifecycle.
  - Parked the CVAT import worker at zero behind a queue-and-active-job-aware minute
    controller; the singular worker retains its proven 4-CPU/8-GiB active import budget.
  - Moved the always-on MCP API to CPU-only 1-CPU/2-GiB capacity, retained the nightly GPU
    batch indexer, added missing Qdrant payload indexes, and reduced full BM25 refreshes to
    six-hour intervals.
  - Reduced the always-on InfluxDB primary and standby requests to 1 CPU/4 GiB and 500
    millicores/2 GiB respectively; pre/post watchdog runs passed all eight health, replication,
    snapshot, and ingestion checks.
  - Kept ThingsBoard unchanged after nested Docker metrics showed about 18.2 GiB of active
    ThingsBoard, PostgreSQL, and Kafka use behind misleading outer-container metrics.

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
  - Added an idempotent ThingsBoard 4.3 Script calculated field with an explicit 24-hour
    `TS_ROLLING` window, 4,000-point limit, live TBEL test, capacity preflight, and rollback
    snapshot; raised the default tenant profile from 1,000 to 4,000 points after a seven-day
    audit found a 2,849-point maximum in any 24 hours.
  - Replaced the selected-dashboard-window accumulation with persisted `rainfall24h`, kept the
    interval series, converted both from millimetres to inches, and reconciled the live public
    dashboard without changing its saved layout.
  - Live proof independently summed all 2,846 source intervals in the current 24-hour window to
    `0.051 mm`, exactly matching the calculated field. The public ThingsBoard 4.3.1.3 UI
    rendered `Rolling rainfall (24 hours)` at `0.002 in` with no browser warnings or errors.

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
