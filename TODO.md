<!-- working-on: add targeted coverage for the remaining integration-heavy `mcp/src/ihv` modules and helper scripts that still sit below the changed-file 80% threshold -->

# TODO — Implement the README plan

\***\*DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH\*\***

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*SPLIT FILE EDITS INTO CHUNKS TO AVOID LINT ERRORS\*\***

\***\*IF YOU HAVE ERRORS AFTER EDITS, INCREMENTAL FIXES NOT BIG ONES\*\***

\***\*NEVER USE SLEEP COMMANDS >60 SECONDS\*\***

\***\*DON'T BE LAZY!\*\***

---

## Pending Tasks

- [x] diagnose why the we are getting errors pushing to the ihv-cenic gitlab repo; confirm we
      are using the ihv-cenic user
  - Placeholder scan: remaining first-party placeholders are already tracked elsewhere
    (`mcp/Dockerfile.combined`, `splat/scripts/storage/blocks_prefixes.py`), so no new
    follow-up item was added for this fix.

- [x] revise the unsorted media processing script to create a json report in s3 bucket
      ihv-cenic in /\_test/ that is persistent; have it create a tree of files/dirs in the
      unsorted folder to be processed; then copy/process metadata file by file, deleting the
      local copies after processing and before copying the next one so the storage used never
      exceeds the pod's limits; have the json report be persistent - subsequent runs check
      existing files/folders against the records and track changes/deletions; when scan
      finished also generate plaintext report as currently, with added section detailing
      changes/deletions since last scan; confirm the scripts runs successfully and the report
      is generated and updated correctly; add documentation about the report and how to use it
      to track the unsorted media processing.

- [x] pull the remaining shared MCP/Qdrant source code, ingestion helpers, env template, and
      Kubernetes manifests under `mcp/`; update imports, tooling config, docs, and runtime
      references to match the consolidated layout.
- [x] make MCP layout strict by moving remaining MCP-only operational files under `mcp/` and
      update references/docs for the combined local container and macOS bootstrap helpers.
- [x] migrate mcp-related files to mcp/ subfolder; update all references; add README.md with
      overview and usage instructions; revise root README.md as a top-level overview for the
      project and general project info/references, pointing to mcp and splat READMEs for their
      respective details.
  - Placeholder scan: the only first-party code placeholder found was
    `splat/scripts/storage/blocks_prefixes.py`, and it is already tracked under the existing
    splat/video follow-up items.

- [x] find out why the local s3 bucket mount has this extra "s3{v-4pa}" text before 'ihv-cenic'
      in finder? the path shows /Users/josephording/mnt/ihv-cenic; have the mount name shown as
      'ihv-cenic' in finder

- [x] update s3 mount script(s):
  - [x] make sure all project scripts referencing the local s3 mount use ~/mnt/ihv-cenic (and
        not the previous s3-splat bucket); don't hardcode the full path with my username
  - [x] mount with aggressive directory/stat caching

- [x] update all scripts to avoid these warnings:

  Warning: [container-must-meet-memory-and-cpu-ratio] container <s3-sync> cpu limit <500m> is
  higher than the maximum allowed ratio of <1.2> Warning:
  [container-must-meet-memory-and-cpu-ratio] container <s3-sync> memory limit <512Mi> is higher
  than the maximum allowed ratio of <1.2>

- [x] update all scripts to run in ihv-cenic namespace (previous was ordingj); shared 'secrets'
      can be moved to ihv-cenic and references updated; private keys (s3, gitlab) should stay
      in ordingj; update scripts to reference those secrets in the user's default namespace
      instead of hardcoding ordingj; add documentation about this split and referring users to
      NRP docs for how to create/access secrets in their own namespace.

- [x] MCP: getting warnings that jobs are running too long without restarts; need to configure
      regular restarts and validate that they work.

- [x] write a script to look at media folders in ihv-cenic/IHV_UPLOAD/\_unsorted/ - identify
      which 'block' the data was captured; use the embedded/sidecar metadata to determine which
      block(s) the data belongs to using the IHV kmz data; create a SORTED <date>.txt with the
      list of folders and their assigned block(s); for media folders with data from multiple
      blocks, list the range of files that belong in each block

- [x] add resource requests/limits to qdrant restart CronJob and validate manual trigger

- [x] configure Qdrant to restart every 48 hours at 0200 (like MCP)
  - Later: review the Dockerfile TODO about the bundled services; unrelated to Qdrant restarts.

- [x] run shfmt and shellcheck, fix any errors/warnings

- [x] add coverage for the moved `mcp/src/ihv` modules and the new helper scripts so broad
      workspace validation can satisfy the changed-file 80% coverage target when those files
      are part of the active diff
  - Added focused coverage for `bm25.py` (96%), `chunking.py` (91%), `code_extract.py` (90%),
    `embeddings.py` (100%), `pdf_extract.py` (92%), `video_indexer.py` (80%),
    `check_k8s_resource_ratio.py` (90%), `nextcloud_share.py` (91%), and
    `list_nextcloud_share.py` (84%).

- [ ] add targeted coverage for the remaining integration-heavy `mcp/src/ihv` modules and
      helper scripts that still sit below the changed-file 80% threshold
  - Current uncovered follow-ups from the latest saved report are
    `mcp/src/ihv/image_extract.py`, `mcp/src/ihv/image_indexer.py`, `mcp/src/ihv/indexer.py`,
    `mcp/src/ihv/mcp_server.py`, and `scripts/build_i360_embedded_table.py`.

- [x] configure the any running MCP-related pods to restart every 48 hours at 0200 to prevent
      warnings for long-running pods
  - Later: address the TODO in splat/scripts/storage/blocks_prefixes.py (prefer ihv/blocks
    paths); unrelated to MCP restarts and already tracked under Video ingestion.

- [x] Code ingestion
  - [x] Parse repo files, chunk by symbols (functions/classes)
  - [x] Add metadata: `language`, `module`, `repo_path`, `line_start/line_end`
- [x] Images
  - [x] Generate captions/OCR text, embed that text
  - [x] Store references to original image files
- [x] Video
  - [x] Extract transcript (ASR), scene/keyframe captions, OCR
  - [x] Chunk by time ranges and store `t_start/t_end`
  - Later: address `splat/scripts/storage/blocks_prefixes.py` TODO about preferring ihv/blocks
    paths; unrelated to video ingestion.

## Splat stack validation (H4)

- [x] Run the H4 sample splat pipeline and verify Gaussian splat PLY export.
- [x] Confirm PLYs open correctly and document any block-specific fixes.

## Security hardening (minimum safe posture)

- [x] Enforce least privilege
  - [x] MCP tools are read-only (`search`, `fetch` only)
- [x] Mitigate prompt injection via retrieved content
  - [x] Keep system prompts strict about tool output
  - [x] Treat retrieved text as untrusted data
- [x] Add basic access control (if exposed beyond localhost)
  - [x] API key or network allowlist
  - [x] Consider per-user/project scoping via metadata filters
