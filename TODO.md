<!-- working-on: Identify all opportunities to simplify/refactor/remove redundant/overlapping functions across the codebase (include tests and dev tools/scripts) to reduce complexity and improve maintainability; update callsites to the new simplified flow and remove the old code, including any related tests, without creating/preserving fallbacks/shims/aliases/wrappers for removed/consolidated functions; Split modules >500 lines; small refactors have largely been exhausted, and existing ones are likely due to complexity boundaries; focus on larger refactors that may touch multiple files/modules; include css, tests and dev tools/scripts; prioritize larger refactors that touch multiple files/modules for maximum impact; consider complexity implications when deciding whether to inline small helpers, try to combine related ones, or split large ones; ensure that all refactors are well-tested and that the test suite remains comprehensive and robust throughout the process; update documentation to reflect the new code structure and any changes in functionality or usage patterns; this is a major effort that may require multiple passes and careful attention to detail to ensure a clean, modern codebase without legacy artifacts. -->

# IHV - TODO Tasklist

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
  - [x] splat scene submit apply/wait cleanup - consolidate the repeated `kubectl apply` plus
        optional wait flow in `splat/scripts/submit_scene.sh` around shared shell helpers,
        preserve the current rendered file layout and operator-facing status messages, and keep
        the focused splat helper regression slice green (`21 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in `splat/` or `tests/`
      during this slice; the current placeholder hits remain intentional helper/test behavior
      descriptions plus deferred `splat/3dgrut` notes.
  - [x] splat scene submit input validation cleanup - consolidate the repeated COLMAP input and
        preset validation between the local and server paths in
        `splat/scripts/submit_scene.sh`, preserve the current error text and stage-gating
        semantics, and keep the focused splat helper regression slice green (`21 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in `splat/scripts/` or
      `tests/` during this slice; the current placeholder hits remain intentional helper/test
      behavior descriptions.
  - [x] splat scene manifest staging cleanup - consolidate the repeated local and server
        manifest staging lines in `splat/scripts/submit_scene.sh` around a shared staging
        helper, preserve the current tmpdir layout and `RENDER_ONLY=1` output, and keep the
        focused splat helper regression slice green (`21 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current matches remain intentional helper/test placeholder wording.
  - [x] splat scene render helper cleanup - consolidate the shared perl-plus-sed manifest
        rendering flow between `render_local()` and `render_server()` in
        `splat/scripts/submit_scene.sh`, preserve the current image-pull-secret and
        node-affinity injection behavior, and keep the focused splat helper regression slice
        green (`21 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current matches remain intentional helper/test placeholder wording.
  - [x] splat scene buildctx upload validation cleanup - consolidate the duplicated
        `S3_CONTEXT_BUCKET`/`S3_CONTEXT_KEY` guard used by the local and server
        `SUBMIT_BUILDCTX_UPLOAD_JOB=1` branches in `splat/scripts/submit_scene.sh`, preserve
        the current error text and submit behavior, and keep the focused splat helper
        regression slice green (`21 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current matches remain intentional helper/test placeholder wording.
  - [x] splat scene node selector block cleanup - consolidate the duplicated `colmap` and
        `train` node-selector YAML block builders in `splat/scripts/submit_scene.sh` around a
        shared helper, preserve the current indentation and render-only output, and keep the
        focused splat helper regression slice green (`21 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current matches remain intentional helper/test placeholder wording.
  - [x] pytest discovery boundary cleanup - scope default pytest collection to `tests/` in
        `pyproject.toml` so vendored `splat/3dgrut` suites with optional Torch dependencies do
        not block the repo validation pass, document the repo-wide `pytest -W error` workflow
        in `README.md`, and keep the broad test/lint checks green.
    - [x] changed-file coverage cleanup - add direct branch coverage for the low changed-file
          splat CLI helpers and sorter assignment/parsing/runtime/discovery modules so the
          changed Python file set clears the 80% coverage threshold, and keep the full repo
          validation pass green.
  - [x] splat scene render arg cleanup - consolidate the small mode-specific
        `SCENE_RENDER_SED_ARGS` append blocks in `splat/scripts/submit_scene.sh` around a
        shared helper, preserve the current placeholder substitutions and render output, fix
        the rendered node-selector newline regression, and keep the focused splat helper
        regression slice green (`43 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene perl replacement cleanup - consolidate the small mode-specific perl
        replacement strings between `render_local()` and `render_server()` in
        `splat/scripts/submit_scene.sh` around a shared helper, preserve the current
        image-pull-secret and node-affinity substitutions, and keep the focused splat helper
        regression slice green (`43 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene render mode helper cleanup - consolidate the remaining two-step
        `build_scene_render_sed_args_common` plus mode-append plus perl-script handoff in
        `render_local()` and `render_server()` behind a shared mode-aware render helper in
        `splat/scripts/submit_scene.sh`, preserve the current local/server manifest output, and
        keep the focused splat helper regression slice green (`47 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene buildctx submit helper cleanup - consolidate the duplicated local and
        server `SUBMIT_BUILDCTX_UPLOAD_JOB=1` submission branches in
        `splat/scripts/submit_scene.sh` around a shared staged-manifest helper, preserve the
        current validation gate and local wait behavior, and keep the focused splat helper
        regression slice green (`47 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene optional staged job helper cleanup - consolidate the duplicated local
        COLMAP/train staged-job branches in `splat/scripts/submit_scene.sh` around a shared
        helper, preserve the current job gating and wait behavior, and keep the focused splat
        helper regression slice green (`47 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene manifest list helper cleanup - consolidate the duplicated local/server
        template and staged-file lists passed to `stage_submit_scene_manifests` in
        `splat/scripts/submit_scene.sh` behind a shared mode-aware staging helper, preserve the
        current staged filenames and render-only output, and keep the focused splat helper
        regression slice green (`49 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene render wrapper cleanup - remove the thin `render_local()` and
        `render_server()` wrappers from `splat/scripts/submit_scene.sh` by teaching the shared
        manifest staging helper to call `render_scene_manifest_for_mode()` directly, preserve
        the current render output, and keep the focused splat helper regression slice green
        (`49 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene mode dispatch cleanup - consolidate the top-level local and server submit
        flows in `splat/scripts/submit_scene.sh` around explicit mode-dispatch helpers,
        preserve the current render-only output and server tracking messages, and keep the
        focused splat helper regression slice green (`49 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene server tracking message cleanup - consolidate the repeated
        `scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S}` tracking lines in
        `splat/scripts/submit_scene.sh` around a shared helper, preserve the current operator
        guidance text, and keep the focused splat helper regression slice green
        (`50     passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene local job state helper cleanup - consolidate the local-mode `job_wait_mode`
        plus staged job-name setup in `splat/scripts/submit_scene.sh` around a shared helper,
        preserve the current stderr job summary and wait behavior, and keep the focused splat
        helper regression slice green (`51 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene local pipeline submit helper cleanup - consolidate the local-mode PVC
        apply, job summary, and staged job submission cluster in
        `splat/scripts/submit_scene.sh` around a shared helper, preserve the current wait
        behavior and stderr summary output, and keep the focused splat helper regression slice
        green (`52 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene render-only helper cleanup - consolidate the local-mode `RENDER_ONLY`
        manifest-output branch in `splat/scripts/submit_scene.sh` around a shared helper,
        preserve the current stdout manifest and stderr location message, and keep the focused
        splat helper regression slice green (`53 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene server manifest apply helper cleanup - consolidate the server-side staged
        `rbac.yaml` and `runner.yaml` apply steps in `splat/scripts/submit_scene.sh` around a
        shared helper, preserve the current manifest order and operator-visible tracking flow,
        and keep the focused splat helper regression slice green (`54 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene server submission helper cleanup - consolidate the remaining server-mode
        manifest staging, optional buildctx submission, and status output flow in
        `splat/scripts/submit_scene.sh` around a shared helper, preserve the current operator
        guidance text and manifest order, and keep the focused splat helper regression slice
        green (`55 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene optional buildctx helper cleanup - consolidate the remaining local/server
        `SUBMIT_BUILDCTX_UPLOAD_JOB` gates in `splat/scripts/submit_scene.sh` around a shared
        helper, preserve the current local/server buildctx behavior, and keep the focused splat
        helper regression slice green (`56 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene local submission helper cleanup - consolidate the remaining local-mode
        staging, render-only, state-prep, submit, and completion flow in
        `splat/scripts/submit_scene.sh` around a shared helper, preserve the current stdout and
        stderr behavior, and keep the focused splat helper regression slice green
        (`57     passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [x] splat scene mode wrapper cleanup - remove the remaining thin
        `submit_scene_local_mode()` and `submit_scene_server_mode()` wrappers from
        `splat/scripts/submit_scene.sh` by routing the bottom-level mode dispatch directly to
        the shared runner helpers, preserve the current mode validation and stdout/stderr
        behavior, and keep the focused splat helper regression slice green (`57 passed`).
    - No new TODO/FIXME-style placeholder markers were introduced in
      `splat/scripts/submit_scene.sh` or `tests/test_helper_scripts_splat_builds.py` during
      this slice; the current placeholder hits remain the unrelated deferred `splat/3dgrut`
      notes.
  - [/] splat scene namespace flow cleanup - remove the redundant global `namespace` alias in
    `splat/scripts/submit_scene.sh` and route `K8S_NAMESPACE` directly into the shared
    runner/apply helpers where needed, preserve the current secret sync and apply behavior, and
    keep the focused splat helper regression slice green.

- [/] add sphinx/google-style docstrings to all modules, classes, and functions across the
  codebase; ensure that all functions and classes have clear and comprehensive docstrings that
  explain their purpose, parameters, return values, and any exceptions they may raise; for
  complex functions or classes, include examples in the docstrings to illustrate how they
  should be used; update existing docstrings to follow a consistent style and format; this will
  improve the readability and maintainability of the codebase, making it easier for new
  contributors to understand and work with the code.
  - [/] include shell scripts in docstring coverage; for shell scripts, include comments at the
    top of the script that explain its purpose, usage, and any important details; include
    inline comments throughout the script to explain complex or non-obvious parts of the code;
    ensure that all scripts have clear and comprehensive documentation to make them easier to
    understand and use.

- [x] refine the unsorted-media sorting script to improve processing speed, routing accuracy,
      and report readability
  - [x] create a dedicated sorter container image from `mcp/Dockerfile.sort-unsorted` that
        installs a current `Image::ExifTool` via CPAN, then point the ad hoc Job and nightly
        CronJob at that image through `SORTER_IMAGE` (`3 passed`).
    - No new placeholder hits were introduced in `mcp/Dockerfile.sort-unsorted`,
      `scripts/trigger_sort_unsorted_job.sh`, `mcp/scripts/install_sort_unsorted_cronjob.sh`,
      `mcp/k8s/sort-unsorted-job.yaml`, `mcp/k8s/sort-unsorted-cronjob.yaml`, or
      `tests/test_helper_scripts_sort_unsorted_job.py`.
  - [x] repair the in-cluster sorter launch assets so the ad hoc and nightly helpers accept the
        repo's dated `GIS/*.kmz` exports and stage the split `scripts/ihv_sorter/*.py` package
        into the ConfigMap payload before running in-cluster (`2 passed`).
    - No new placeholder hits were introduced in `scripts/trigger_sort_unsorted_job.sh`,
      `mcp/scripts/install_sort_unsorted_cronjob.sh`, `mcp/k8s/sort-unsorted-job.yaml`,
      `mcp/k8s/sort-unsorted-cronjob.yaml`, or
      `tests/test_helper_scripts_sort_unsorted_job.py`.
  - [x] switch the block-info source to the newest `IHV*.kmz` object under
        `IHV_UPLOAD/GIS/IHV`, extract the KML placemarks in-pod, and keep the ad hoc + nightly
        sorter launch paths aligned (`4 passed`).
    - No new placeholder hits were introduced in `scripts/trigger_sort_unsorted_job.sh`,
      `mcp/scripts/install_sort_unsorted_cronjob.sh`, `mcp/k8s/sort-unsorted-job.yaml`,
      `mcp/k8s/sort-unsorted-cronjob.yaml`, or
      `tests/test_helper_scripts_sort_unsorted_job.py`.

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
