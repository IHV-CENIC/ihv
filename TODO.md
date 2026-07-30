<!-- working-on: audit the ATMOS 41 weather station configuration in chirpstack/influxdb/thingsboard and confirm that it's consistent with the documentation (s3 'ihv-cenic/IHV_UPLOAD/sensor reference/ATMOS 41 weather station'); the values in the thingboard dashboard don't seem right, particularly for rainfall -->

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

- [x] investigate what is causing these errors and fix it: Namespace: ihv-cenic Target:
      pod/map-dagster-run-pod-health-29756280-lhks8 Status: failing Observed at:
      2026-07-30T03:05:33Z Exit code: 1 Pod: map-dagster-run-pod-health-29756280-lhks8

wrapped command failed with exit code 1

Dagster run pod health check at 2026-07-30T03:05:27Z: kubectl list attempt 1/3 failed; retrying
Dagster run pod health check at 2026-07-30T03:05:27Z: kubectl list attempt 2/3 failed; retrying
Dagster run pod health check failed at 2026-07-30T03:05:27Z: kubectl could not list pods in
namespace ihv-cenic E0730 03:05:32.652301 125 memcache.go:265] couldn't get current server API
group list: the server has asked for the client to provide credentials E0730 03:05:32.656167
125 memcache.go:265] couldn't get current server API group list: the server has asked for the
client to provide credentials E0730 03:05:32.659741 125 memcache.go:265] couldn't get current
server API group list: the server has asked for the client to provide credentials E0730
03:05:32.665638 125 memcache.go:265] couldn't get current server API group list: the server has
asked for the client to provide credentials E0730 03:05:32.669426 125 memcache.go:265] couldn't
get current server API group list: the server has asked for the client to provide credentials
error: You must be logged in to the server (the server has asked for the client to provide
credentials)

- The Job was scheduled at 02:00 UTC and entered `DeadlineExceeded` at 02:05, but its delayed
  pod did not run the checker until 03:05. Kubernetes had already revoked that terminating
  pod's bound token; the same `map-dagster` service account still has pod-list permission, and
  the 03:50 check succeeded unchanged, so this was not an RBAC regression.
- The checker now skips projected tokens older than its five-minute Job deadline, and the
  CronJob uses replacement concurrency so a terminating pod cannot block future checks. The
  live ConfigMap/CronJob update replaced the stuck 04:00 Job, and automatic catch-up Job
  `map-dagster-run-pod-health-29756550` plus the regular 06:40 UTC run completed with no
  launcher-pod issues. Nine focused tests and the full 1,354-passed, 12-skipped suite are
  green.

- [x] add a 'growth degree days' dashboard to thingsboard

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
  - [ ] Recheck the live InfluxDB ATMOS 41 series after
        `https://nrp-thingsboard-influxdb.nrp-nautilus.io/api/v2/signin` stops returning HTTP
        503; the 2026-07-27 audit could verify ThingsBoard and the local ATMOS reference
        bundle, but could not authenticate to InfluxDB.
    - Blocked as of 2026-07-29: the fresh authenticated inventory probe still receives HTTP 503
      during session bootstrap, so it cannot safely inspect or backfill the series.
    - Rechecked at 2026-07-30T06:44:57Z: the authenticated inventory probe and independent
      `/health`, `/ping`, and `/api/v2/signin` requests all return HTTP 503. The failure is
      service-wide and occurs before authentication; recovery requires the InfluxDB deployment
      owner rather than a credential, query, or repository change.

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
    - Reverified on 2026-07-29: the tenant key still authenticates, all 11 applications retain
      those three integrations, and the only frame/event API methods are live streams whose
      requests contain a device EUI but no history or time-range fields. The configured Influx
      query still returns HTTP 503.

## Maintenance

- [x] Split Weather Station widget construction from dashboard export composition.
  - [x] Move conversion data-key policy, axes, rainfall semantics, and widget assembly into a
        documented direct owner.
  - [x] Keep the generator on source validation, timewindow, layout preservation, and CLI
        output; migrate tests to the direct owner and protect retired aggregate exports.

- [x] Split GDD chart/widget construction from dashboard generation.
  - [x] Move post-processing data-key policy, axes, datasource binding, and widget/layout
        assembly into a documented typed direct owner.
  - [x] Keep the generator on export, timewindow, and CLI composition; migrate tests to the
        direct owner, protect the retired aggregate exports, and validate the unchanged
        checked-in dashboard with 12 focused passing tests and a 1,349-passed, 12-skipped full
        suite.

- [x] Decompose the ATMOS 41 replay hotspot into direct planning, temperature-audit, and shared
      telemetry-write owners.
  - [x] Move pure packet decoding/reconciliation, temperature-audit policy, and generic bounded
        writes out of `atmos41_backfill`.
  - [x] Route replay, correction, audit, and GDD consumers through direct owners; protect the
        retired aggregate exports; document the boundary; and validate the slice with 36
        focused passing tests and a 1,348-passed, 12-skipped full suite.

- [x] Split ATMOS 41 replay planning and ThingsBoard transport from CLI wiring.
  - [x] Move raw decoding, missing-field reconciliation, chunking, fetch/write retry policy,
        and report orchestration into a documented direct owner.
  - [x] Keep `backfill_atmos41_telemetry` as package CLI wiring, migrate tests to the direct
        owner, and preserve the dry-run, apply, resume, and durable-report contracts.

- [x] Consolidate map-ingestion environment parsing in one direct owner.
  - [x] Rename the Dagster-specific helper owner and route configuration consumers through
        documented boolean, integer, positive-integer, and store-root readers.
  - [x] Remove duplicate positive-integer S3 helpers, protect the retired module and local
        helper boundaries, and document the ownership change with 50 passing focused tests, 10
        optional-Dagster skips, and a 1,293-passed, 12-skipped full suite.

- [x] Finish decomposing the Field Capture aggregate repository into direct capture-record and
      media-record persistence owners.
  - [x] Move session, track-point, and event writes plus private media metadata and parent
        authorization into documented connection-bound owners.
  - [x] Reduce `FieldCaptureRepository` to reconnection and schema composition, route the API
        and media service through the direct owners, and protect the retired aggregate methods
        with 22 focused passing tests and a 1,287-passed, 12-skipped full suite.

- [x] Split optional STAC dataset enrichment from required metadata assembly.
  - [x] Move geometry, spatial, I360, derivative-job, and vegetation-index fields into a
        documented direct enrichment owner.
  - [x] Keep `build_dataset_metadata` on readiness, required fields, identity, and base source
        metadata; preserve registration payloads and protect the ownership boundary with 25
        focused passing tests and a 1,284-passed, 12-skipped full suite.

- [x] Move editable review-sheet action parsing to a typed direct owner.
  - [x] Introduce a documented `ReviewSheetActions` result and move CSV row normalization and
        action dispatch out of the generic form-decision helpers.
  - [x] Route review-action input merging and tests through the typed owner, retire the
        dictionary facade, and preserve accept, approve, ignore, reject, override, and split
        semantics with 41 focused passing tests and a 1,281-passed, 12-skipped full suite.

- [x] Split split-candidate point analysis from report payload orchestration.
  - [x] Move boundary matching, route filtering, context filtering, and split-policy selection
        into a documented typed analysis owner.
  - [x] Keep `build_split_candidate` on eligibility, section limits, and report payload
        assembly; preserve I360, route-boundary, overlap, and section-count behavior with 41
        focused passing tests and a 1,265-passed, 12-skipped full suite.

- [x] Split direct-ODM execution transitions from per-entry planning.
  - [x] Move queued, Kubernetes-stage, retry, and registration transitions into a documented
        registry owner with one typed transition bundle.
  - [x] Keep the entry owner on terminal-state handling and durable plan creation, preserve the
        operational direct-ODM fallback, and protect lifecycle/publication boundaries.

- [x] Move map-ingestion command dispatch out of the CLI entrypoint.
  - [x] Establish `cli_commands` as the documented direct owner for command registry, catalog
        selection, and live/catalog command adapters.
  - [x] Reduce `cli.py` to parse/print/exit, retire its `run_with_args` facade, and protect
        every command mapping and backend-selection boundary with focused tests.

- [x] Split Field Capture HTTP route registration from application assembly.
  - [x] Move protected session/event, private Scout, public Scout, and media route bindings
        into a documented direct HTTP owner.
  - [x] Keep `create_app` as the configuration, authentication, and lifecycle composition root;
        reduce its cyclomatic complexity and protect every route/auth boundary with focused
        tests.

- [x] Consolidate shared ThingsBoard rule-chain connection and script-test execution.
  - [x] Move missing-connection insertion and JavaScript test-response validation to documented
        direct owners.
  - [x] Route the ATMOS normalizer and sensor sanitizer through those owners, remove duplicated
        endpoint/result handling, and protect the boundary with focused tests.

- [x] Consolidate shared UgCS route CLI input wiring across boundary and summary exporters.
  - [x] Move local/S3 source flags, source resolution, coordinate-unit selection, and the
        default output root to their documented direct owners.
  - [x] Route both package entrypoints through those owners, remove their cross-command
        dependency, and cover the ownership boundary with focused tests.

- [x] Consolidate one-decimal percentage calculation in `value_helpers` across split and
      spatial reports.
  - [x] Move guarded one-decimal percentage rounding to the documented direct scalar owner.
  - [x] Route best-fit, split-section, split-candidate, and mismatch-report callers through the
        shared helper; focused helper, spatial, split, and mismatch coverage passes 30 tests
        without changing report values.

- [x] Split the oversized review-table regression module by direct owner.
  - [x] Separate orchestration/boundary, split-policy, and Markdown-rendering coverage into
        documented focused modules below the repository's 500-line hotspot threshold.
  - [x] Preserve all 10 collected contracts without introducing an aggregate test-support
        facade, remove the mixed-responsibility regression module, and protect the split with a
        source-boundary regression.

- [x] Split the oversized live-catalog regression module by direct owner.
  - [x] Separate PostGIS store, boundary/sensor source-adapter, CLI-option, and STAC
        serialization coverage into documented focused modules below the repository's 500-line
        hotspot threshold.
  - [x] Preserve all 21 collected contracts without introducing an aggregate test-support
        facade, and protect the split with a source-boundary regression.

- [x] Split the oversized Dagster run-config regression module by direct owner.
  - [x] Separate default/environment ownership, per-set step configuration, and top-level
        validation/smoke job coverage into documented focused modules below the repository's
        500-line hotspot threshold.
  - [x] Preserve all 15 collected contracts without introducing an aggregate test-support
        facade, remove the mixed-responsibility regression module, and protect the split with a
        source-boundary regression.

- [x] Split the oversized unsorted-intake regression module by direct owner.
  - [x] Separate path, metadata, cache, set-record/I360 boundary, Dagster preview, and
        top-level orchestration/CLI coverage into documented focused modules below the
        repository's 500-line hotspot threshold.
  - [x] Preserve all 27 collected contracts without introducing an aggregate test-support
        facade, and keep the original suite focused on the public intake workflow.

- [x] Split the oversized map catalog regression module by direct owner.
  - [x] Separate ownership-boundary, dataset/note contract, local catalog-store, and CLI
        coverage into documented focused modules below the repository's 500-line hotspot
        threshold.
  - [x] Preserve all 19 collected contracts without introducing an aggregate test-support
        facade, and remove the mixed-responsibility regression module.

- [x] Split the oversized direct-ODM batch runner regression module by direct owner.
  - [x] Separate lifecycle, publication-retry, and owner-boundary coverage into documented
        focused modules below the repository's 500-line hotspot threshold.
  - [x] Keep shared Kubernetes API/report doubles in one focused test-support owner, preserve
        all 13 collected contracts, and remove the mixed-responsibility regression module.

- [x] Split the oversized map frontend stack regression module by direct owner.
  - [x] Separate deployment, private workspace, public catalog, and UI interaction coverage
        into documented focused modules below the repository's 500-line hotspot threshold.
  - [x] Preserve all 17 collected contracts without introducing an aggregate test-support
        facade.

- [x] Split the oversized Field Capture regression module by direct owner.
  - [x] Separate configuration, persistence, service-workflow, and deployment coverage into
        focused modules below the repository's 500-line hotspot threshold.
  - [x] Keep the shared valid-settings fixture in one documented, focused test-support owner,
        preserve every collected contract, and remove the mixed-responsibility test module.

- [x] Consolidate S3 object metadata normalization across map ingestion, sorter, and storage
      workflows.
  - [x] Move ETag cleanup and Finder/object-placeholder filtering to one documented direct
        owner.
  - [x] Route inventory, review-action, reuse, and storage callers through it; stage it in
        runtime bundles and cover retired local helpers.

- [x] Retire the catch-all Field Capture service facade in favor of direct API ownership and a
      media-only orchestrator.
  - [x] Route session, track, Scout query, visibility, and serialization calls from FastAPI
        directly to their persistence owners.
  - [x] Move presign, completion, and download coordination to a documented media-specific
        service, delete the legacy service module/import path, and cover the absence boundary.

- [x] Consolidate filename metadata parsing, timestamp rendering, and ordering in one ingestion
      owner.
  - [x] Move date/time token parsing, date/timestamp formatting, and file ordering to a
        documented direct owner.
  - [x] Route report, review-table, split-evidence, and split-plan consumers through it and
        cover the retired local helpers.

- [x] Reconcile repository-wide Prettier and Ruff drift outside the filename-metadata slice.
  - [x] `npm run format:check` reports `map/README.md`, `map/SCHEMA.md`, `map/TODO.md`, and
        `storage/README.md`.
  - [x] The remaining repository-wide Ruff drift is an E402 in
        `notebooks/yolo26_vineyard_semantic_workflow.ipynb`.

- [x] Consolidate YOLO26 checkpoint digest computation across provenance generation and runtime
      validation.
  - [x] Move streaming SHA-256 calculation to one documented artifact owner and route both the
        sidecar generator and detector backend through it.
  - [x] Stage the owner in the in-cluster image build and cover the retired duplicate helper
        boundaries without changing the provenance contract.

- [x] Normalize the repository-wide tracked Prettier baseline without changing behavior.
  - [x] Format the 78 tracked documentation, snapshot, generated-data, manifest, and frontend
        files reported by the repository check.
  - [x] Re-run formatting, Markdown, and behavior gates and inspect the resulting diff for
        semantic changes.

- [x] Consolidate sorted-report value normalization in `value_helpers` while preserving report
      contracts.
  - [x] Move repeated mapping, false-like text, and non-negative integer coercion to the
        documented direct owner.
  - [x] Route sorted metadata, I360 grouping, split planning, and mismatch artifacts through
        the shared owner, then cover the retired local helpers.

- [x] Consolidate standard MCP indexer CLI summary defaults.
  - [x] Move the repeated code, image, and video completion-summary settings to the documented
        shared run-spec owner.
  - [x] Preserve the intentionally distinct PDF summary, cover standard and override behavior,
        and record the direct CLI ownership boundary.

- [x] Consolidate CVAT image-payload decoding across SAM3 and YOLO26 backends.
  - [x] Move the common base64-to-RGB request conversion to the documented direct protocol
        owner without changing model inference or error behavior.
  - [x] Cover the canonical decoder and retired backend helpers, then align the CVAT
        architecture documentation.

- [x] Consolidate enum and timestamp primitives shared by map dataset and note contracts.
  - [x] Move identical validation rules to one documented direct owner without expanding either
        public contract surface.
  - [x] Preserve validation messages and cover the canonical owner plus retired local helpers.

- [x] Consolidate missing GPS sentinel detection across compact and expanded ExifTool parsers.
  - [x] Move the shared zero-coordinate predicate to the documented coordinate owner.
  - [x] Retire the expanded-parser duplicate and cover both parser paths plus the absence
        boundary.

- [x] Consolidate shared CVAT/Nuclio shim route registration while preserving SAM3 and YOLO26
      inference contracts.
  - [x] Move common version, discovery, invocation, and health routes to one documented owner.
  - [x] Keep model-specific app composition and build-image staging explicit with regression
        coverage.

- [x] Consolidate shared S3 URI parsing across sorter, GIS, and storage modules.
  - [x] Move common scheme, bucket, and prefix normalization to one documented owner.
  - [x] Preserve the storage alignment listing-prefix policy and cover the retired local
        parsers.

- [x] Retire the Dagster review-table payload facade in favor of direct artifact writing from
      each asset owner.
  - [x] Route parallel-intake and operator-review assets to the canonical review-table writer.
  - [x] Delete the forwarding module, document direct artifact ownership, and cover its retired
        import boundary without changing artifact or materialization contracts.

- [x] Retire the direct-ODM publication JSON-writer callback and let the publication owner
      persist its own evidence.
  - [x] Route COG verification and registration artifacts through the direct shared JSON owner.
  - [x] Remove entry-to-publication writer injection and cover the retired callback boundary
        without changing state transitions or artifact paths.

- [x] Retire the direct-ODM JSON document facade in favor of the shared JSON owner while
      preserving atomic manifest and report writes.
  - [x] Move atomic JSON-object persistence to the repository JSON helper and route direct-ODM
        batch lifecycle readers and writers through it.
  - [x] Remove the direct-ODM document facade, document the atomic shared contract, and cover
        concurrent writes plus direct-consumer absence boundaries.

- [x] Consolidate ThingsBoard root-rule-chain metadata primitives without changing normalizer
      or sanitizer update contracts.
  - [x] Move shared root-chain discovery, node construction, and connection checks to a
        documented direct owner, retiring the cross-synchronizer import and local structural
        helpers.
  - [x] Preserve graph-update and apply CLI contracts with focused owner, caller, and source-
        absence coverage.

- [x] Consolidate ThingsBoard dashboard pagination in the direct dashboard client while
      preserving import and inventory contracts.
  - [x] Move complete dashboard traversal to the shared read owner and retire importer-local
        page scanning.
  - [x] Update inventory and variable consumers, document full-tenant semantics, and add
        focused pagination and absence coverage.

- [x] Consolidate Field Capture session and event ownership predicates in the persistence
      boundary without changing private API authorization behavior.
  - [x] Route aggregate repository and Scout-record authorization through explicit shared
        session/event predicate owners.
  - [x] Document the protected ownership contract and cover success, not-found, and retired
        duplicate-method boundaries with focused tests.

- [x] Consolidate the ThingsBoard device-inventory runtime through the typed session request
      boundary without changing its inventory, GIS, or device-block caller contracts.
  - [x] Route paginated device, telemetry-key, and attribute reads through the authenticated
        session owner instead of unpacking connection details.
  - [x] Document the direct transport contract and cover endpoint, pagination, and absence
        boundaries with focused regression tests.

- [x] Consolidate the ThingsBoard device-block sync command through the typed session request
      boundary without changing its preview or apply contracts.
  - [x] Remove the flattened session transport wrapper and route every device read/write
        through the authenticated session owner.
  - [x] Document the direct session boundary and protect the retired wrapper plus endpoint
        payload contracts with focused regression coverage.

- [x] Split review-action alignment shell rendering from approval-plan orchestration while
      preserving the generated storage-machine safety contract.
  - [x] Move the dry-run script, conflict handling, path quoting, and executable mode into a
        documented direct renderer owner.
  - [x] Retain approval-plan artifact names and content, then cover module boundaries and
        generated shell syntax with focused tests.

- [x] Consolidate repeated Dagster embedded-GPS default builders in `dagster_config` while
      retaining independently scoped environment variables.
  - [x] Move the common extraction, bounds, sidecar preference, and cache-root defaults into
        one documented private builder.
  - [x] Preserve the unsorted and sorted environment prefixes and distinct media-byte baselines
        with focused configuration-boundary coverage.

- [x] Reject unsupported direct-ODM publication retry states explicitly instead of treating
      them as COG retries.
  - [x] Preserve only workspace-upload and COG retry state-to-Job mappings.
  - [x] Fail invalid manifest state before rendering or submitting a replacement Job, with
        focused side-effect-free regression coverage.

- [x] Construct direct derivative source context once per organized media set while preserving
      every planned product row.
  - [x] Resolve candidate, source prefix/URI, asset class, and set ID once before rule
        expansion.
  - [x] Pass the immutable source context to each product builder and protect the retired
        per-product lookup helpers with focused planning coverage.

- [x] Unify I360 selected and prefix-wide source-download rendering while retaining their
      distinct rclone filter contracts.
  - [x] Retire the selected-source container wrapper in favor of one shared transfer envelope.
  - [x] Keep exact-file and prefix-wide rclone filters in a documented source-script owner with
        focused rendered-manifest and absence coverage.

- [x] Consolidate repeated rclone container envelopes in map Kubernetes Job renderers while
      preserving every stage-specific command and resource profile.
  - [x] Move the rclone image, credential source, shell command, configuration bootstrap, and
        copied mount envelope to `kubernetes_job_support`.
  - [x] Retain direct-ODM and I360 stage scripts, resource profiles, PVC choice, and COG
        init-stage configuration, with focused renderer-boundary coverage.

- [x] Extract direct-ODM per-entry advancement from batch manifest persistence while preserving
      scheduler behavior.
  - [x] Move source-download, ODM, workspace-upload, COG/retry, and registration transitions
        behind one typed per-entry context.
  - [x] Retain manifest creation, persistence, and aggregate reporting in the batch
        coordinator, with boundary and scheduler regression coverage.

- [x] Split bounded upload snapshot scanning from Dagster watcher cursor state while retaining
      daemon behavior.
  - [x] Move the paginated S3 listing, settle filtering, and deterministic marker fingerprint
        into its own framework-free snapshot owner.
  - [x] Retain the settings/cursor and queue transition owner, update the sensor and
        architecture boundary, and protect the direct module/export contracts with focused
        tests.

- [x] Consolidate map-ingestion S3 URI parsing in `s3_paths` while preserving scanner, watcher,
      and mismatch-root contracts.
  - [x] Move generic bucket/prefix normalization from the sorted scanner, ready-marker watcher,
        and sorted-mismatch root parsing into one documented direct owner.
  - [x] Preserve scanner prefix trimming, watcher trailing-slash listing, and mismatch-specific
        error contracts with focused caller and export-boundary coverage.

- [x] Consolidate artifact S3 URI classification through `s3_paths` while preserving Dagster
      report and embedded-GPS cache transport behavior.
  - [x] Move URI classification out of `dagster_artifact_io`, then update its two direct
        consumers without changing local or S3 report behavior.
  - [x] Retire the artifact-local bucket/key parser, document the direct owner, and cover the
        module boundaries with focused tests.

- [x] Consolidate optional per-set cache JSON transport in `dagster_artifact_io` while
      preserving sorted and unsorted cache-key and payload contracts.
  - [x] Move missing, malformed, and unavailable local or S3 cache handling plus best-effort
        writes into artifact transport, leaving both per-set key/signature builders local.
  - [x] Keep unsorted raw reports and sorted signature-wrapped reports intact, document the
        owner boundary, and cover cache transport fallback plus export boundaries.

- [x] Consolidate selected Dagster job run-config envelopes through the existing shared
      `ops_run_config` owner without changing defaults or operator overrides.
  - [x] Route selected ODM, selected extractor, and direct-ODM batch builders through the
        common copying envelope while retaining their stage-specific default selection and
        overrides.
  - [x] Normalize their public builder contracts and make imported typing names private, with
        focused defaults, override, and export-boundary coverage.

- [x] Retire the single-purpose `map_ingestion_00_start_here` Dagster guide asset while
      preserving the eight-stage production pipeline.
  - [x] Remove the stage-zero guide materialization, its synthetic stage-one dependency, and
        now-dead guide renderers while retaining standalone-job metadata in real stage
        previews.
  - [x] Update the production sequence, public Dagster runbook, and focused regression coverage
        to describe the eight numbered report stages and the remaining asset groups.

- [x] Split sorted I360 validation grouping from generic metadata report payload assembly while
      preserving report contracts.
  - [x] Move adjacent-segment clustering, merged validation records, and file-parent rewrites
        to a documented sorted-I360 owner.
  - [x] Keep report envelopes and split-finding suppression in their direct owner, prove
        grouped path/action evidence is unchanged, and document the resulting boundary.

- [x] Assess a shared I360 timestamp-adjacency primitive for sorted and unsorted records while
      keeping their distinct report contracts and action identities in their current owners.
  - [x] Move the inclusive 15-minute, date/block-partitioned timestamp clustering and policy
        constant into a typed direct owner with focused boundary coverage.
  - [x] Keep sorted validation evidence/file-parent rewrites and unsorted action-set assembly
        local, then document both adapters in the sorting ownership map.

- [x] Consolidate repeated Dagster default-to-Field schemas for direct ODM, sorted ODM, and
      selected extractor assets while preserving their per-asset configuration contracts.
  - [x] Replace the three private default-to-Field helpers with the existing lazy Dagster
        schema owner, retaining every field name, type, and environment-backed default.
  - [x] Add dependency-free schema/absence coverage and document the ownership boundary.

- [x] Split ATMOS 41 calculated-field retirement from root rule-chain normalization while
      preserving the checked-in CLI contract.
  - [x] Move exact legacy decoder definitions, auditing, and safe deletion into a focused owner
        that cannot duplicate a field selected for retirement.
  - [x] Keep normalizer CLI behavior and snapshot safeguards intact, update direct imports and
        docs, and prove the owner boundary with focused regression coverage.

- [x] Consolidate repeated direct-ODM and I360 Kubernetes Job rendering primitives into one
      documented ingestion owner without altering rendered manifests.
  - [x] Move the shared Job envelope, resource map, rclone bootstrap, volume mount,
        stage-label, and bounded-name mechanics out of both stage-specific renderers.
  - [x] Preserve direct-ODM and I360 manifest contracts with focused renderer tests, then
        update the ingestion architecture reference and changelog.

- [x] Consolidate duplicate CVAT shim protocol primitives while preserving SAM3 and YOLO26
      function contracts.
  - [x] Move the shared CVAT function-document, dashboard-version, and mask-RLE mechanics to
        one documented owner without changing model-specific annotations or labels.
  - [x] Include that owner in both standalone shim image contexts, prove the public contracts,
        and update the CVAT architecture note and changelog.

- [x] Split the Field Capture media-job persistence lifecycle out of the aggregate repository
      while preserving the public API and worker contract.
  - [x] Move job queue, claim, completion, failure, stale-lease, value-type, and psycopg JSON
        behavior to a focused database owner.
  - [x] Keep the aggregate repository as the connection/API composition root, prove the worker
        contract, and document the resulting ownership boundary.

- [x] Split Scout visibility and query persistence from the aggregate Field Capture repository
      while retaining the service API contract.
  - [x] Move private/public event filtering, visibility updates, playback authorization, and
        route reads into a focused owner with one direct connection boundary.
  - [x] Update the service and focused tests to consume the Scout owner, document the boundary,
        and prove private/public predicates stay separated.

- [x] Consolidate optional Kubernetes resource-profile labels in the shared map-ingestion Job
      support owner while preserving direct-ODM and I360 manifest contracts.
  - [x] Route both renderers through one documented stage-label builder and retire their local
        label wrappers.
  - [x] Cover labels with and without a resource profile, then document the ownership boundary.

- [x] Retire FieldCaptureRepository media-job forwarding facade in favor of the direct queue
      owner while preserving Field Capture service and worker contracts.
  - [x] Update the service, worker, and focused tests to use the connection-bound media-job
        owner directly, then remove the aggregate forwarding methods.
  - [x] Document the direct ownership boundary and prove the former forwarding API stays
        absent.

- [x] Consolidate zero-clamping positive-integer parsing across split-candidate and
      spatial-analysis owners.
  - [x] Move the exact duplicate payload parser to the direct map-ingestion value owner, and
        retire the local helpers without changing malformed, zero, or negative-value handling.
  - [x] Add focused parser and source-boundary coverage, then document the ownership boundary.

- [x] Consolidate strict bounded-integer environment parsing across map ingestion and Field
      Capture.
  - [x] Promote the existing ingestion environment readers to one map-wide owner and add an
        exception-aware bounded-integer mapping contract.
  - [x] Route the upload watcher, Field Capture API, worker, and STT runtime through the direct
        owner; remove four duplicate helpers; protect the boundary; and document it.

- [x] Split Scout event, route, and public-media persistence into direct owners while retiring
      the mixed `ScoutRecordRepository` surface.
  - [x] Move public/private event queries and visibility updates to a Scout-event owner, route
        windows to a Scout-route owner, and public playback storage lookup to the existing
        media-record owner.
  - [x] Update direct callers and focused boundary coverage, remove the mixed module, and
        document the unchanged Field Capture authorization boundary.

- [x] Split Weather.gov observation reads and ThingsBoard device-token writes from the
      collector CLI.
  - [x] Move station discovery, paginated observation normalization, and device-scoped
        telemetry batching into documented direct owners.
  - [x] Route the provisioner, rolling collector, historical backfill, tests, and ConfigMap
        packaging through those owners without changing the hourly command or telemetry
        contract; 16 focused tests and the 1,363-passed, 12-skipped full suite are green.

- [x] Split GDD chart-series policy from widget and layout assembly.
  - [x] Move post-processing scripts, data-key construction, and axis configuration into one
        documented direct owner.
  - [x] Keep generated dashboard payloads stable, update direct imports and focused boundary
        coverage, and document the resulting ownership split; 14 focused tests and the
        1,368-passed, 12-skipped full suite are green.

- [x] Split Weather Station chart-series policy from widget assembly.
  - [x] Move conversion scripts, series specifications, data-key construction, axis policy, and
        rainfall semantics into one documented direct owner.
  - [x] Keep the checked-in dashboard stable, update direct imports and focused boundary
        coverage, and document the resulting ownership split; 15 focused tests and the
        1,374-passed, 12-skipped full suite are green.

- [x] Split Field Capture account flows from the authenticated workspace shell.
  - [x] Move native and CILogon sign-in, registration, verification, recovery/reset, and
        account-message state into one direct account-card owner.
  - [x] Keep the workspace focused on the session gate, sign-out, and capture composition;
        update focused ownership coverage and architecture documentation without changing the
        field-workspace UI; frontend typecheck/build, 13 focused tests, and the 1,375-passed,
        12-skipped full suite are green.

- [x] Extract Dagster run-pod health analysis from the Kubernetes shell wrapper.
  - [x] Move projected-token classification, pod/event parsing, threshold evaluation, and
        diagnostic rendering into one documented Python owner with a package-free CLI.
  - [x] Keep the shell wrapper focused on in-cluster kubeconfig, bounded kubectl retries, and
        temporary payload files; update ConfigMap packaging, focused boundary coverage, and
        operator documentation without changing alert behavior; 13 focused tests and the
        1,379-passed, 12-skipped full suite are green.

- [x] Split the multi-year GDD renderer assets from widget payload assembly.
  - [x] Move the tenant widget HTML, CSS, and JavaScript rendering lifecycle into one
        documented direct asset owner.
  - [x] Keep timewindow, default configuration, widget-type payload, and dashboard-instance
        assembly in the widget owner; update direct imports, focused boundary coverage, and
        dashboard documentation without changing generated payloads; 13 focused tests and the
        1,380-passed, 12-skipped full suite are green.

- [x] Consolidate duplicate GDD widget-type provisioning into one direct owner.
  - [x] Move authenticated widget-type persistence, response validation, CLI argument handling,
        and durable report output into a documented shared owner.
  - [x] Keep both package commands as thin payload-specific entrypoints, protect the retired
        duplicate functions, and document the unchanged provisioning commands; 19 focused tests
        and the 1,392-passed, 12-skipped full suite are green.
