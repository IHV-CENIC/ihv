# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- thingsboard/chirpstack - matric sensor parsing; earthquake sensor; co2 6 transmit rate;
  EM300-DI pulse counter; add uv sensor to thingsboard from chirpstack;

## Pending Tasks

- [x] Move sorter routing detail report sections out of the final renderer.
  - Evidence: `scripts/ihv_sorter/reporting.py` still formats routing notes, GPS warnings,
    nearest-unknown GPS hints, waypoint status, and start/end position lines inline even though
    `scripts/ihv_sorter/report_sections.py` owns lower-level plaintext report sections.
  - Completed: moved routing-detail, nearest-unknown, waypoint, and start/end position line
    builders into `report_sections`, reduced `reporting.py` to final report composition, and
    repointed section-specific rendering tests at the section owner.

- [x] Narrow sorter plaintext reporting to the final renderer.
  - Evidence: `scripts/ihv_sorter/reporting.py` imports and reexports lower-level section
    helpers that already live in `scripts/ihv_sorter/report_sections.py`, and section-helper
    tests still call them through the wrapper instead of the owner module.
  - Completed: narrowed `reporting.py` to complete set-report line rendering, pointed it at
    `report_sections` as the subsection owner, removed the section-helper exports from
    `__all__`, and updated rendering tests to call section helpers through their owner module.

- [x] Consolidate sorter set-completion progress bookkeeping.
  - Evidence: `scripts/ihv_sorter/orchestration.py` repeats processed-set increment,
    `current_file` clearing, and `processing_sets` progress writes across successful,
    reused, and failed set-report paths; one helper keeps the progress contract in one place.
  - Completed: added `mark_set_processed` and routed successful, reused, and failed set-report
    paths through it so the processed-set counter, current-file reset, optional current-set
    label, and `processing_sets` heartbeat write stay in one orchestration helper.

- [x] Split sorter reused and failed set reporting paths out of the processing loop.
  - Evidence: `scripts/ihv_sorter/orchestration.py` keeps fresh processing, previous-report
    reuse append/progress bookkeeping, failed-record creation, report appends, and failure
    progress writes inside `process_discovered_sets`; extracting the reused/failed append paths
    keeps the loop focused on flow control.
  - Completed: added `append_reused_set_report` and `append_failed_set_report`, moved reused
    record appends, failed-record creation, and progress updates into those helpers, and left
    `process_discovered_sets` focused on reuse detection, fresh processing, and exception flow.

- [x] Bundle sorter GPS assignment settings for set orchestration.
  - Evidence: `scripts/ihv_sorter/gps_assignment_sets.py`, `scripts/ihv_sorter/orchestration.py`,
    and `scripts/ihv_sorter/sort_unsorted_media_by_block.py` pass the same S3, polygon,
    ExifTool, sampling, bounds, and folder metadata-overlay fields through long argument lists;
    a typed settings object keeps assignment configuration in one contract.
  - Completed: added `GpsAssignmentSettings`, changed folder/non-folder/set assignment helpers
    to consume the settings bundle, collapsed `SorterSetProcessingRequest` to a single GPS
    settings field, and repointed the CLI plus orchestration regression tests.

- [x] Split sorter GPS assignment projection helpers out of set orchestration.
  - Evidence: `scripts/ihv_sorter/gps_assignment_sets.py` owns folder/non-folder set
    orchestration plus folder-sidecar loading, sidecar point-to-file alignment, and sparse
    sampled-assignment projection; moving the projection helpers to a focused owner keeps set
    orchestration centered on strategy selection and progress reporting.
  - Completed: added `scripts.ihv_sorter.gps_assignment_projection`, moved folder-sidecar
    loading, sidecar point-to-file assignment, and sampled-assignment expansion there,
    repointed set orchestration and focused tests, and updated the per-file assignment
    docstring to point at the projection owner.

- [x] Split sorter report payload assembly out of reporting I/O.
  - Evidence: `scripts/ihv_sorter/reporting_io.py` owns heartbeat writes, plaintext report
    writes, JSON file emission, previous-report timestamp extraction, discrepancy-note
    collection, and pure JSON payload assembly; moving the pure payload helpers to a focused
    owner keeps filesystem I/O separate from report-shape construction.
  - Completed: added `scripts.ihv_sorter.reporting_payload`, moved previous-report timestamp
    extraction, discrepancy-note collection, and JSON report payload construction there,
    repointed orchestration and payload tests, and kept `reporting_io` focused on progress,
    plaintext, and JSON file writes.

- [x] Split sorter KML distance helpers out of block hit lookup.
  - Evidence: `scripts/ihv_sorter/kml_blocks.py` owns point-in-polygon lookup, block hit
    counting, deterministic count ranking, haversine distance calculation, and nearest-block
    review helpers; moving distance and nearest-block helpers to a focused geometry-distance
    owner keeps block hit lookup narrower.
  - Completed: added `scripts.ihv_sorter.kml_distance`, moved haversine and nearest-block
    helpers there, repointed sorter/map/GIS callers, added focused distance tests, and updated
    the sorter README package map.

- [x] Split sorter discovery media grouping out of discovery entrypoints.
  - Evidence: `scripts/ihv_sorter/scan_discovery.py` owns the local/S3 discovery entrypoints
    plus `find`-based media collection, S3-key media-path filtering, source media grouping,
    folder grouping, and the drone set-builder adapter; moving those reusable grouping helpers
    to a focused owner keeps the entrypoints centered on source traversal and limit handling.
  - Completed: added `scripts.ihv_sorter.scan_discovery_media`, moved media collection,
    S3-key media-path filtering, source/folder grouping, and the drone set-builder adapter
    there, repointed the local/S3 discovery entrypoints, added focused grouping tests, and
    updated the sorter README package map.

- [x] Split sorter inventory report helpers out of snapshot scanning.
  - Evidence: `scripts/ihv_sorter/scan_inventory.py` owns local/S3 snapshot creation plus
    JSON report loading, inventory summary counts, tree construction, and scan diffs; moving
    the report-facing helpers to a focused owner keeps snapshot scanning narrower.
  - Completed: added `scripts.ihv_sorter.scan_inventory_reports`, moved previous-report
    loading, inventory counts, tree payload construction, scan diffing, and change
    descriptions there, repointed sorter orchestration and CLI imports, added focused report
    helper tests, and updated the sorter README package map.

- [x] Split sorter set-reuse inventory fingerprints out of reuse policy.
  - Evidence: `scripts/ihv_sorter/set_reuse.py` owns prior-report reuse decisions plus
    inventory path indexing, relevant-path discovery, and fingerprint comparison; moving the
    inventory helpers to a focused owner keeps reuse policy centered on when a previous set
    record can be copied.
  - Completed: added `scripts.ihv_sorter.set_reuse_inventory`, moved inventory normalization,
    path indexing, relevant-path discovery, set fingerprint construction, and fingerprint
    comparison there, repointed sorter orchestration and tests, and added focused inventory
    fingerprint tests.

- [x] Split sorted-alignment target matching out of the planner.
  - Evidence: `storage/scripts/align_local_sorted_to_s3_planning.py` still owns move-plan
    assembly plus prefix matching, case-normalized path comparison, and S3 target candidate
    scoring; those matching helpers can move to a focused owner while the planner stays about
    emitting `MovePlan` actions and audit CSV output.
  - Completed: added `storage/scripts/align_local_sorted_to_s3_matching.py`, moved prefix
    lookup, normalized path comparison, and S3 candidate scoring there, repointed the planner,
    added focused matching tests, and updated the storage README helper-copy list.

- [x] Move sorter set-level GPS projection helpers out of per-file assignment.
  - Evidence: `scripts/ihv_sorter/gps_assignment.py` owns per-file sidecar/ExifTool
    assignment plus `expand_sampled_assignments` and `assign_folder_files_from_sidecar`, but
    those projection helpers are only consumed by `gps_assignment_sets.py`; moving them to the
    set-level owner keeps per-file assignment narrower.
  - Completed: moved `expand_sampled_assignments` and `assign_folder_files_from_sidecar` into
    `scripts.ihv_sorter.gps_assignment_sets`, repointed set orchestration to local helpers,
    narrowed `gps_assignment` to per-file assignment, and added focused set-helper tests.

- [x] Split GPS point sampling helpers out of sidecar parsing.
  - Evidence: `scripts/ihv_sorter/gps_parsing.py` owns GPX/CSV/SRT sidecar text parsing,
    coordinate coercion, endpoint-preserving point sampling, percent-interval sampling, and
    file-to-point alignment; the generic sampling helpers are used by sorter assignment,
    ExifTool parsing, and map ingestion and can move to a focused owner.
  - Completed: added `scripts.ihv_sorter.gps_sampling`, moved endpoint-preserving sampling,
    percent-interval sampling, even-index sampling, and file/point alignment there, repointed
    sorter plus map-ingestion callers, and added focused sampling tests.

- [x] Split sorted-alignment folder-structure parsing out of inventory loading.
  - Evidence: `storage/scripts/align_local_sorted_to_s3_inventory.py` still owns live local
    scanning, S3 object listing, and macOS-style `folder_structure.txt` parsing in one module;
    captured folder-structure parsing can move to a focused helper while the CLI selects the
    local inventory source explicitly.
  - Completed: added `storage/scripts/align_local_sorted_to_s3_folder_structure.py`, moved
    captured tree parsing there, removed the mixed `load_local_entries` dispatcher, updated
    the CLI to choose live scan versus captured structure directly, split parser tests from
    planning tests, and updated the storage README helper-copy list.

- [x] Split sorted-alignment report prefix parsing out of inventory loading.
  - Evidence: `storage/scripts/align_local_sorted_to_s3_inventory.py` owns local tree
    scanning, S3 object listing, captured folder-structure parsing, and sorted mismatch
    report `PrefixMove` extraction in one module; report-derived prefix moves can move to a
    focused helper while inventory loading stays about object entries.
  - Completed: added `storage/scripts/align_local_sorted_to_s3_report.py`, moved
    `PrefixMove` parsing and report URI validation there, repointed the CLI and planner, split
    report tests from inventory tests, and updated the storage README helper-copy list.

- [x] Split sorted-storage alignment execution out of the planner.
  - Evidence: `storage/scripts/align_local_sorted_to_s3_planning.py` owns pure
    local-vs-S3 plan decisions, CSV/count audit helpers, duplicate removal, filesystem moves,
    and empty-directory pruning in one module; move/delete/prune side effects can live in a
    focused execution helper while planning stays deterministic.
  - Completed: added `storage/scripts/align_local_sorted_to_s3_execution.py`, moved
    apply/move/prune side effects there, repointed the CLI, split execution tests from
    planning tests, and updated the storage README helper-copy list.

- [x] Split sensor-sheet inventory matching policy from workbook loading.
  - Evidence: `GIS/scripts/enrich_sensor_sheet_inventory.py` owns inventory workbook loading,
    default device descriptions, row matching, row overlays, synthetic missing-row creation,
    and final row merging in one 421-line module; matching and merge policy can move to a
    focused owner while workbook loading stays with inventory records.
  - Completed: added `GIS.scripts.enrich_sensor_sheet_inventory_matching`, moved row
    matching, row overlays, missing-row creation, and inventory merge policy there, and
    repointed the sensor-sheet enrich path plus focused tests.

- [x] Split review-action copy report helpers out of the executor.
  - Evidence: `map/ingestion/review_action_copy_move.py` now consumes grouped work from
    `review_action_copy_groups`, but it still owns copy/delete execution plus operation result
    row construction and summary count aggregation; the report helpers can move to a focused
    owner without changing the public copy/move report envelope.
  - Completed: added `map.ingestion.review_action_copy_report`, moved copy result rows and
    copy/move summary counts there, and covered the extracted report contract with focused
    tests plus the public copy/tagging execution regressions.

- [x] Split review-action copy grouping policy out of the executor.
  - Evidence: `map/ingestion/review_action_copy_move.py` owns copy execution, source deletion,
    report summaries, source-key grouping, and same-size duplicate-destination allowance in
    one module; grouping policy can move to a focused owner while the executor consumes grouped
    work.
  - Completed: added `map.ingestion.review_action_copy_groups`, moved source-key grouping and
    duplicate-destination allowance there, and covered the policy with focused tests plus the
    existing public copy/tagging execution regressions.

- [x] Move spatial best-fit review helpers into their policy owner.
  - Evidence: `map/ingestion/spatial_best_fit.py` owns route-vs-field best-fit analysis and
    confidence labels, but `map/ingestion/spatial_assignment.py` still owns the suggestion and
    weak-route predicate used to interpret those best-fit payloads.
  - Completed: moved the suggestion and weak-route predicate into
    `map.ingestion.spatial_best_fit`, repointed assignment decisions to that owner, and added
    focused best-fit policy tests.

- [x] Remove checked-in local sorted-storage alignment artifacts.
  - Evidence: `storage/scripts/align_local_sorted_to_s3_moves.sh` and
    `storage/scripts/align_local_sorted_to_s3_moves.csv` are generated outputs totaling over
    13k lines; the Python planner and shell renderer already regenerate timestamped move
    scripts and plan CSVs when needed.
  - Completed: deleted the checked-in generated script/CSV pair and ignored future generated
    sorted-alignment shell, CSV, and plan JSON artifacts.
