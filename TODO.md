<!-- working-on: Identify all opportunities to simplify/refactor/remove redundant/overlapping functions across the codebase. -->

# TODO — Implement the README plan

\*\*\*\*DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH\*\*

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO CHUNKS TO AVOID LINT ERRORS\*\*

\*\*\*\*IF YOU HAVE ERRORS AFTER EDITS, INCREMENTAL FIXES NOT BIG ONES\*\*

\*\*\*\*NEVER USE SLEEP COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

---

## Pending Tasks

- [/] Identify all opportunities to simplify/refactor/remove redundant/overlapping functions
  across the codebase (include tests and dev tools/scripts) to reduce complexity and improve
  maintainability; update callsites to the new simplified flow and remove the old code,
  including any related tests, without creating/preserving fallbacks/shims/aliases/wrappers for
  removed/consolidated functions; Split modules >500 lines; small refactors have largely been
  exhausted, and existing ones are likely due to complexity boundaries; focus on larger
  refactors that may touch multiple files/modules; include css, tests and dev tools/scripts;
  prioritize larger refactors that touch multiple files/modules for maximum impact; consider
  complexity implications when deciding whether to inline small helpers, try to combine related
  ones, or split large ones; ensure that all refactors are well-tested and that the test suite
  remains comprehensive and robust throughout the process; update documentation to reflect the
  new code structure and any changes in functionality or usage patterns; this is a major effort
  that may require multiple passes and careful attention to detail to ensure a clean, modern
  codebase without legacy artifacts.
  - [/] code quality audit - goal is to ensure there are no
    legacy/compatibility/migration/fallback shims/surfaces in the codebase and everything is
    aligned directly; update stale references to proper locations and cleanup deprecated code;
    if there is any legacy/compatibility code that cannot be removed immediately, clearly mark
    it as such and document the plan for its removal; if there are any references to
    legacy/compatibility code in documentation, update it to reflect the current state and
    remove any mentions of legacy/compatibility code; ensure that all documentation is
    up-to-date and accurately reflects the current implementation; tests that rely on
    legacy/compatibility code should be updated to use the modern implementation, and any tests
    that are no longer relevant due to the removal of legacy/compatibility code should be
    removed; this audit should be thorough and systematic, covering all code, documentation,
    and tests to ensure that there are no lingering references to legacy/compatibility code and
    that the project is fully aligned with the modern implementation.
  - [/] redundant/overlapping functions across the codebase; update callsites to the new
    simplified flows and remove the old code, including any related tests, without
    creating/preserving fallbacks/shims/aliases/wrappers for removed/consolidated code;
    identify all opportunities to simplify/refactor/remove redundant/overlapping functions
    across the codebase if they reduce complexity and improve maintainability especially in
    areas that have grown organically without refactoring; update callsites to the new
    simplified flow and remove the old code, including any related tests, without
    creating/preserving fallbacks or shims for removed/consolidated functions; prioritize
    larger refactors that touch multiple files/modules for maximum impact; consider complexity
    implications when deciding whether to inline small helpers, try to combine related ones, or
    split large ones; ensure that all refactors are well-tested and that the test suite remains
    comprehensive and robust throughout the process; update documentation to reflect the new
    code structure and any changes in functionality or usage patterns; this is a major effort
    that may require multiple passes and careful attention to detail to ensure a clean, modern
    codebase without legacy artifacts; this will be a long and ongoing effort, but it is
    essential for improving the maintainability and quality of the project; do not rush this
    process, take the time to thoroughly review and test each refactor to ensure that it is
    successful and does not introduce new issues; don't skip refactors just because they are
    large or touch multiple modules - these are often the most valuable opportunities for
    improvement, so approach them methodically and with a focus on quality and maintainability.
    - [x] sorter AWS CLI helper split - remove the duplicate endpoint-aware AWS CLI
          base-command builder from `scripts/ihv_sorter/gps_localization.py` and route S3
          download helpers through the existing shared helper in
          `scripts/ihv_sorter/runtime.py` while preserving the current sorter S3 download
          command contract (`4 passed`).
      - No new placeholder hits were introduced in `scripts/ihv_sorter/gps_localization.py` or
        `tests/test_sort_unsorted_media_main_flow.py`.
    - [x] sorter S3 sidecar parser dispatch split - remove the duplicate suffix-based
          GPX/CSV/SRT parser dispatch from `scripts/ihv_sorter/gps_localization.py` and route
          S3 sidecar parsing through the shared `parse_points_file(...)` helper in
          `scripts/ihv_sorter/gps_parsing.py` while preserving candidate ordering and
          sidecar-download cleanup behavior (`5 passed`).
      - No new placeholder hits were introduced in `scripts/ihv_sorter/gps_localization.py` or
        `tests/test_sort_unsorted_media_main_flow.py`.
    - [x] retrieval search-candidate builder split - move the repeated vector-hit and BM25
          candidate dict assembly in `mcp/src/ihv/retrieval_runtime.py` behind one typed shared
          helper while preserving the current search ranking and result payload contracts
          (`4 passed`).
      - No new placeholder hits were introduced in `mcp/src/ihv/retrieval_runtime.py` or
        `tests/test_retrieval_runtime.py`.
    - [x] indexer config-builder factory split - remove the repeated
          `_build_current_config(...)` closures from the paper, code, image, and video indexers
          by routing them through one shared builder factory in
          `mcp/src/ihv/indexing_runtime.py` while preserving the current persisted index-config
          contracts (`7 passed`).
      - No new placeholder hits were introduced in `mcp/src/ihv/indexing_runtime.py`,
        `mcp/src/ihv/indexer.py`, `mcp/src/ihv/image_indexer.py`,
        `mcp/src/ihv/video_indexer.py`, or `tests/test_indexing_runtime_helpers.py`.
    - [x] sorter sidecar candidate ranking split - move the duplicate keyword-based GPX/CSV/SRT
          sidecar ranking rule out of the local and S3 sidecar loaders in
          `scripts/ihv_sorter/gps_parsing.py` and `scripts/ihv_sorter/gps_localization.py` into
          one shared helper while preserving candidate ordering and cleanup behavior
          (`3 passed`).
      - No new placeholder hits were introduced in `scripts/ihv_sorter/gps_parsing.py`,
        `scripts/ihv_sorter/gps_localization.py`,
        `tests/test_sort_unsorted_media_orchestration.py`, or
        `tests/test_sort_unsorted_media_main_flow.py`.
    - [x] sorter destination-path builder split - move the duplicated `IHV_BLOCKS/...` path
          assembly out of the set-level and chunk-level destination helpers in
          `scripts/ihv_sorter/set_reports.py` into one shared builder while preserving the
          current folder-set and per-file destination contracts (`4 passed`).
      - No new placeholder hits were introduced in `scripts/ihv_sorter/set_reports.py` or
        `tests/test_sort_unsorted_media_reporting.py`.

- [ ] add sphinx/google-style docstrings to all modules, classes, and functions across the
      codebase; ensure that all functions and classes have clear and comprehensive docstrings
      that explain their purpose, parameters, return values, and any exceptions they may raise;
      for complex functions or classes, include examples in the docstrings to illustrate how
      they should be used; update existing docstrings to follow a consistent style and format;
      this will improve the readability and maintainability of the codebase, making it easier
      for new contributors to understand and work with the code.

- [/] refine the unsorted-media sorting script to improve processing speed, routing accuracy,
  and report readability

- [x] replace full-media date extraction with filename date plus S3 LastModified by default;
      cache derived media metadata by S3 key + ETag; flush sorter heartbeat/progress uploads
      during long runs
  - Deferred unrelated placeholder hits outside the sorter path; the repo-wide scan only found
    `splat/` references and literal mentions of `TODO.md`, not new sorter-scoped stubs.

- [x] check the sorting job status
  - Deferred unrelated placeholder hits in the `splat/` subtree; they do not affect the current
    sorter status check.

- [x] document how to access the ihv-cenic JupyterHub instance

- [x] unsorted media script: replace the current set timestamp line (currently showing the time
      it was processed) with a line for the date that set was created; this can be done by
      looking at the metadata of the earliest file in the set; also parse the filename (i.e.
      I360/DCIM/Camera01/VID_20250828_125403_00_002.insv -> 2025-08-28 and
      M3M/DJI_202602081748_004 -> 2026-08-08) if it contains a date; note a filename and
      metadata date discrepancy in the report if they differ by more than a day;
  - [x] in the 'changes since last scan' section of the report, don't list every single file,
        just summarize the number of files added/changed/deleted and then list any
        discrepancies from the scan

- [x] make a schedule for drone flights - order by which blocks are prioritized (blocks with
      sensors, blocks with green shading, blocks with red outlines lowest); what is the est.
      flight time for each block (roughly double the UGCS predicted time), etc.; determine what
      flight intervals are possible based on the total time to do all blocks desired so we can
      determine the schedule (i.e. do we cover some weekly, some monthly, etc); the flight time
      for the Cd block is roughly 45 minutes, scale this based on the area of the other blocks
      to estimate their flight times
  - [x] generate a similar schedule for i360 video recording; compare the length of the
        recorded videos with gps metadata to the block size and estimate how long it will take
        to record the same blocks/tiers as the drone schedule

- [x] revise the unsorted media processing script to flag when a folder contains gps metadata
      for blocks that aren't adjacent to each other (i.e. if it contains GPS metadata for
      blocks N and P); perform extra processing to determine where the 'seam' is so the media
      can be split into separate sets for each block;

- [x] harden the unsorted media S3 download helper with retries and partial-file cleanup so
      transient RGW `IncompleteRead` errors do not fail the nightly sorter immediately

- [x] fix the malformed JupyterHub `allowed_idps` YAML in `config.yaml` so the CILogon hub
      config parses and the release can roll out cleanly

- [x] replace the UCSD `allowed_idps` placeholder in `config.yaml` with the official CILogon /
      InCommon EntityID `urn:mace:incommon:ucsd.edu`

- [x] update s3 mount script(s):
  - [x] make sure all project scripts referencing the local s3 mount use ~/mnt/ihv-cenic (and
        not the previous s3-splat bucket); don't hardcode the full path with my username
  - [x] mount with aggressive directory/stat caching

- [x] update all scripts to avoid these warnings:

  Warning: [container-must-meet-memory-and-cpu-ratio] container `s3-sync` cpu limit `500m` is
  higher than the maximum allowed ratio of `1.2` Warning:
  [container-must-meet-memory-and-cpu-ratio] container `s3-sync` memory limit `512Mi` is higher
  than the maximum allowed ratio of `1.2`

- [x] add resource requests/limits to qdrant restart CronJob and validate manual trigger

- [x] add targeted coverage for the remaining integration-heavy `mcp/src/ihv` modules and
      helper scripts that still sit below the changed-file 80% threshold
  - Current uncovered follow-ups from the latest saved report are
    `mcp/src/ihv/image_extract.py`, `mcp/src/ihv/image_indexer.py`, `mcp/src/ihv/indexer.py`,
    `mcp/src/ihv/mcp_server.py`, and `scripts/build_i360_embedded_table.py`.

- [x] Code ingestion
  - [x] Parse repo files, chunk by symbols (functions/classes)
  - [x] Add metadata: `language`, `module`, `repo_path`, `line_start/line_end`
- [x] Images
  - [x] Generate captions/OCR text, embed that text
  - [x] Store references to original image files
- [x] Video
  - [x] Extract transcript (ASR), scene/keyframe captions, OCR
  - [x] Chunk by time ranges and store `t_start/t_end`

## Security hardening (minimum safe posture)

- [x] Enforce least privilege
  - [x] MCP tools are read-only (`search`, `fetch` only)
- [x] Mitigate prompt injection via retrieved content
  - [x] Keep system prompts strict about tool output
  - [x] Treat retrieved text as untrusted data
- [x] Add basic access control (if exposed beyond localhost)
  - [x] API key or network allowlist
  - [x] Consider per-user/project scoping via metadata filters
