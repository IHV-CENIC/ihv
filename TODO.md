# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Pending Tasks

- thingsboard/chirpstack - matric sensor parsing; earthquake sensor; co2 6 transmit rate;
  EM300-DI pulse counter; add uv sensor to thingsboard from chirpstack;

- [x] MCP retrieval child-filter owner cleanup — move hierarchical Qdrant filter construction
      out of the runtime module.
  - June 17, 2026: started moving the child-chunk Qdrant filter builder into a direct
    retrieval filter owner so `RetrievalRuntime` no longer imports Qdrant filter model classes.
  - June 17, 2026: added `ihv.retrieval_filters`, repointed the runtime's search and BM25
    scroll paths, and covered enabled/disabled child-filter behavior directly.

- [x] MCP retrieval rerank helper owner cleanup — move rerank scoring out of the runtime class.
  - June 17, 2026: started moving embedding-based rerank scoring into
    `ihv.retrieval_support` so `RetrievalRuntime` keeps the search pipeline orchestration and
    the support module owns candidate ranking mechanics.
  - June 17, 2026: added `RetrievalRerankRequest` and `rerank_candidates`, repointed
    `RetrievalRuntime.search_results()`, and covered rerank ordering plus embedder-failure
    fallback behavior directly.

- [x] MCP retrieval ranking helper owner cleanup — move score fusion and parent dedupe out of
      the runtime class.
  - June 17, 2026: started moving pure retrieval candidate ranking helpers into
    `ihv.retrieval_support` so `RetrievalRuntime` owns orchestration rather than helper
    ranking mechanics.
  - June 17, 2026: added shared score-fusion and parent-dedupe helpers in
    `retrieval_support`, repointed `RetrievalRuntime.search_results()`, and covered the
    ranking order plus hierarchical dedupe behavior directly.

- [x] MCP indexer CLI runner owner split — move indexer dispatch out of the script-local
      framework and remove the framework shim.
  - June 17, 2026: started moving `IndexerCliRunSpec` and `run_indexer_cli` into the
    package-level MCP CLI runner owner so indexer scripts no longer import
    `indexer_cli_framework.py`.
  - June 17, 2026: added `ihv.indexer_cli_runner`, repointed indexer scripts to bootstrap
    before importing direct parser/runner owners, and removed `indexer_cli_framework.py`.

- [x] MCP script bootstrap owner split — stop importing generic path setup through the
      indexer CLI framework.
  - June 17, 2026: started moving repo-root and `mcp/src` path bootstrapping out of the
    indexer dispatch framework so non-indexer scripts can import the direct bootstrap owner.
  - June 17, 2026: added `mcp_script_bootstrap.py`, repointed MCP wrappers and indexer
    entrypoints to import bootstrap constants/helpers directly, and left
    `indexer_cli_framework.py` focused on dispatch only.

- [x] MCP indexer CLI parser owner split — move shared indexer parser construction out of the
      run framework module.
  - June 17, 2026: started separating indexer parser specs, common parser flags, and
    max-file normalization from the CLI run-dispatch framework.
  - June 17, 2026: added `ihv.indexer_cli_parser`, repointed the code, image, paper, and
    video indexer scripts to import parser helpers directly, and left
    `indexer_cli_framework.py` as the path/bootstrap plus dispatch owner.

- [x] MCP indexer CLI summary owner split — move shared indexer summary rendering out of the
      parser/run framework module.
  - June 17, 2026: started separating indexer summary rendering from the shared parser and
    CLI dispatch framework so each helper module has one clearer owner.
  - June 17, 2026: added `ihv.indexer_cli_summary`, moved single-line and multiline summary
    rendering there, and kept `indexer_cli_framework.py` focused on parser construction and
    CLI dispatch.

- [x] MCP tool response builder cleanup — move MCP search/fetch text-envelope assembly out
      of route closures and test the helpers directly.
  - June 17, 2026: started extracting pure MCP search/fetch response builders so the MCP
    tool closures call named helpers instead of assembling text envelopes inline.
  - June 17, 2026: added shared MCP search/fetch response builders in
    `result_formatting.py`, repointed the server tool closures, and covered existing,
    missing, and non-ASCII fetch payloads directly.

- [x] MCP test owner import cleanup — stop testing Qdrant request objects through indexer and
      runtime module pass-through imports.
  - June 17, 2026: started repointing MCP tests to import Qdrant payload and helper request
    objects from their direct owner modules.
  - June 17, 2026: updated the indexing-runtime and video-indexer tests to import Qdrant
    request objects from `qdrant_helpers` and `qdrant_payloads` directly.

- [x] MCP Qdrant payload owner split — move Qdrant payload request objects and builders out
      of the client/upsert helper module.
  - June 17, 2026: started separating payload factory ownership from Qdrant client and
    embedded-upsert helpers so indexers import the direct payload owner.
  - June 17, 2026: added `qdrant_payloads.py`, moved payload request objects and builders
    there, repointed indexers, and split payload tests from client/upsert helper coverage.

- [x] MCP indexing context and loop request cleanup — replace the shared indexing context
      builder and per-file loop keyword bundles with request objects.
  - June 17, 2026: started bundling indexing context setup and indexing loop inputs into
    runtime-owned request objects used by `run_indexer`.
  - June 17, 2026: added `IndexingContextRequest` and `IndexingLoopRequest`, repointed
    `run_indexer`, and covered the context/loop request handoff.

- [x] MCP video payload factory request cleanup — replace the video payload factory's URL
      keyword bundle with one request object.
  - June 17, 2026: started bundling the video source URL payload setting into one Qdrant
    helper request used by the video indexer.
  - June 17, 2026: added `VideoPayloadFactoryRequest`, repointed the video indexer, and
    covered video payload generation.

- [x] MCP image payload factory request cleanup — replace the image payload factory's
      URL/dimension/format keyword bundle with one request object.
  - June 17, 2026: started bundling image URL, dimensions, and format payload settings into
    one Qdrant helper request used by the image indexer.
  - June 17, 2026: added `ImagePayloadFactoryRequest`, repointed the image indexer, and
    covered image payload generation.

- [x] MCP chunk payload request cleanup — replace the shared base chunk payload helper's
      chunk/doc-type/path/extra-field keyword bundle with one request object.
  - June 17, 2026: started bundling base chunk payload assembly inputs into one Qdrant helper
    request used by paper, code, image, and video payload factories.
  - June 17, 2026: added `ChunkPayloadRequest`, repointed all Qdrant payload factories, and
    covered doc-type, path override, and extra-field payload assembly.

- [x] MCP paper payload factory request cleanup — replace the paper payload factory's
      hierarchy/token/resolver keyword bundle with one request object.
  - June 17, 2026: started bundling paper chunk hierarchy level, token targets, and parent
    chunk ID resolution into one Qdrant helper request used by the paper indexer.
  - June 17, 2026: added `PaperPayloadFactoryRequest`, repointed the paper indexer's parent
    and child payload builders, and covered parent/child payload generation.

- [x] MCP Qdrant embedded upsert request cleanup — replace the shared Qdrant embedded-upsert
      helper's keyword bundle with one request object.
  - June 17, 2026: started bundling Qdrant client, collection, chunks, embedder, batch size,
    payload builder, document ID, and batched upsert state into one Qdrant helper request.
  - June 17, 2026: added `QdrantEmbeddedUpsertRequest`, repointed the indexing runtime helper
    to pass one Qdrant object, and covered batch embedding plus document-point cleanup.

- [x] MCP processed chunk upsert request cleanup — replace the shared processed-chunk upsert
      helper's keyword bundle with one request object.
  - June 17, 2026: started bundling upsert context, collection, chunks, payload builder,
    document ID, state fields, and batched Qdrant state into one runtime-owned request.
  - June 17, 2026: added `ProcessedChunkUpsertRequest`, repointed the code, image, paper, and
    video indexers to pass one upsert object, and covered the request-to-Qdrant handoff.

- [x] MCP indexing runtime request cleanup — replace the shared indexing runtime helper's long
      argument list with one run request object.
  - June 17, 2026: started bundling `indexing_runtime.run_indexer` state, Qdrant, discovery,
    skip-limit, and path processor inputs into one request object owned by the runtime helper.
  - June 17, 2026: added `IndexingRunRequest`, repointed the typed indexer entrypoint helper
    to pass one runtime object, and covered runtime setup plus loop dispatch.

- [x] MCP indexer CLI run spec cleanup — replace the shared indexer CLI run helper's callback
      bundle with one run spec object.
  - June 17, 2026: started bundling `run_indexer_cli` parser, execution callback, summary
    style, label, and failed-count behavior into a run spec owned by the CLI framework.
  - June 17, 2026: added `IndexerCliRunSpec`, repointed the code, image, paper, and video
    indexer CLIs to pass one run object, and covered dispatch plus summary output.

- [x] MCP indexer CLI parser spec cleanup — replace the shared indexer CLI parser helper's
      long argument list with one parser spec object.
  - June 17, 2026: started bundling common indexer CLI parser settings into an
    `IndexerCommandParserSpec` owned by `mcp/scripts/indexer_cli_framework.py`.
  - June 17, 2026: repointed the code, image, paper, and video indexer CLIs to build their
    shared parser from `IndexerCommandParserSpec` and covered common parser flags plus the
    paper indexer's custom `--force` destination.

- [x] MCP typed indexer request cleanup — replace the shared discovery-driven indexer helper's
      long argument list with one typed request object.
  - June 17, 2026: started bundling the common code/image/paper/video indexer entrypoint
    settings into a request object owned by `ihv.indexer_entrypoint_helpers`.
  - June 17, 2026: added `TypedIndexerEntrypointRequest`, repointed code, image, paper, and
    video indexers to pass one request object into the shared entrypoint helper, and covered
    the request-driven discovery/config handoff.

- [x] MCP HTTP route helper cleanup — inline the one-use auth/parse wrapper and make the
      search/fetch response builders directly testable.
  - June 17, 2026: started removing the leftover one-use
    `parse_http_request_fields_or_auth_error` wrapper from the MCP HTTP route path and moving
    the search/fetch JSON response assembly out of nested route closures.
  - June 17, 2026: inlined auth and field parsing into `handle_http_request`, extracted
    direct `build_http_search_response` and `build_http_fetch_response` helpers, and covered
    their search, fetch, and missing-fetch payload behavior.

- [x] GitLab registry probe helper surface cleanup — stop importing pure helper functions
      through the CLI module and test the helper owner directly.
  - June 17, 2026: started removing the accidental pass-through helper surface from
    `scripts/dev/gitlab_registry_v2_probe.py` now that
    `scripts/dev/gitlab_registry_v2_probe_helpers.py` owns the pure registry URL, auth, and
    trace helpers.
  - June 17, 2026: repointed both GitLab registry CLI scripts to import the helper module
    explicitly and moved the helper tests to import pure functions from the helper owner.

- [x] Kubernetes image-build shell helper consolidation — move repeated image-build command
      checks and name/tag sanitizers into one shared shell helper.
  - June 17, 2026: started consolidating the duplicated `require_cmd`,
    `sanitize_k8s_name`, and `sanitize_tag` helpers used by the map Dagster, MCP,
    restart-tools image builders, and restart manifest applier.
  - June 17, 2026: added `scripts/k8s_image_build_common.sh`, repointed the image build and
    restart apply scripts to its prefixed helpers, and covered the shared tag/name sanitizers
    plus missing-command error behavior.

- [x] Failure-log slug helper consolidation — move duplicated failure-log path slugification
      into one shared shell helper.
  - June 17, 2026: started consolidating the duplicated S3 path component slugification used by
    the bash Kubernetes failure-log capture helper and the POSIX rclone failure-log wrapper.
  - June 17, 2026: added a shared `failure_logging_path_common.sh` slug helper, reused it from
    both shell failure-log writers, packaged it into the generated ConfigMap, and covered unsafe
    rclone path components with the shared behavior.

- [x] Shell-test log line reader consolidation — move repeated log-file line reads to shared
      shell-script test support.
  - June 17, 2026: started consolidating repeated `read_text(...).splitlines()` assertions and
    the sort-unsorted-local `read_lines` helper onto one shared shell-test owner.
  - June 17, 2026: added `read_lines` to `tests/shell_script_test_support.py`, removed the
    sort-unsorted-specific copy, and reused the shared helper across shell, Kubernetes, splat,
    storage-wrapper, and failure-logging regressions.

- [x] Failure-log test S3 harness consolidation — move repeated fake S3 failure-log
      environment setup into shared shell-script test support.
  - June 17, 2026: started consolidating the repeated fake S3 root, AWS recursive-copy
    command double, log bucket/prefix variables, and PATH setup used by S3-backed failure-log
    regression tests.
  - June 17, 2026: added `FakeS3FailureLogHarness` and
    `setup_fake_s3_failure_log_harness` to shared shell-script test support, then reused them
    across job, deployment, and statefulset failure-log persistence regressions while keeping
    scenario-specific kubectl behavior local to each test.

- [x] Shell-test executable stub helper cleanup — replace remaining hand-written executable
      stubs in shell-helper regression tests with the shared shell-script test helper.
  - June 17, 2026: started consolidating remaining direct `write_text`/`chmod` fake
    executable setup in shell-helper regression coverage.
  - June 17, 2026: reused `write_executable`, `copy_executable`, and `run_shell` across the
    common shell, splat wait-mode, Nerfstudio standalone asset, and build-context upload
    regressions so executable setup goes through the shared shell-test support.

- [x] MCP video indexer helper alias cleanup — removed the uppercase video-extract
      module alias and covered the direct helper handoff.

- [x] Kubernetes failure-log test AWS fake consolidation — replace repeated fake AWS
      recursive-copy scripts in failure-log tests with one shared shell-test helper.
  - June 17, 2026: started consolidating the duplicated fake `aws s3 cp --recursive` executable
    used by S3-backed Kubernetes failure-log regression tests.
  - June 17, 2026: moved the recursive S3 upload fake into `tests/shell_script_test_support.py`
    and reused it from the job wait, job check, MCP restart, and statefulset failure-log
    persistence tests.

- [x] Shell-test argv logger helper consolidation — replace repeated fake command argv-log
      executables with one shared shell-script test helper.
  - June 17, 2026: started consolidating pure argv-recording command doubles used by
    Kubernetes, rclone, and wrapper regression tests.
  - June 17, 2026: added `write_arg_logger_executable` to the shared shell-script test support
    and reused it across rclone, manual CronJob, splat helper, GPU preflight, and failure-log
    wrapper regressions while leaving status-producing fakes local to their tests.

- [x] Sort-unsorted trigger test harness consolidation — move repeated trigger temp-repo,
      log/bin, and fixed-date setup into the shared sort-unsorted launch test support.
  - June 17, 2026: started consolidating the repeated manual sorter trigger test setup that
    stages the temp repo, creates log/bin directories, and installs the fixed `date` command
    double.
  - June 17, 2026: added a shared sort-unsorted trigger harness with the fixed trigger run ID
    and trigger PATH environment setup, then reused it across the manual sorter trigger
    regression tests while leaving each test's kubectl behavior local.

- [x] Sort-unsorted trigger kubectl fake consolidation — move repeated manual-trigger kubectl
      command-double behavior into the shared sort-unsorted launch test support.
  - June 17, 2026: started consolidating the duplicated manual sorter trigger kubectl fakes
    that log invocations and simulate configmap staging, manifest apply, pod lookup, log
    streaming, and final Job lookup.
  - June 17, 2026: moved the shared manual trigger kubectl fake into
    `tests/sort_unsorted_launch_support.py` with explicit success, manifest-capture, and
    configmap-failure modes, leaving the trigger tests to declare only the scenario-specific
    behavior.

- [x] Map macOS WebDAV port-forward fallback removal — remove the retired local WebDAV tunnel
      option now that report access uses the persistent `ihv-dagster-webdav` endpoint.
  - June 17, 2026: removed the `MAP_DAGSTER_PVC_WEBDAV_*` local tunnel option from the macOS
    map LaunchAgent installer and runtime wrapper. Local report access now uses only the rclone
    mount pointed at the persistent `ihv-dagster-webdav` endpoint, and the map README no longer
    documents a local WebDAV port-forward fallback.

- [x] MCP HTTP request alias cleanup — remove undocumented `/search` query-field aliases and
      keep the HTTP wrapper on canonical request fields.
  - June 16, 2026: simplified `mcp/src/ihv/mcp_server_http.py` so HTTP requests read only
    canonical field names (`query`, `top_k`, and `id`) from query params or JSON bodies.
    Removed the generic alias parser and added focused coverage that `q` and POST `text` no
    longer map to `/search` input.

- [x] KMZ malformed placemark text fallback removal — remove the regex/text fallback from KMZ
      normalization and require the sanitized XML path.
  - June 16, 2026: removed `GIS/kmz/kmz_placemark_text_normalization.py`, dropped the
    parse-error fallback from `GIS/kmz/normalize_ihv_kmz.py`, and trimmed the now-unused raw
    placemark regex helpers from `GIS/kmz/kml_text_helpers.py`. The normalizer now rejects
    malformed `doc.kml` after sanitizer cleanup, matching the sensor-sheet KMZ parser behavior.

- [x] MCP retrieval query fallback cleanup — remove the broad unfiltered retry path from vector
      search and keep filtered retrieval failure handling explicit.
  - June 16, 2026: removed the private Qdrant query fallback helper from
    `mcp/src/ihv/retrieval_runtime.py` so hierarchical retrieval performs one scoped vector
    query and returns empty results on query failure instead of broadening to an unfiltered
    search. Added focused runtime coverage for the single-query success and failure paths.

- [x] Storage S3 mount default helper cleanup — centralize the local S3 mount default path used
      by Make, mount, unmount, and macOS LaunchAgent scripts.
  - June 16, 2026: moved the bucket-aware local S3 mount default into
    `storage/scripts/s3_mount_paths.sh` and reused it from Make, mount, unmount, installer, and
    LaunchAgent wrapper paths while preserving explicit mount-path overrides. Added regression
    coverage for the stable macOS `/Volumes/ihv-s3` default and Linux bucket-scoped default.

- [x] Map ingestion JSON report writer cleanup — replace repeated hand-written JSON report file
      writes with the repo shared JSON helper while preserving output formatting.
  - June 16, 2026: replaced repeated map-ingestion report/artifact JSON file writes in the CLI,
    Dagster payloads, sorted/unsorted reports, production stage reports, review-table
    artifacts, review actions, and sorting approval manifests with
    `scripts.json_helpers.write_json`. Remaining `json.dumps` uses in `map/ingestion` are
    stdout output, JSONL audit append, compact review-cell encoding, or load/deep-copy logic.
  - June 16, 2026: refreshed the live `map-dagster-ingestion-code` ConfigMap and rolled the
    webserver; the running webserver imports the updated helpers. The daemon rollout is still
    blocked by the existing image pull on `gp-argo.usd.edu`, with the replacement pod stuck in
    `ContainerCreating` before Python startup.

- [x] Map catalog store factory cleanup — consolidate duplicated local/live catalog-store
      selection used by the CLI and Dagster payload helpers.
  - June 16, 2026: moved local/live catalog backend selection into
    `map.ingestion.store.catalog_store_from_settings` and `catalog_store_from_config`. The CLI
    and Dagster payload helpers now use the same factory, removing duplicate
    `LiveCatalogStore.from_env()` initialization paths.

- [x] Map Dagster config-schema helper cleanup — replace duplicate Dagster config-schema
      builders in definition modules with one shared helper.
  - June 16, 2026: moved duplicate `_field`/`_config_schema` helpers from `dagster_defs.py` and
    `dagster_production_assets.py` into
    `map.ingestion.dagster_schema.config_schema_from_defaults`. The definitions module no
    longer imports Dagster `Field` directly, and both Dagster definition modules stay under 500
    lines.

- [x] Map ingestion CLI report-output cleanup — replace repeated JSON output write blocks in
      report-style CLI commands with one shared helper while preserving command payloads.
  - June 16, 2026: replaced eight repeated report-output write blocks in `map.ingestion.cli`
    with shared `_report_cli_result` and `_json_output_result` helpers. The report-style
    commands keep their existing output/no-output payload shapes, and `cli.py` dropped from 485
    to 439 lines.

- [x] Map Dagster result module split — move cluster-smoke and production-result aggregation
      out of the report payload helper so execution helpers and summary builders have separate
      owners.
  - June 16, 2026: moved cluster-smoke preview/result assembly and production pipeline result
    aggregation into `map.ingestion.dagster_pipeline_results`, leaving
    `dagster_asset_payloads.py` focused on report execution and artifact payloads. The payload
    helper dropped from 473 to 296 lines, and the new result owner is 200 lines.

- [x] Map Dagster run-config module split — move Dagster run-config builders out of the
      defaults module so environment defaults and job launch config have separate owners.
  - June 16, 2026: moved the zero-config job launch builders into
    `map.ingestion.dagster_run_config`, leaving `dagster_config.py` focused on environment
    defaults. Updated Dagster definitions, production-asset defaults, tests, and the map README
    to use the new run-config owner; `dagster_config.py` dropped from 516 to 256 lines and the
    new run-config owner is 281 lines.

- [x] Map Dagster production asset module split — move the numbered production-pipeline asset
      declarations out of the oversized Dagster entrypoint while keeping `dagster_defs.py` as
      the public entrypoint.
  - June 16, 2026: moved `map_ingestion_00_start_here` and the numbered production pipeline
    assets into `map.ingestion.dagster_production_assets`, leaving `dagster_defs.py` focused on
    standalone assets, jobs, schedules, and the public `Definitions` entrypoint. Split the
    production Dagster regression coverage into `test_map_ingestion_dagster_production.py`;
    `dagster_defs.py`, the new production asset owner, and both touched Dagster test modules
    are now each under 500 lines. The later guidance and run-config splits resolved the
    follow-up Dagster helper hotspots.

- [x] Map Dagster guidance module split — move production sequence, start-here guide, and
      production preview rendering out of the oversized Dagster payload helper module.
  - June 16, 2026: moved production stage constants, standalone job guidance, start-here guide
    payload/markdown, and production preview renderers into `map.ingestion.dagster_guidance`.
    `dagster_asset_payloads.py` now focuses on execution/report payload helpers and dropped
    from 720 to 473 lines. The later run-config split resolved the remaining over-500 Dagster
    helper hotspot.

- [x] KMZ normalization test accessor cleanup — replaced hardcoded namespace lookups and local
      child-text helpers with shared KML tree accessors.

- [x] Block-label KMZ test accessor cleanup — replaced direct namespace lookups and child-text
      reads with shared KML tree accessors.

- [x] Sensor-label KMZ test accessor cleanup — replaced local XPath placemark lookup and nested
      style text reads with shared KML helpers.

- [x] Sensor-sheet KMZ placemark accessor cleanup — replaced production direct placemark
      namespace reads with shared KML tree helpers.

- [x] Field-capture KML accessor cleanup — replaced production direct namespace reads with
      shared KML tree helpers in schedule input parsing.

- [x] KMZ manual-label point accessor cleanup — replaced production direct Point/coordinates
      lookup with shared KML tree helpers.

- [x] KMZ polygon-ring accessor cleanup — replaced production direct polygon coordinate XPath
      with shared KML tree helpers.

- [x] KMZ placemark-normalization name accessor cleanup — replaced production direct
      container/name namespace checks with shared KML tree helpers.

- [x] KMZ style-helper child accessor cleanup — replaced production direct StyleMap and
      LabelStyle child reads with shared KML tree helpers.

- [x] KMZ label-style child accessor cleanup — replaced production direct Style child lookup
      with shared KML tree helpers.

- [x] KMZ presentation recolor accessor cleanup — replaced production direct
      IconStyle/LabelStyle lookups with shared KML tree helpers.

- [x] Sidecar GPS parser owner cleanup — removed duplicated CSV/GPX/SRT parser internals from
      map ingestion and reused the sorter parser owner.

- [x] Map spatial KML coordinate parser cleanup — removed the local KML coordinate parser and
      reused the shared GIS coordinate parser.

- [x] Map spatial geometry helper owner cleanup — removed duplicated map-ingestion
      point-in-polygon and nearest-distance geometry helpers now that sorter block geometry
      owns the shared implementation.

- [x] Sorter KML coordinate parser cleanup — removed duplicated sorter-side KML coordinate
      token parsing now that GIS coordinate parsing owns the shared helper.

- [x] Sorter KMZ source coordinate parser cleanup — removed duplicated KMZ extraction
      coordinate token counting and use the shared KML coordinate parser for polygon
      validation.

- [x] Presentation KMZ test lookup cleanup — replaced direct ElementTree folder and style
      lookups with shared KML tree/style helpers in presentation regression coverage.

- [x] Sensor-label KMZ test style-lookup cleanup — replaced local StyleMap lookup helpers with
      the shared KML style resolver in focused regression coverage.

- [x] Regression test owner-alias cleanup — removed redundant test-local aliases for
      field-capture and KMZ helper owner functions.

- [x] Device-map test-support reexport cleanup — removed the test-only support module that
      republished device-map owner helpers and imported canonical owners directly.

- [x] i360 embedded table summary owner import cleanup — removed the remaining builder/test
      module aliases and called embedded summary helpers directly.

- [x] Map-ingestion test module alias cleanup — removed redundant local module import aliases
      from focused ingestion/runtime regression tests.

- [x] Map Dagster definition schema cleanup — replaced repeated config-schema field
      construction with a shared helper and removed remaining Dagster test aliases.

- [x] Map Dagster run-config cleanup — centralized repeated validation and cluster-smoke config
      assembly behind shared Dagster config helpers.

- [x] Map Dagster report-option mapping cleanup — moved sorted metadata and unsorted intake
      report dataclass construction into focused payload helpers.

- [x] Map extractor-output config cleanup — moved sorted/unsorted extractor-output option
      normalization into the shared extractor-output owner.

- [x] Map scanned-file record cleanup — moved shared sorted/unsorted file-record assembly into
      the metadata report file helper owner.

- [x] Map sorted file-record options cleanup — replaced repeated sorted metadata file-record
      argument bundles with a typed internal options object.

- [x] Map unsorted set-record options cleanup — replaced repeated unsorted intake set-record
      argument bundles with a typed options object.

- [x] Map-ingestion unsorted-intake owner import cleanup — removed sibling-module call-throughs
      from unsorted intake report/set planning and called owner helpers directly.

- [x] Map-ingestion metadata-report helper import cleanup — removed helper-module imports from
      sorted/unsorted metadata report paths and called owner helpers directly.

- [x] Map-ingestion STAC helper owner import cleanup — removed helper-module imports from STAC
      search/serialization paths and called bbox/STAC owner helpers directly.

- [x] Sorter orchestration module alias cleanup — removed uppercase module aliases from sorter
      set discovery/processing orchestration and called owner helpers directly.

- [x] Sorter orchestration-support module alias cleanup — removed uppercase module aliases from
      sorter run setup/finalization helpers and called owner helpers directly.

- [x] Sorter CLI helper-loader alias cleanup — removed the tuple-returning
      `_load_sorter_helpers()` import shim and called sorter helper owners directly.

- [x] Embedded GPS sorter ExifTool alias cleanup — removed the local `sorter_exiftool_points`
      alias while preserving lazy sorter parser reuse.

- [x] Sorter scan-discovery source alias cleanup — removed the `SCAN_DISCOVERY_SOURCES` module
      alias and imported discovery source helpers directly.

- [x] Sorter GPS localization alias cleanup — removed small `LOCALIZATION` module aliases from
      GPS assignment helpers and imported the localization helpers directly.

- [x] Sorter reporting text alias cleanup — removed the `REPORTING_TEXT` module alias from
      sorter report output and imported the text renderer directly.

- [x] ThingsBoard variable-summary alias cleanup — removed the dashboard variable probe's local
      `summary_helpers` alias and called the summary owner directly.

- [x] Dashboard probe test-support reexport cleanup — removed the dashboard probe regression
      reexport module and imported owner helpers directly.

- [x] Dashboard service URL normalizer alias cleanup — removed generic `normalize_base_url`
      aliases from dashboard probes and tests.

- [x] Shared service URL helper privacy cleanup — removed the generic service URL normalizer as
      a public surface and keep callers on service-specific helpers.

- [x] Map ingestion media-classification alias cleanup — removed private `shared_*` aliases
      from unsorted intake metadata classification wrappers.

- [x] ThingsBoard dashboard-page loader alias cleanup — removed private
      `shared_fetch_dashboards` aliases from dashboard variable and import helpers.

- [x] ThingsBoard device-loader import alias cleanup — removed private `shared_*` import
      aliases now that the telemetry loader owns device session and attribute loading.

- [x] Device-health dashboard data-key owner cleanup — removed the local data-key wrapper and
      called the shared ThingsBoard metric data-key builder directly.

- [x] ThingsBoard attribute-loader key ownership cleanup — moved selected attribute-key
      fetching into the shared telemetry loader and removed local fetch wrappers.

- [x] Dashboard InfluxDB SSL-context owner cleanup — stopped exposing the shared TLS helper
      through probe modules and routed tests to the config-loading owner.

- [x] Device-map text-normalization owner cleanup — stopped exposing shared text-normalization
      helpers through the device-map generator and routed tests to the shared owner.

- [x] Dashboard coordinate wrapper cleanup — removed the dashboard compare script's local
      coordinate parser wrapper now that coordinate parsing has one shared owner.

- [x] Canonical coordinate wrapper cleanup — removed script-local canonical coordinate wrapper
      functions now that coordinate parsing has one shared owner.

- [x] KML coordinate parser consolidation — moved KML lon/lat coordinate text parsing into the
      shared coordinate helper and removed local KMZ label/sensor-sheet parsers.

- [x] KMZ manual-label override ownership — moved temporary label-anchor override extraction
      into the placement owner so rendering only owns generated label KML output.

- [x] KMZ label ring extraction consolidation — moved polygon outer-ring KML extraction into
      the label geometry owner so placement no longer depends on label rendering internals.

- [x] KMZ block-label style module split — moved block-label entry types and style XML
      generation out of the label rendering helper so placement and rendering share a dedicated
      style owner.

- [x] KMZ block-label placement module split — moved block-label placement constants and
      `collect_block_labels()` out of the KMZ rewrite script so the script owns orchestration
      and the helper owns placement policy.

- [x] KMZ placemark text-fallback module split — moved regex/text fallback placemark
      normalization out of the parsed KML normalizer and repointed the CLI/tests to the
      dedicated fallback owner.

- [x] KMZ style-helper module split — moved Style/StyleMap scaling, ID, clone, resolution, and
      pruning helpers out of the generic KML tree helper and repointed callers to the dedicated
      style helper owner.

- [x] KMZ named-child helper consolidation — centralized repeated visible-name KML child
      lookup/removal in shared tree helpers, then repointed presentation and block-label
      rendering callers.

- [x] KMZ style-selector scan consolidation — centralized repeated Style/StyleMap tree scans in
      shared iterator helpers, then repointed style ID generation, lookup, dependency, and
      pruning paths.

- [x] KMZ geometry predicate consolidation — centralized repeated KML point, multi-geometry,
      and polygon checks in shared tree helpers, then repointed KMZ normalization, export, and
      field-capture callers.

- [x] KMZ KML traversal helper consolidation — centralized repeated direct-child and descendant
      KML element scans in shared tree helpers, then repointed KMZ export, presentation,
      normalization, field-capture, and focused test callers.

- [x] KMZ placemark text-access consolidation — replaced remaining production KML placemark
      name/styleUrl direct ElementTree reads with shared helpers and aligned focused KMZ tests
      with those accessors.

- [x] KMZ style-child helper consolidation — centralized direct KML style child creation in
      `ensure_kml_child()` and reused it for block-label style generation, presentation
      recoloring, child text mutation, and label-scale setup.

- [x] KMZ label-scale helper consolidation — moved KML `LabelStyle/scale` parsing and mutation
      into the shared tree helper so sensor-label exports no longer carry local ElementTree
      scale setup code.

- [x] KML StyleMap resolver consolidation — moved normal-style StyleMap traversal into the
      shared KML tree helper and simplified field-capture style color parsing to consume a
      resolved Style selector.

- [x] KMZ visible-name helper consolidation — replaced repeated KML `<name>` ElementTree
      extraction in presentation-folder and block-label helpers with the shared
      `visible_name()` helper and reused `style_url_id()` for moved style references.

- [x] KMZ child-text helper consolidation — centralized direct KML child text creation in
      `set_child_text()` and reused it for placemark names/styles, label-style scales,
      presentation recoloring, and generated block-label KML.

- [x] KMZ root-container lookup consolidation — centralized KML root `Document` and
      Document-or-Folder container resolution in the shared tree helper and reused it across
      presentation, sensor/block export, and block-label update paths.

- [x] KMZ placemark accessor consolidation — added shared KML child-text and placemark
      style-url accessors, then repointed parsed KMZ placemark normalization away from local
      `find(...).text` and hardcoded namespace mutation.

- [x] KMZ recursive style-clone consolidation — moved StyleMap dependency recursion and clone
      cache handling into the shared KML tree helper while keeping sensor-label and
      presentation-specific clone ID policies local.

- [x] KMZ KML tree helper consolidation — centralized shared namespace constants, style-ID
      helpers, placemark setters, and style dependency pruning for KMZ export and presentation
      scripts.

- [x] KMZ test archive helper consolidation — replaced repeated tiny KMZ archive read/write
      setup and KML namespace constants across focused KMZ regression tests with shared test
      support.

- [x] KMZ style-selector clone consolidation — moved duplicated style clone/dependency remap
      mechanics into the shared KML tree helper while keeping script-specific naming and label
      scale policies local.

- [x] Sensor-sheet KMZ parser fallback removal — removed the malformed-KML regex placemark
      fallback so enrichment uses the canonical XML parser and reports parse errors directly.

- [x] Field-capture KML style helper consolidation — reused the shared KML namespace and style
      selector helpers for drone schedule style parsing instead of local lookup code.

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
