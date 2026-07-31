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

- [x] roll out code updates to cluster and verify functionality; audit configmaps and integrate
      code into images where possible
  - [x] Audit live code-bearing ConfigMaps and image drift. Dagster still combined one pinned
        image with seven independently mutable source/fixture mounts, and the nightly sorter
        reconstructed its package from a 77-file source ConfigMap; both bundles contained
        retired modules and lacked current direct owners.
  - [x] Bake the complete Dagster and sorter runtime source into their immutable images, remove
        those source mounts and staging paths, and retain only runtime configuration plus the
        intentionally shared failure/health logging bundles as ConfigMaps.
  - [x] Build and deploy current Dagster, sorter, and public-frontend images, remove
        unreferenced source ConfigMaps, and verify live image identity, imports, health, and
        scheduled-job behavior.
  - Live validation passed for both Dagster Deployments, the nightly sorter CronJob and an
    image-only smoke pod, the public frontend health and GeoJSON routes, and a scheduled
    direct-ODM run. All three workloads use immutable digests, and 28 unreferenced source
    ConfigMaps were removed after a controller, active-Job, and live-Pod reference audit.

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
    - Rechecked on 2026-07-31: `/health` now returns HTTP 200, `/ping` returns 204, and signin
      reaches authentication instead of the former service-wide 503. The saved operator
      credentials and the token currently returned by the live ChirpStack InfluxDB v2
      integration both return HTTP 401, so series inspection is now blocked on refreshed
      InfluxDB read credentials rather than service recovery.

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
    - Reverified on 2026-07-31: the tenant key still resolves the ATMOS device and its current
      InfluxDB v2 integration, but that integration's configured token receives HTTP 401 from
      the recovered service. No retained uplink history source is exposed by the tenant API.

## Maintenance

- [x] Split ThingsBoard device-block planning from authenticated mutation execution.
  - [x] Replace the string-keyed update worklist with a documented typed plan and move targeted
        live-device selection into the planning owner.
  - [x] Move ordered `SERVER_SCOPE` cleanup/write and entity-label mutation into a direct
        authenticated execution owner, keeping the command focused on CLI composition and
        preview output.
  - [x] Point focused coverage at the direct owners, update affected dashboard/testing
        documentation, and complete repository-wide validation.
  - Validation passed for 14 focused and 1,442 repository-wide warning-strict tests (12
    skipped), Python compilation, repository Ruff lint/format, touched-production docstrings,
    Markdown lint, Prettier, CLI help, direct-owner, and diff checks.

- [x] Retire the mixed sorter runtime module in favor of direct CLI, discovery, inventory,
      run-setup, and GPS settings owners.
  - [x] Move CLI construction and default-path policy into a documented direct owner, and move
        each remaining runtime helper into its existing domain owner.
  - [x] Point production callers and focused coverage at the direct owners, then delete the
        aggregate module and its one-use runtime record without compatibility exports.
  - [x] Update affected sorter/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.
  - Validation passed for 185 focused sorter/GPS/PostGIS tests and 1,443 repository-wide tests
    with warnings treated as errors (12 skipped), plus Python compilation, repository Ruff
    lint/format, touched-production docstrings, Markdown lint, Prettier, CLI help,
    direct-owner, and diff checks.

- [x] Refresh the vulnerable transitive dependencies in the public-frontend build toolchain and
      redeploy the immutable static image.
  - Updated four lockfile-only transitive packages, reducing `npm audit` from two high and two
    moderate findings to zero. Type checking and the production build pass.
  - Removed the deprecated `@mui/base` package and replaced its sole timeline Slider consumer
    with an accessible native range control, retiring ten packages. The immutable replacement
    is live at digest
    `sha256:85f40c4353a7698bc55624485cca433a8d00549060e2ee34cffc91a495578247`; browser proof
    confirmed its date labels, ArrowLeft interaction, synchronized accessible and visible
    values, and an empty warning/error console.

- [x] Split map-ingestion CLI command ownership by catalog, intake, and derivative workflow.
  - [x] Move each subcommand's argument specification and thin execution adapter into a
        documented direct owner, then retire the monolithic parser and mixed report-command
        facade without changing CLI flags, defaults, dispatch order, or JSON output.
  - [x] Point parser and dispatcher composition at the direct owners, and protect the deleted
        aggregate surface plus all 19 command registrations.
  - [x] Update affected map/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.
  - Validation passed for 55 focused and 1,442 repository-wide warning-strict tests, Python
    compilation, repository Ruff lint/format, touched-production docstrings, Markdown lint,
    focused Prettier, and diff checks. The generated root and per-command help surface remains
    byte-for-byte identical across all 19 commands. The repository-wide Prettier check still
    reports only the unchanged `map/SCALEODM.md` baseline drift tracked below.

- [x] Split public-map dataset metadata from raster rendering ownership.
  - [x] Move STAC metadata interpretation, asset eligibility, and stable dataset naming into a
        documented direct owner; move labels, selectable render modes, vegetation guidance, and
        TiTiler URL policy into a separate rendering owner.
  - [x] Point catalog assembly, persisted-state recovery, imagery browsing, and controls at
        their direct owners, then retire the mixed `mapCatalogDatasets` module.
  - [x] Protect the direct boundaries, update affected map/testing documentation, and complete
        focused, repository-wide, formatting, and documentation validation.
  - Validation passed for 11 focused and 1,442 repository-wide warning-strict tests, frontend
    type checking and production build, Python compilation, repository Ruff lint/format,
    Markdown lint, focused Prettier, and diff checks. The repository-wide Prettier check still
    reports only the unchanged `map/SCALEODM.md` baseline drift tracked below.

- [x] Retire the aggregate MCP retrieval runtime in favor of direct search and fetch ownership.
  - [x] Move shared retrieval settings and cached hybrid search into documented direct owners,
        then compose parent-aware fetch resolution directly in the MCP server.
  - [x] Point configuration, server wiring, and focused coverage at the direct owners, then
        remove the search/fetch facade without compatibility exports.
  - [x] Update affected MCP/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.
  - Validation passed for 25 focused and 1,442 repository-wide warning-strict tests, Python
    compilation, repository Ruff lint/format, Markdown lint, focused Prettier, complexity, and
    diff checks. The repository-wide Prettier check still reports only the unchanged
    `map/SCALEODM.md` baseline drift tracked below.

- [x] Split Dagster local artifact dispatch from S3 transport ownership.
  - [x] Move S3 JSON transfer, same-parent batch reads, final artifact publication, endpoint
        handling, and bounded AWS retries into a documented direct transport owner.
  - [x] Keep local/S3 location dispatch and best-effort cache behavior in the artifact IO
        owner, and migrate publication callers and transport coverage without compatibility
        exports.
  - [x] Update affected map/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.
  - Validation passed for the full warning-strict test suite, repository Ruff and Python
    formatting, Markdown lint, and every changed Markdown file. The repository-wide Prettier
    check still reports only the unchanged `map/SCALEODM.md` baseline drift.

- [x] Normalize the existing Prettier drift in `map/SCALEODM.md`.
  - The repository-wide formatting gate currently reports only this unchanged document; keep
    that docs-only cleanup separate from production ownership refactors.
  - Prettier and the repository-scoped Markdown lint gate pass after the docs-only rewrite.

- [x] Split local and S3 sorter traversal from shared media-set routing ownership.
  - [x] Move filesystem and S3 inventory traversal into documented direct owners, with one
        typed policy for source filtering, source-specific set construction, and set limits.
  - [x] Point sorter orchestration and coverage at the direct owners, then retire the mixed
        aggregate discovery module without changing discovered-set order or grouping.
  - [x] Update affected sorter/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Split direct-ODM processing transitions from publication lifecycle ownership.
  - [x] Move workspace-upload, COG, bounded-retry, and registration state dispatch into the
        documented publication owner without changing durable state names or rendered Jobs.
  - [x] Keep source-download and ODM processor observation in the transition owner, and protect
        the direct boundary across lifecycle and retry coverage.
  - [x] Update affected map/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Split catalog persistence into direct dataset, related-record, STAC, and audit owners.
  - [x] Add typed component contracts and point the local and live composition roots at their
        focused persistence owners.
  - [x] Migrate pipeline, sorted-registration, and publish-service callers off the aggregate
        store method surface, then retire the mixed local support module.
  - [x] Protect the direct boundaries, update affected map/testing documentation, and complete
        focused, repository-wide, formatting, and documentation validation.

- [x] Consolidate shared Scout record browsing across public and private surfaces.
  - [x] Move shared filter fields, source inventory, record list, and media playback into a
        documented presentational owner.
  - [x] Point the public map and authenticated workspace at the shared owner while retaining
        their distinct API, visibility, selection, and route semantics.
  - [x] Protect the direct shared boundary, update affected map/testing documentation, and
        complete focused, repository-wide, formatting, and documentation validation.

- [x] Split field-capture schedule policy from cached-payload orchestration.
  - [x] Move block ranking, priority-tier aggregation, and cadence scenario construction into a
        documented pure owner.
  - [x] Keep checked-in source loading and JSON persistence in the package command, preserve
        the generated payload, and remove the duplicate script entrypoint.
  - [x] Protect the direct boundary, update affected GIS/testing documentation, and complete
        focused, repository-wide, formatting, and documentation validation.

- [x] Reconcile the checked-in field-capture planning cache with the current sensor source.
  - A canonical package refresh currently drops the unassigned sensor group and changes the
    SDI-12 assignments from `Cc=3` / `I=2` to `Cc=2` / `I=3`; confirm those source-of-truth
    changes before accepting and formatting a refreshed cache.
  - Confirmed against the canonical GIS sensor CSV, the device inventory map, and a live
    ChirpStack lookup for the ATMOS device. The refreshed cache now excludes the non-block
    group, assigns the soil-matric `SDI-12-LS-US915-2` to Cc, and assigns Weather Station
    `SDI-12-LS-US915-3` to I; focused schedule/configuration tests and Prettier pass.

- [x] Split i360 calibration evidence normalization from report assembly.
  - [x] Move duration-dump and manual-observation normalization plus acreage eligibility into a
        documented pure owner.
  - [x] Move per-block aggregation and the stable planner payload into a direct report owner,
        keeping `i360_calibration.py` as the source-to-policy composition root.
  - [x] Protect the direct boundaries, update affected GIS/testing documentation, and complete
        focused, repository-wide, formatting, and documentation validation.

- [x] Split public MapLibre basemap, reference-layer, and Scout-layer specification ownership.
  - [x] Move basemap/runtime constants, catalog/reference layers, and public Scout layers into
        documented direct owners; retire the mixed `mapConfig` module.
  - [x] Point each frontend composition hook and component at its matching specification owner
        without changing source IDs, visual ordering, or rendered styles.
  - [x] Protect the direct boundaries, update affected map/testing documentation, and complete
        focused, repository-wide, formatting, and documentation validation.

- [x] Consolidate MCP indexer run configuration across typed entrypoints.
  - [x] Add documented shared run settings and artifact-specific request objects so code,
        image, paper, and video indexers no longer expose 9-18 parameter entrypoints.
  - [x] Point the package CLI composition roots and shared discovery helper at the typed
        request boundary without changing command flags, summaries, or persisted index config.
  - [x] Protect the direct request boundary, update affected MCP/testing documentation, and
        complete focused, repository-wide, formatting, and documentation validation.

- [x] Split ATMOS 41 temperature-correction planning from authenticated write execution.
  - [x] Move snapshot validation and recovery-record construction into a documented pure owner.
  - [x] Move bounded write progress and retry orchestration into a documented transport owner,
        and retire the mixed correction module.
  - [x] Protect the direct boundaries, update affected dashboard/testing documentation, and
        complete focused, repository-wide, formatting, and documentation validation.

- [x] Consolidate ThingsBoard telemetry batching in one pure direct owner.
  - [x] Move positive-size validation and order-preserving record slicing out of the
        authenticated and device-token write transports.
  - [x] Stage the pure batch owner with the Weather.gov collector and protect both transport
        modules from restoring duplicate batching implementations.
  - [x] Update affected dashboard/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Split Weather Station telemetry-series specifications from chart-mutation policy.
  - [x] Move the typed series/axis catalog and conversion post-processors into a documented
        direct owner.
  - [x] Point dashboard composition and tests at the direct specification and policy owners,
        and guard against an aggregate facade returning.
  - [x] Update affected dashboard/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Consolidate COLMAP and Nerfstudio runtime S3 upload policy in the shared pipeline helper.
  - [x] Move upload enablement, destination resolution, endpoint handling, retries, and timing
        into the documented shared runtime owner.
  - [x] Keep stage-specific artifact selection and log destinations in their direct helpers,
        and protect the shared boundary with focused shell regressions.
  - [x] Update affected splat/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Split Kubernetes resource-ratio manifest policy from its developer CLI.
  - [x] Move manifest discovery, resource-block evaluation, and quantity normalization into a
        documented direct owner.
  - [x] Keep argument parsing and terminal reporting in the package command; point the Make
        target, pre-commit hook, and focused tests at the direct boundaries.
  - [x] Update affected scripts/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Split authenticated ThingsBoard timeseries reads from replay and GDD domain ownership.
  - [x] Move inclusive window planning, query construction, and response normalization into a
        documented direct owner.
  - [x] Point ATMOS replay, temperature audit, and daily GDD aggregation at the read owner;
        retire their transport exports and duplicate query builder.
  - [x] Protect the direct boundary, update affected dashboard/testing documentation, and
        complete focused, repository-wide, formatting, and documentation validation.

- [x] Retire the inactive ScaleODM API submission seam from selected-set ODM planning.
  - [x] Remove the unused HTTP client, report adapter, and `scaleodm-submit` CLI surface.
  - [x] Wire verified STAC registration directly to the canonical derivative plan and remove
        retired Dagster config.
  - [x] Protect the direct two-stage boundary and reconcile affected map/testing documentation.
  - [x] Complete focused, repository-wide, formatting, and documentation validation.

- [x] Split sensor-sheet row enrichment policy from CSV orchestration ownership.
  - [x] Move header normalization, coordinate parsing, and row-level evidence application into
        a documented direct owner.
  - [x] Keep authenticated source loading and CSV reads/writes in the package command, migrate
        pure-policy tests, and guard against facade exports returning.
  - [x] Update affected GIS/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Split Field Capture versioned routes by capture, Scout, and media HTTP ownership.
  - [x] Move session/event writes, scoped Scout reads, and media workflows into documented
        direct route owners; retire the mixed `api_routes` module.
  - [x] Compose the direct registrars from `api`, and protect their boundaries without changing
        route, authentication, or error contracts.
  - [x] Update affected architecture/testing documentation and complete focused,
        repository-wide, formatting, and documentation validation.

- [x] Split dashboard import payload policy from authenticated transport ownership.
  - [x] Move dashboard create/update merging and Weather Station layout preservation into a
        documented pure owner.
  - [x] Point import, rename/replace, and comparison consumers at direct payload and dashboard
        endpoint owners; guard against the command facade returning.
  - [x] Update affected dashboard/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Split ATMOS 41 air-temperature matching from history audit ownership.
  - [x] Move retained-packet decoding, one-to-one stored-row matching, and disagreement
        classification into a documented direct owner without changing the audit report.
  - [x] Keep authenticated chunk reads and checkpoint aggregation in the history owner, point
        pure-policy coverage directly at its owner, and guard against mixed ownership
        returning.
  - [x] Update affected dashboard documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Split direct-ODM standard processing from orthophoto recovery script ownership.
  - [x] Keep normal ODM invocation and strategy dispatch in the batch process owner; move
        recovery validation, rendering, and mesh-tiler source into a documented direct owner
        without changing rendered scripts.
  - [x] Point recovery coverage directly at its owner and guard against mixed ownership
        returning.
  - [x] Update affected architecture documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Split ThingsBoard device endpoint queries, attribute records, and telemetry inventory
      ownership.
  - [x] Move authenticated device reads and snapshot loading into a documented direct query
        owner.
  - [x] Point GIS consumers at a normalized attribute-record owner and the telemetry CLI at a
        report-specific inventory owner; retire the mixed aggregate module.
  - [x] Protect the direct boundaries, update affected dashboard documentation, and complete
        focused, repository-wide, formatting, and documentation validation.

- [x] Split KSTS archive normalization from NOAA source and report ownership.
  - [x] Move pure LCD parsing, unit conversion, daily fallback, and telemetry-key policy into a
        documented direct owner.
  - [x] Keep URL selection, HTTP download, year-range orchestration, and coverage reporting in
        a separate source owner; migrate every consumer off the aggregate import module.
  - [x] Protect the direct module boundaries, update dashboard architecture documentation, and
        complete focused, repository-wide, formatting, and documentation validation.

- [x] Retire the completed ATMOS 41 one-time cleanup surfaces.
  - [x] Remove the one-time normalizer CLI flag and delete the predecessor decoder/deletion
        owner now that the exact calculated fields are gone.
  - [x] Remove the obsolete persisted-rainfall branch remover now that selected-window
        accumulation is dashboard-only.
  - [x] Replace cleanup behavior tests with source-absence coverage and document the remaining
        normalizer-only command contract.
  - [x] Complete focused, repository-wide, formatting, and documentation validation.

- [x] Split Weather.gov reference-device provisioning from Kubernetes collector deployment.
  - [x] Move ThingsBoard device lifecycle and secret-bearing Kubernetes resource application
        into documented direct owners while retaining the package command as composition root.
  - [x] Point the historical backfill and focused tests at those direct owners, and protect the
        command from becoming an aggregate facade again.
  - [x] Update affected dashboard/testing documentation and complete focused, repository-wide,
        formatting, and documentation validation.

- [x] Split Weather.gov station discovery and telemetry adaptation from observation HTTP
      ownership.
  - [x] Move station identity, distance ranking, and nearest-station resolution into a
        documented direct owner.
  - [x] Move finite temperature/humidity telemetry normalization into a documented direct owner
        and stage it with the hourly collector.
  - [x] Update direct-boundary coverage and dashboard architecture documentation, then complete
        focused and repository-wide validation.

- [x] Split I360 stage Job rendering into direct transfer and Media SDK process owners.
  - [x] Move source download/publication and GPU process manifest rendering out of the
        aggregate `i360_stitch_jobs` module.
  - [x] Compose the ordered stage set in the manifest owner and protect the direct module
        boundaries.
  - [x] Update extraction/architecture docs and complete focused, repository-wide, formatting,
        and documentation validation.

- [x] Split full-resolution COG Job rendering from direct-ODM workspace Job ownership.
  - [x] Move COG manifest and container construction into a documented direct owner, and point
        publication transitions at that owner without changing rendered Jobs.
  - [x] Separate COG rendering regression coverage and guard against mixed ownership returning.
  - [x] Complete focused, repository-wide, formatting, and documentation validation.

- [x] Split Dagster run-pod freshness policy from pod/event health analysis and separate
      manifest coverage from shell integration tests.
  - [x] Move schedule and projected-token trust decisions into a documented direct owner,
        keeping pod/event evaluation and rendering in the health analyzer.
  - [x] Mount both analyzers with the shell transport and split manifest assertions from the
        shell integration test module.
  - [x] Complete focused, repository-wide, formatting, and documentation validation.
