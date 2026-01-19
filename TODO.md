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

## Multimodal expansion plan (later)

- [x] Code ingestion
  - [x] Parse repo files, chunk by symbols (functions/classes)
  - [x] Add metadata: `language`, `module`, `repo_path`, `line_start/line_end`
- [x] Images
  - [x] Generate captions/OCR text, embed that text
  - [x] Store references to original image files
- [ ] Video
  - [ ] Extract transcript (ASR), scene/keyframe captions, OCR
  - [ ] Chunk by time ranges and store `t_start/t_end`

## Splat stack validation (H4)

- [x] Run the H4 sample splat pipeline and verify Gaussian splat PLY export.
- [ ] Confirm PLYs open correctly and document any block-specific fixes.

## Security hardening (minimum safe posture)

- [ ] Enforce least privilege
  - [ ] MCP tools are read-only (`search`, `fetch` only)
- [ ] Mitigate prompt injection via retrieved content
  - [ ] Keep system prompts strict about tool output
  - [ ] Treat retrieved text as untrusted data
- [ ] Add basic access control (if exposed beyond localhost)
  - [ ] API key or network allowlist
  - [ ] Consider per-user/project scoping via metadata filters
