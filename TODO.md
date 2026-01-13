# TODO — Implement the README plan

**_DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH_**

This repo’s target: a self-hosted RAG stack using **Qdrant** as the vector DB and a **remote
MCP server** exposing exactly **`search`** and **`fetch`**.

---

## Completed

The original “Implement the README plan” checklist is complete; the work is recorded in
CHANGELOG.md.

- [x] Add verbose docstrings across `src/ihv/`, plus headers for scripts/manifests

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

## Security hardening (minimum safe posture)

- [ ] Enforce least privilege
  - [ ] MCP tools are read-only (`search`, `fetch` only)
- [ ] Mitigate prompt injection via retrieved content
  - [ ] Keep system prompts strict about tool output
  - [ ] Treat retrieved text as untrusted data
- [ ] Add basic access control (if exposed beyond localhost)
  - [ ] API key or network allowlist
  - [ ] Consider per-user/project scoping via metadata filters
