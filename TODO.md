<!-- working-on: Identify opportunities across the codebase to simplify or reduce complexity. -->

# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Pending Tasks

- [x] KMZ - create a separate version of the KMZ that only has the sensor placemarks and the
      block polygons; no photos, no block labels, no markers.

- thingsboard/chirpstack - matric sensor parsing; earthquake sensor; co2 6 transmit rate;
  EM300-DI pulse counter; add uv sensor to thingsboard from chirpstack;

- [/] Identify opportunities across the codebase to simplify, refactor, or remove redundant and
  overlapping functions in ways that reduce complexity and improve maintainability. Include
  tests, CSS, and dev tools/scripts. Update callsites to use the simplified flow, then remove
  the old code and any related tests without preserving fallbacks, shims, aliases, or wrappers
  for removed or consolidated functions. Small refactors have largely been exhausted and
  remaining ones are likely constrained by complexity boundaries, so prioritize larger
  refactors with maximum impact, especially those spanning multiple files or modules. Split
  modules over 500 lines. Be deliberate about complexity when deciding whether to inline small
  helpers, combine related helpers, or split large ones. Maintain the default complexity caps
  enforced by linters; do not raise limits, add ignores, or otherwise bypass those constraints
  to make a refactor fit. Ensure refactors are thoroughly tested and that the test suite
  remains comprehensive and robust throughout. Update documentation to reflect the new code
  structure and any resulting changes in functionality or usage. Treat this as a major,
  multi-pass effort requiring careful attention to detail to produce a clean, modern codebase
  without legacy artifacts.
  - [x] Map Dagster module split — moved zero-config defaults and run-config builders from
        `map.ingestion.dagster_defs` to `map.ingestion.dagster_config`, moved materialization
        preview rendering to `map.ingestion.dagster_previews`, and reduced
        `map.ingestion.dagster_defs` below the 500-line split threshold so it focuses on
        assets, jobs, schedules, and `load_definitions()`.
  - [x] Map unsorted-intake test split — moved report-building, GPS-backed block assignment,
        review-queue, and bounded dry-run coverage into
        `tests/test_map_ingestion_unsorted_intake_report.py`, leaving
        `tests/test_map_ingestion_unsorted_intake.py` focused on helper, sidecar parser, CLI,
        and preview behavior.
  - [x] Map sorter-boundary docs audit — updated `map/ASSET_SOURCES.md`, `map/SCHEMA.md`,
        `map/README.md`, and `map/EXTRACTION.md` so current KML parsing, source grouping,
        prefix generation, spatial assignment, and sorting-candidate ownership points to
        `map.ingestion`, with `scripts/ihv_sorter` documented as an operational comparison path
        rather than the owner for new map-domain rules.
  - [x] Map unsorted-intake report fixture cleanup — consolidated repeated fake S3 object
        payloads and H4 block polygons in `tests/test_map_ingestion_unsorted_intake_report.py`
        into shared local builders while preserving report, review-queue, sidecar GPS, embedded
        GPS, and max-set coverage.
  - [x] Map local service auto-start cleanup — stopped local Homebrew `postgresql@16`, unloaded
        `com.ihv.map-port-forwards`, removed the local `map-postgis-1` Compose container, and
        changed the checked-in map Compose/LaunchAgent setup so local PostGIS/STAC access only
        starts manually.
  - [x] Map port-forward resilience — changed the manual-start macOS LaunchAgent wrapper so
        Dagster, STAC API, and PostGIS `kubectl port-forward` sessions are supervised and
        restarted independently, with `MAP_PORT_FORWARD_RESTART_SECONDS` configurable in
        `~/.config/ihv/map-port-forwards.env`.
  - [x] Map Dagster extractor runtime packaging — added a packaged Dagster runtime image
        definition and in-cluster build helper for ExifTool, ffmpeg/ffprobe, GDAL, Rasterio,
        Dagster, dagster-postgres, dagster-webserver, and awscli, then updated the Dagster
        manifest to use that image instead of startup-time package installation.
  - [x] Map Dagster Kubernetes run launcher — added `dagster-k8s`, `K8sRunLauncher`, and
        `map-dagster` service-account/RBAC wiring so Dagster UI and scheduled runs execute as
        per-run Kubernetes Jobs. The live bounded smoke run
        `10ac2092-ddad-4b04-89e8-13d0151107de` completed through a `dagster-run-*` Job on the
        `20260611-k8s-run-launcher` image.
  - [x] Map Dagster image build-context upload reliability — fixed the temporary
        `upload-buildctx` path after two live `ihv-map-dagster:20260611-extractors` build
        attempts timed out with the upload pod stuck in `ContainerCreating` on `k8s-haosu-23`;
        `splat/scripts/upload_buildctx_from_archive.sh` now defaults to a local S3 upload path
        with Kubernetes-secret credentials before falling back to the upload Job, and the map
        Dagster image build/rollout completed successfully.
  - [x] Map capture geometry derivation — added report-local GeoJSON point/LineString capture
        geometry, bbox footprints, and future spatial-record candidates from parsed sidecar or
        embedded GPS samples so the map intake output now carries the geometry payloads needed
        by the future live PostGIS writer.
  - [x] Map sorting approval and rollback workflow — added `map.ingestion.sorting_approval`
        plus the `sorting-approval-plan` CLI, regenerated the live full unsorted report at
        `/var/lib/map-ingestion/reports/unsorted-media-intake-full-20260611.json`, and wrote
        inert approval/rollback manifests for future S3 copy/tagging review. The regenerated
        report scanned 115,676 objects into 185 sets and kept all sets in review, so no S3
        copy/tagging is approved or performed.
  - [x] Map unsorted review table artifacts — added `map.ingestion.review_table`, the
        `map_unsorted_media_review_table` Dagster asset, and
        `map_unsorted_media_review_table_job` so operators can review Markdown/CSV/JSON tables
        generated from the unsorted intake report inside Dagster materialization metadata and
        on the report PVC.
  - [x] Map Dagster surface simplification — retired disconnected single-record local-catalog
        assets, the overlapping `map_ingestion_pipeline_job`, and low-level
        unsorted-intake/sorted-registration debug jobs from Dagster. The visible operator
        surface is now `map_unsorted_media_review_table_job`, `map_validation_reports_job`, and
        `map_sorted_media_metadata_report_job`.
  - [x] Map Dagster asset grouping cleanup — split materializable assets out of the catch-all
        `default` group into `unsorted_review`, `sorted_metadata`, `sorted_registration`, and
        `validation_reports` so the asset UI makes the review-table workflow clearer.
  - [x] Map Dagster review action controls — added Launchpad form-driven review actions for
        approving, rejecting, editing block assignments, and triggering guarded copy/tagging
        from the unsorted review artifacts.
  - [x] Map editable review sheet workflow — added a decision CSV next to the Dagster unsorted
        review table so operators can edit `review_action`, `reviewed_block_id`, `reviewed_by`,
        and `review_notes` per set, then import those rows through the review-actions job
        instead of pasting large ID lists into Launchpad.
  - [x] Map review-action S3 execution split — moved guarded copy/tagging and rollback S3
        execution helpers from `map.ingestion.review_actions` to
        `map.ingestion.review_action_s3`, reducing `review_actions.py` from 672 to 384 lines
        while keeping the public review workflow imports intact.
  - [x] Map live catalog schema split — moved PostGIS/pgSTAC table and index initialization SQL
        from `map.ingestion.live_catalog.LiveCatalogStore` into
        `map.ingestion.live_catalog_schema`, reducing `live_catalog.py` from 531 to 444 lines
        while keeping the live catalog API unchanged.
  - [x] Map unsorted-intake embedded GPS test split — moved embedded-GPS report cases from
        `tests/test_map_ingestion_unsorted_intake_report.py` into
        `tests/test_map_ingestion_unsorted_intake_embedded_gps_report.py` and shared S3/GIS
        fixtures through `tests/map_ingestion_unsorted_report_support.py`, reducing the
        original report test from 609 to 351 lines.
  - [x] Map Dagster output-helper split — moved file-backed validation summary readers from
        `map.ingestion.dagster_defs` into `map.ingestion.dagster_outputs` and moved unsorted
        review intake defaults into `map.ingestion.dagster_config`, reducing `dagster_defs.py`
        from 556 to 491 lines while keeping asset/job definitions in one focused module.
  - [x] Sorter subprocess helper consolidation — removed the standalone
        `scripts/ihv_sorter/subprocess_support.py` fallback and routed sorter GPS/S3/KMZ
        command execution through the shared `ihv.subprocess_helpers.run_text_command`. Dagster
        now mounts `mcp/src/ihv` at `/workspace/ihv` so local tests, webserver, daemon, and
        launched runs use the same helper implementation.
  - [x] GIS and dashboard helper promotion cleanup — repointed KMZ normalizer, photo,
        block-label, sensor-sheet, ThingsBoard, and InfluxDB tests/docs/imports from removed
        `scripts/*.py` helper paths to canonical `GIS/kmz`, `GIS/scripts`,
        `dashboard/thingsboard`, and `dashboard/influxdb` modules. Moved SE0X and text
        normalization helpers into `GIS/scripts` and removed the orphaned dashboard copies
        instead of adding compatibility wrappers.
  - [x] Field-capture i360 calibration split — moved i360 report parsing, ffprobe duration
        loading, manual observation overrides, and i360 minutes-per-acre calibration from the
        726-line field-capture schedule CLI into `GIS.field_capture.i360_calibration`, reducing
        `GIS/field_capture/analyze_drone_schedule_inputs.py` to 401 lines while keeping the
        cached schedule payload contract unchanged.
  - [x] Sorter GPS ExifTool split — moved embedded GPS extraction, Insta360 expanded-output
        parsing, LRV proxy selection, and network-video temp-copy handling from
        `scripts.ihv_sorter.gps_sidecar` into `scripts.ihv_sorter.gps_exiftool`. The sidecar
        module now focuses on sidecar-file discovery/parsing and dropped from 479 to 199 lines;
        ExifTool-specific tests now live in `tests/test_gps_exiftool.py`.
  - [x] Sort-unsorted launcher test split — moved shared shell-wrapper fixture staging into
        `tests/sort_unsorted_launch_support.py` and split manual Job trigger regressions into
        `tests/test_sort_unsorted_trigger_launch.py`, leaving
        `tests/test_sort_unsorted_launch_scripts.py` focused on CronJob installer behavior.
  - [x] Shared shell-helper test split — moved `splat/scripts/common.sh` regression coverage
        into `tests/test_common_sh_helpers.py`, leaving `tests/test_subprocess_helpers.py`
        focused on `ihv.subprocess_helpers` and Python script consumers.
  - [x] Sorter reused-set count consolidation — removed the duplicate
        `reporting_io.count_reused_set_reports` implementation and routed report JSON/final
        summaries through the canonical `set_reuse.count_reused_set_reports` helper.
  - [x] Sorter orchestration reused-count wrapper removal — removed the pass-through
        `orchestration.count_reused_set_reports` export, updated the CLI to call
        `set_reuse.count_reused_set_reports` directly, and made report JSON summary generation
        compute the reused-set count once.
  - [x] Sorter discovery pass-through cleanup — removed extension and source-builder re-exports
        from `scripts.ihv_sorter.scan_discovery`; discovery now calls `scan_discovery_sources`
        explicitly while exposing only the local/S3 discovery entrypoints.
  - [x] Map metadata-report regex alias cleanup — removed unused filename-parser regex
        re-exports from `map.ingestion.metadata_report`, leaving those constants owned by
        `map.ingestion.metadata_report_files` and keeping the report module focused on report
        assembly.
  - [x] Sorter metadata-cache wrapper removal — removed the unused
        `orchestration.load_media_metadata_cache` pass-through export so metadata-cache loading
        remains owned by `ihv_sorter.set_date_resolution`.
  - [x] Map STAC serialization ownership cleanup — removed collection/item serializer
        pass-throughs from `map.ingestion.stac` and repointed pipeline, package exports, and
        live-catalog tests to `map.ingestion.stac_serialization`.
  - [x] Sorter runtime S3 ownership cleanup — removed S3 helper re-exports from
        `scripts.ihv_sorter.runtime` and repointed the CLI, GPS localization, and runtime tests
        to `scripts.ihv_sorter.runtime_s3`.
  - [x] Map unsorted sidecar parser ownership cleanup — removed the
        `unsorted_intake.parse_sidecar_gps_points_text` pass-through and moved parser coverage
        to `tests/test_map_ingestion_unsorted_intake_sidecar_gps.py`.
  - [x] Map unsorted set-helper alias cleanup — removed private set-planning aliases from
        `map.ingestion.unsorted_intake` and repointed grouping/routing tests to
        `map.ingestion.unsorted_intake_sets`.
  - [x] Map unsorted metadata-helper alias cleanup — replaced the set-planning module's many
        underscored metadata helper imports with one qualified
        `map.ingestion.unsorted_intake_metadata` dependency.
  - [x] Map STAC helper alias cleanup — replaced underscored helper imports in
        `map.ingestion.stac` and `map.ingestion.stac_serialization` with qualified owner-module
        calls.
  - [x] Map unsorted set-planning public API cleanup — promoted cross-module set-planning
        helpers in `map.ingestion.unsorted_intake_sets` from private underscored names to
        direct public owner functions and updated intake/tests/docs to use them.
  - [x] Map unsorted metadata public API cleanup — promoted the cross-module unsorted
        `file_role` and `media_kind` helpers to public owner functions and replaced the
        set-planner's private metadata module alias with a qualified owner-module dependency.
  - [x] Sorter ExifTool LRV proxy API cleanup — promoted the Insta360 `.insv` to `.lrv` proxy
        resolver to an exported owner function and repointed the ExifTool tests away from a
        private helper call.
  - [x] Sorter reuse stale-note naming cleanup — renamed the outside-polygon refresh guard and
        focused test away from legacy terminology while preserving the required reprocess rule
        for stale pre-refresh reports.
  - [x] Map sorted metadata helper alias cleanup — replaced private helper imports in
        `map.ingestion.metadata_report` with qualified calls into the
        `map.ingestion.metadata_report_files` owner module.
  - [/] Code quality audit — ensure there are no legacy, compatibility, migration, or fallback
    shims or surfaces left in the codebase, and that everything is aligned directly with the
    current implementation. Update stale references to their proper locations and clean up
    deprecated code. If any legacy or compatibility code cannot be removed immediately, clearly
    mark it and document the removal plan. Update documentation to remove references to legacy
    or compatibility code and accurately reflect the current state of the implementation.
    Update tests that still rely on legacy or compatibility paths to use the modern
    implementation, and remove tests that are no longer relevant once old code is deleted. Keep
    existing linter complexity caps in place during this work; do not loosen thresholds or rely
    on ignores as a substitute for simplifying the code. Make this audit thorough and
    systematic across code, documentation, and tests so there are no lingering references to
    legacy or compatibility code anywhere in the project.
    - [x] Failure-log wrapper compatibility cleanup — removed the legacy `JOB_NAME` fallback
          from the Bash, Python, and rclone failure-log wrappers, refreshed the generated
          `k8s-failure-logging-scripts` ConfigMap and docs, and added regressions proving
          `RESOURCE_NAME`/pod-derived targets are the maintained resolution paths.
    - [x] Promoted-helper test path cleanup — repointed stale dashboard, ThingsBoard, and
          device-block-map tests from removed `scripts/` paths to the current `GIS/scripts`,
          `dashboard`, and `dashboard/thingsboard` owners; also made the YAML shell config
          loader prefer the repo `.venv` Python so the documented full pytest gate runs on the
          maintained runtime.
    - [x] Dashboard generator test-only re-export cleanup — removed shared soil-dashboard
          helper aliases that existed only for `runpy` tests from the soil dashboard CLI
          scripts, and updated focused generator tests to import CLI modules and shared helper
          owner modules directly.
    - [x] Device-block-map test bootstrap cleanup — removed the shared `runpy` globals bridge
          from the split device-block-map regression support module and bound its test helper
          surface to direct imports from `GIS/scripts`, `dashboard`, and
          `dashboard/thingsboard` owner modules.
    - [x] ThingsBoard dashboard test bootstrap cleanup — removed `runpy` globals setup from the
          dashboard compare/import regressions and imported the promoted
          `dashboard/thingsboard` helper modules directly.
    - [x] Dev emoji-checker test bootstrap cleanup — removed `runpy` globals setup from the
          emoji-checker regressions and imported `scripts.dev.check_emojis` constants and
          helpers directly.
  - [ ] Focus on redundant and overlapping functions across the codebase, especially in areas
        that have grown organically without enough refactoring. Consolidate where doing so
        meaningfully reduces complexity and improves maintainability. Update callsites to the
        simplified flows and remove the replaced code and related tests without keeping
        fallbacks or shims. Do not avoid large refactors just because they span multiple
        modules; those are often the highest-value opportunities and should be approached
        methodically with a strong emphasis on quality and maintainability. Consider complexity
        tradeoffs when choosing whether to inline small helpers, combine related helpers, or
        split large ones. Keep default linter complexity limits unchanged throughout; no
        cheesing by increasing caps, suppressing rules, or adding ignores instead of improving
        the design. Keep testing rigorous, documentation current, and the overall effort
        deliberate. This is long-term work that may require multiple passes, and it should be
        done carefully rather than rushed so each refactor is successful and does not introduce
        new issues.

- [x] audit tmp/ for code/artifacts that should be promoted to to appropriate subfolders and
      documented in their relevant README; delete any orphaned or one-off code/artifacts that
      are no longer needed; ensure that all promoted files have clear docstrings and usage
      instructions, and that they are well-organized within their directories for easy
      discovery and reuse; this will help maintain a clean and efficient codebase, making it
      easier for developers to find and use helpful utilities without cluttering the tmp/
      directory with long-term scripts; the goal is to clear out the tmp/ directory while
      preserving and promoting any valuable code or artifacts to their proper places in the
      project structure.

- [x] add sphinx/google-style docstrings to all modules, classes, and functions across the
      codebase; ensure that all functions and classes have clear and comprehensive docstrings
      that explain their purpose, parameters, return values, and any exceptions they may raise;
      for complex functions or classes, include examples in the docstrings to illustrate how
      they should be used; update existing docstrings to follow a consistent style and format;
      this will improve the readability and maintainability of the codebase, making it easier
      for new contributors to understand and work with the code.
  - [x] include shell scripts in docstring coverage; for shell scripts, include comments at the
        top of the script that explain its purpose, usage, and any important details; include
        inline comments throughout the script to explain complex or non-obvious parts of the
        code; ensure that all scripts have clear and comprehensive documentation to make them
        easier to understand and use.
  - [x] review all project documentation and update it to reflect the current state of the
        codebase and any changes made; ensure that all documentation is accurate, up-to-date,
        and consistent with the new docstrings; this includes README files, architecture/design
        documents, developer guides, and any other relevant documentation; the internal API
        documentation sweep did not require additional user-facing doc changes beyond the
        tracker and changelog updates recorded alongside the code work.

- [x] add explicit alerting on failed `jhub-hub-restart` Jobs
  - [x] wire SMTP-backed failure emails into `notebooks/k8s/jhub-hub-restart.yaml` with default
        recipient `ordingj@sonoma.edu`
  - [x] add `notebooks/k8s/jhub-hub-restart-email.secret.yaml.example` as the SMTP secret
        scaffold
  - [/] create the live `jhub-hub-restart-email` Secret in `ihv-cenic` so failure emails can
    actually deliver
    - Blocked on real SMTP relay values. No populated local secret file exists, the live
      `jhub-hub-restart-email` Secret is absent from `ihv-cenic`, and this repo/namespace do
      not currently expose another reusable SMTP secret source.
    - Verified again on June 1, 2026: `kubectl -n ihv-cenic get secret jhub-hub-restart-email`
      still returns NotFound.
    - `kubectl -n ihv-cenic get secrets -o name` shows no SMTP/mail/relay-style Secret name in
      the namespace, and cluster-scope secret listing is forbidden by RBAC for the current
      user.
    - The existing `hub` Secret exposes only proxy/cookie/values keys, and the decoded
      JupyterHub values reveal only generic `email` / `contactEmail` settings, not reusable
      SMTP relay credentials.
    - `kubectl -n ihv-cenic get configmaps -o name`, the `hub` Deployment env/envFrom wiring,
      and the `hub` ConfigMap's `jupyterhub_config.py` payload likewise expose no SMTP or mail
      relay settings to reuse.
