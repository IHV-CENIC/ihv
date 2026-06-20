# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Pending Tasks

- [x] centralize map-ingestion review-table cell helpers.
  - Completed 2026-06-20: moved repeated compact JSON and Markdown cell rendering out of
    review-table row builders into one documented helper owner.

- [x] centralize map-ingestion optional stripped text helpers.
  - Completed 2026-06-20: moved repeated non-empty stripped text normalization onto the
    existing documented map-ingestion value helper owner.

- [x] centralize map-ingestion prefix-tail helpers.
  - Completed 2026-06-20: moved derivative-output prefix tail assembly onto the existing
    documented map-ingestion prefix helper owner.

- [x] centralize map-ingestion stripped text helpers.
  - Completed 2026-06-20: moved repeated optional-value string stripping out of report planning
    modules and into the existing map-ingestion value helper.

- [x] centralize map-ingestion report S3 URI helpers.
  - Completed 2026-06-20: moved repeated bucket/path-to-S3 URI formatting out of report
    planning modules that already fall back to the raw path when no bucket is known.

- [x] centralize map-ingestion report source metadata helpers.
  - Completed 2026-06-20: routed remaining report-source metadata copies through the documented
    map-ingestion report helper used by Dagster previews and review-table output.

- [x] centralize map-ingestion report source bucket helpers.
  - Completed 2026-06-20: moved repeated `report["source"]["bucket"]` extraction into the
    documented map-ingestion report helper shared by planning and registration stages.

- [x] centralize map-ingestion sorted-copy file suffix helpers.
  - Completed 2026-06-20: moved repeated sorted-copy destination suffix trimming into the
    documented map-ingestion report-set helper shared by storage-location and approval
    operation builders.

- [x] centralize map-ingestion report-set identity helpers.
  - Completed 2026-06-20: moved repeated `set_id`, `relative_set_path`, skipped-set identity,
    review IDs, and relative-path set-name extraction into a documented map-ingestion helper.

- [x] centralize map-ingestion sorting-candidate review payload helpers.
  - Completed 2026-06-20: moved repeated sorting-candidate review fields and mutable
    operator-review candidate access into the documented map-ingestion helper.

- [x] centralize map-ingestion sorting-candidate readiness helpers.
  - Completed 2026-06-20: moved repeated ready-status checks, status serialization, and
    `sorting_candidate_not_ready` skip reasons into a documented map-ingestion helper shared by
    production stage code.

- [x] deploy updates to cluster and verify functionality.
  - Completed 2026-06-20: refreshed Dagster and sorter ConfigMaps, added the missing GIS KMZ
    package wiring, restarted Dagster, and verified the live import smoke plus sorter CronJob
    assets.

- [x] centralize sorter unknown GPS assignment payloads.
  - Completed 2026-06-20: moved repeated UNKNOWN block assignment construction and
    nearest-block field expansion into one documented sorter GPS assignment helper.

- [x] centralize map spatial review assignment payloads.
  - Completed 2026-06-20: routed all map GPS needs-review assignment branches through one
    documented payload helper while preserving existing methods, reasons, and report fields.

- [x] centralize map spatial multi-block review payloads.
  - Completed 2026-06-20: moved repeated spatial-assignment multi-block review payload
    construction behind one documented map helper and shared block-count serialization helper.

- [x] centralize sorter nearest-block display payloads.
  - Completed 2026-06-20: moved repeated closest-block scan and nearest-block chunk payload
    construction into shared sorter set-report record helpers.

- [x] centralize sorter block-mix display ordering.
  - Completed 2026-06-20: replaced the remaining direct block-count display sort with the
    shared sorter KML block ranking helper.

- [x] centralize sorter/map block-hit ordering.
  - Completed 2026-06-20: moved deterministic per-point block-hit label ordering into the
    shared KML block helper used by sorter assignment and map point-hit counting.

- [x] centralize sorter unknown-block label.
  - Completed 2026-06-20: moved repeated sorter `UNKNOWN` block-label literals onto the shared
    KML block helper used by assignment and reports.

- [x] centralize sorter/map block-count ranking.
  - Completed 2026-06-20: moved repeated GPS block-count assignment ordering into the shared
    sorter KML block helper used by map assignment and sorter reports.

- [x] centralize sorter KML polygon loading through map spatial parser.
  - Completed 2026-06-20: removed the sorter-local KML directory parser and pointed sorter/GIS
    block-loading call sites at the map spatial KML parser already used by ingestion.

- [x] centralize spatial record candidate assembly.
  - Completed 2026-06-20: moved repeated spatial-record candidate payload assembly onto the map
    spatial-geometry owner.

- [x] centralize spatial record asset ID suffixes.
  - Completed 2026-06-20: moved capture-path, GPS-point, and footprint spatial asset ID
    suffixes onto one documented map spatial-geometry helper.

- [x] centralize capture-path route ID construction.
  - Completed 2026-06-20: moved repeated capture-path route/spatial asset ID construction into
    the map spatial-geometry owner shared by classifier and spatial-record output.

- [x] centralize spatial-classifier capture geometry point extraction.
  - Completed 2026-06-20: moved private capture-geometry coordinate extraction into the map
    spatial-geometry owner used by spatial classification.

- [x] centralize spatial assignment candidate block eligibility.
  - Completed 2026-06-20: moved duplicated high/medium confidence block-id eligibility checks
    onto the map spatial-assignment owner used by intake and classifier flows.

- [x] centralize sorter/map GPS block-hit counting.
  - Completed 2026-06-20: moved repeated GPS point-to-block count loops into the sorter-owned
    KML block helpers shared by standalone sorting and map spatial assignment.

- [x] centralize map-ingestion valid GPS point normalization.
  - Completed 2026-06-20: moved repeated WGS-84 GPS point bounds filtering into a documented
    map-ingestion spatial point helper shared by assignment and capture-geometry builders.

- [x] centralize sorter/map KML coordinate-ring extraction.
  - Completed 2026-06-20: moved duplicated sorter and map KML coordinate-ring scans onto a
    shared documented KML tree helper without changing block-label behavior.

- [x] centralize ThingsBoard variable-summary global value aggregation.
  - Completed 2026-06-20: moved global alias and data-key aggregation onto documented helpers
    that reuse the canonical data-key bucket list.

- [x] centralize ThingsBoard variable-summary string-field collection.
  - Completed 2026-06-20: moved repeated nested JSON string-field scans into documented helpers
    used by widget-title, target-dashboard, and alias-reference summaries.

- [x] centralize ThingsBoard variable-summary data-key collection.
  - Completed 2026-06-20: moved data-key list discovery and ThingsBoard type bucketing into
    documented helpers for the variable summary renderer.

- [x] centralize ThingsBoard variable-summary dashboard section rendering.
  - Completed 2026-06-20: moved per-dashboard Markdown section rendering out of the top-level
    variables renderer.

- [x] centralize ThingsBoard variable-summary Markdown list rendering.
  - Completed 2026-06-20: replaced repeated backtick-list rendering for global and
    per-dashboard values with documented Markdown helper functions.

- [x] centralize ThingsBoard variable-summary JSON object traversal.
  - Completed 2026-06-20: replaced repeated JSON flatten/type-check loops with a documented
    object iterator for dashboard alias, data-key, widget, and target summaries.

- [x] centralize sensor inventory unique fallback matches.
  - Completed 2026-06-19: moved EUI-suffix and placeholder-family fallback matching out of the
    main inventory matcher.

- [x] centralize sensor inventory row-name match candidates.
  - Completed 2026-06-19: moved normalized row-name candidate construction out of the inventory
    matcher.

- [x] centralize sensor inventory record construction.
  - Completed 2026-06-19: moved inventory record shaping out of the workbook row loop.

- [x] centralize sensor inventory device description rules.
  - Completed 2026-06-19: replaced the hard-coded prefix cascade with documented description
    rules for known LoRaWAN sensor families.

- [x] type device-health metric definitions.
  - Completed 2026-06-19: replaced string-indexed metric dictionaries with a documented frozen
    dataclass.

- [x] collapse device-health metric widget render arguments.
  - Completed 2026-06-19: replaced the device-health metric widget render argument list with a
    typed render request object.

- [x] type generated ThingsBoard device-health metric selections.
  - Completed 2026-06-19: replaced raw device/key tuple handoff with a documented selection
    object.

- [x] collapse grouped ThingsBoard metric widget render arguments.
  - Completed 2026-06-19: replaced the long grouped metric widget render argument list with a
    typed render request object.

- [x] centralize grouped ThingsBoard metric telemetry definitions.
  - Completed 2026-06-19: replaced duplicated matric/CO2 metric detection and data-key
    rendering literals with a shared metric-key specification registry.

- [x] centralize generated ThingsBoard export preparation.
  - Completed 2026-06-19: moved repeated template copy, title/name setup, configuration
    validation, and metadata configuration into the shared generated-dashboard helper.

- [x] centralize generated ThingsBoard timeseries widget config cloning.
  - Completed 2026-06-19: moved repeated widget shell cloning, config validation, and
    timeseries settings setup into the shared chart-widget helper.

- [x] centralize generated ThingsBoard widget-map replacement.
  - Completed 2026-06-19: moved final dashboard widget-map and main-layout replacement into the
    shared generated-dashboard helper.

- [x] centralize generated ThingsBoard chart template extraction.
  - Completed 2026-06-19: moved repeated template widget, layout, datasource, and data-key
    extraction into the shared generated-dashboard helper.

- [x] promote shared ThingsBoard object-field validation helper.
  - Completed 2026-06-19: replaced the cross-module private `_required_mapping` dependency with
    a documented shared helper for object-shaped dashboard fields.

- [x] split generated ThingsBoard dashboard mutation helpers out of export readers.
  - Completed 2026-06-19: moved generated dashboard metadata and layout-section mutation
    helpers into a dedicated module so export reader helpers stay under the split threshold.

- [x] centralize generated ThingsBoard dashboard metadata setup.
  - Completed 2026-06-19: moved generated dashboard descriptions, default-state names, and
    optional entity-selector settings into the shared dashboard helper.

- [x] centralize grouped ThingsBoard metric dashboard group-key rendering.
  - Completed 2026-06-19: collapsed slope and block metric dashboard render loops around a
    shared group-key normalization helper.

- [x] centralize generated ThingsBoard layout-cell cloning.
  - Completed 2026-06-19: moved template layout-cell cloning and generated grid placement into
    the shared ThingsBoard chart-widget helper.

- thingsboard/chirpstack - matric sensor parsing; earthquake sensor; co2 6 transmit rate;
  EM300-DI pulse counter; add uv sensor to thingsboard from chirpstack;

- [x] audit tmp/ for code/artifacts that should be promoted to to appropriate subfolders and
      documented in their relevant README; delete any orphaned or one-off code/artifacts that
      are no longer needed; ensure that all promoted files have clear docstrings and usage
      instructions, and that they are well-organized within their directories for easy
      discovery and reuse; this will help maintain a clean and efficient codebase, making it
      easier for developers to find and use helpful utilities without cluttering the tmp/
      directory with long-term scripts; the goal is to clear out the tmp/ directory while
      preserving and promoting any valuable code or artifacts to their proper places in the
      project structure.
