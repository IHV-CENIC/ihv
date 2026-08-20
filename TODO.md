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

<!-- working-on: configure chirpstack to also write to the existing ihv-cenic postgres database; backfill the postgres database with the existing data in influxdb and thingsboard; this will allow us to use the data in the ihv-cenic dashboard and notebooks without having to query influxdb directly, and serve as a backup for the data in case of issues with influxdb or thingsboard; -->

- [/] configure chirpstack to also write to the existing ihv-cenic postgres database; backfill
  the postgres database with the existing data in influxdb and thingsboard; this will allow us
  to use the data in the ihv-cenic dashboard and notebooks without having to query influxdb
  directly, and serve as a backup for the data in case of issues with influxdb or thingsboard;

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

- [ ] Apply the validated JupyterHub 4.4.1 chart after the NRP utilization admission policy
      permits Deployment updates; the profile image values are already live.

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
