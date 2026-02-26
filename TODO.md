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

- [ ] MCP: getting warnings that jobs are running too long without restarts; need to configure
      regular restarts and validate that they work.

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
