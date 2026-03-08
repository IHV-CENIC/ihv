# TODO — Implement the README plan

\***\*DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH\*\***

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*SPLIT FILE EDITS INTO CHUNKS TO AVOID LINT ERRORS\*\***

\***\*IF YOU HAVE ERRORS AFTER EDITS, INCREMENTAL FIXES NOT BIG ONES\*\***

\***\*NEVER USE SLEEP COMMANDS >60 SECONDS\*\***

\***\*DON'T BE LAZY!\*\***

This repo’s target: a self-hosted RAG stack using **Qdrant** as the vector DB and a **remote
MCP server** exposing exactly **`search`** and **`fetch`**.

---

## Pending Tasks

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
