# TODO — Implement the README plan

\***\*DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH\*\***

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*SPLIT FILE EDITS INTO CHUNKS (<50 LINES) TO AVOID LINT ERRORS\*\***

\***\*IF YOU HAVE ERRORS AFTER EDITS, INCREMENTAL FIXES NOT BIG ONES\*\***

\***\*NEVER USE SLEEP COMMANDS >60 SECONDS\*\***

\***\*DON'T BE LAZY!\*\***

This repo’s target: a self-hosted RAG stack using **Qdrant** as the vector DB and a **remote
MCP server** exposing exactly **`search`** and **`fetch`**.

---

## Completed

The original “Implement the README plan” checklist is complete; the work is recorded in
CHANGELOG.md.

- [x] Add verbose docstrings across `src/ihv/`, plus headers for scripts/manifests
- [x] Audit README script examples for accuracy
- [x] Remove local MCP run docs
- [x] Auto-detect rclone path for mounts
- [x] Update splat RBAC RoleBinding example to use a file-based manifest
- [x] Add file-based gitlab service account Secret example

## Multimodal expansion plan (later)

- [x] add resource requests/limits to qdrant restart CronJob and validate manual trigger

- [x] configure Qdrant to restart every 48 hours at 0200 (like MCP)
  - Later: review the Dockerfile TODO about the bundled services; unrelated to Qdrant restarts.

- [x] run shfmt and shellcheck, fix any errors/warnings

- [x] configure the any running MCP-related pods to restart every 48 hours at 0200 to prevent
      warnings for long-running pods
  - Later: address the TODO in splat/scripts/storage/blocks_prefixes.py (prefer ihv/blocks paths);
    unrelated to MCP restarts and already tracked under Video ingestion.

- [x] Code ingestion
  - [x] Parse repo files, chunk by symbols (functions/classes)
  - [x] Add metadata: `language`, `module`, `repo_path`, `line_start/line_end`
- [x] Images
  - [x] Generate captions/OCR text, embed that text
  - [x] Store references to original image files
- [x] Video
  - [x] Extract transcript (ASR), scene/keyframe captions, OCR
  - [x] Chunk by time ranges and store `t_start/t_end`
  - Later: address `splat/scripts/storage/blocks_prefixes.py` TODO about preferring ihv/blocks paths;
    unrelated to video ingestion.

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
