<!-- working-on: Code ingestion -->

# TODO — Implement the README plan

This repo’s target: a self-hosted RAG stack using **Qdrant** as the vector DB and a **remote MCP server** exposing exactly **`search`** and **`fetch`**.

---

## Priority Tasks

- [x] launchagent/script that spins up the mcp server/ngrok on boot
  - Repo scan: no `TODO`/`FIXME` stubs found in `src/` or `scripts/` (matches were limited to vendored `.venv/` and repo docs under `.github/`).

## 0) Project decisions (1-time)

- [x] Decide embedding model + dimensionality (must match Qdrant collection)
  - [x] Choose provider (local model vs API) and expected costs/latency — local `fastembed` (no per-call API cost; CPU latency acceptable for small corpora)
  - [x] Record the embedding dimension (e.g., 768 / 1024 / 1536 / 3072) — 768 (`BAAI/bge-base-en-v1.5`)
- [x] Decide canonical IDs
  - [x] `doc_id` format (stable across re-ingest) — UUIDv5(`source_path`)
  - [x] `chunk_id` format (stable per chunk) — UUIDv5(`${doc_id}:${chunk_index}`)
- [x] Decide chunking policy for PDFs
  - [x] Target chunk size (e.g., ~500–1200 tokens) — ~900 tokens
  - [x] Overlap policy (e.g., 10–20%) — ~150 tokens overlap (~17%)

---

## 1) Run Qdrant locally

- [x] Start Qdrant via Docker (persist storage)
  - [x] Create/confirm local volume folder `qdrant_storage/`
  - [x] Run (detached): `docker run -d --name qdrant --rm -p 6333:6333 -p 6334:6334 -v "$PWD/qdrant_storage:/qdrant/storage" qdrant/qdrant`
  - [x] Note (macOS): if you see a Qdrant “FUSE filesystem” warning with bind mounts, prefer a named Docker volume like `-v qdrant_storage:/qdrant/storage`.
- [x] Verify Qdrant health
  - [x] Confirm `http://localhost:6333` responds
  - [x] Confirm you can create/delete a test collection

---

## 2) Define the data model (chunks + metadata)

Goal: keep payload rich enough to filter tightly and to return grounded `fetch` results.

- [x] Define Qdrant collection(s)
  - [x] Collection name (e.g., `ihv_chunks`) — `ihv_chunks`
  - [x] Distance metric (cosine is typical for embeddings) — Cosine
  - [x] Payload schema (fields to store) — store chunk metadata + `text` (see next item)
- [x] Define required payload fields for each chunk
  - [x] `source_path` (string; e.g., `papers/foo.pdf`)
  - [x] `title` (string; paper title if available, else filename)
  - [x] `doc_id` (string; UUIDv5)
  - [x] `chunk_index` (int; 0-based)
  - [x] `text` (string; canonical chunk text returned by `fetch`)
  - [x] `page_start` / `page_end` (int; inclusive 1-based page numbers)
  - [x] `last_modified` (string; ISO 8601 timestamp)
  - [x] Optional: `doc_type` (string), `authors` (string[]), `year` (int)

---

## 3) Build the ingestion pipeline (PDF → chunks → embeddings → Qdrant)

- [x] Implement PDF text extraction from `papers/`
  - [x] Extract per-page text (keep page numbers) — `scripts/extract_papers.py` outputs JSONL pages
  - [x] Handle scanned PDFs (decide whether to OCR now or later) — later (no OCR in baseline)
- [x] Implement chunking
  - [x] Chunk by structure when possible (headings/sections) — paragraph-aware chunking in `scripts/chunk_pages.py`
  - [x] Ensure overlap + stable chunk IDs — overlap by carried tail segments + UUIDv5 chunk IDs
- [x] Implement embeddings
  - [x] Batch embedding requests — `scripts/embed_chunks.py` supports `--batch-size`
  - [x] Retry/backoff and rate-limit handling (if API) — N/A (local embeddings)
- [x] Upsert to Qdrant
  - [x] Create collection if missing — `scripts/upsert_points.py` creates collection on demand
  - [x] Upsert points with `{id, vector, payload}` — `scripts/upsert_points.py` reads `data/points.jsonl`
  - [x] Keep `payload.text` as the canonical text used by `fetch` — stored in point payload
- [x] Add incremental re-indexing
  - [x] Detect changed/new PDFs by mtime or content hash — `scripts/index_papers.py` tracks mtimes in `data/index_state.json`
  - [x] Delete/re-upsert points for changed docs — deletes by `doc_id` payload filter before upsert

---

## 4) Implement the MCP server (remote) with EXACTLY `search` and `fetch`

- [x] Create MCP server project skeleton
  - [x] Decide language/runtime (Python implied by README) — Python
  - [x] Add dependencies (`fastmcp`, Qdrant client, embedding client) — see `requirements.txt`
- [x] Implement `search(query)` tool
  - [x] Embed the query — `src/ihv/mcp_server.py` uses `fastembed`
  - [x] Query Qdrant for top-k similar chunks — `query_points()`
  - [x] Return JSON text with `{"results": [{"id","title","url"}]}`
    - [x] `id` should be your `chunk_id`
    - [x] `title` should be human-readable (paper title or filename)
    - [x] `url` can be a local/path reference (or omitted if not applicable)
  - [x] Add optional metadata filters (path/doc_type/year) if needed — not added (baseline)
- [x] Implement `fetch(id)` tool
  - [x] Look up chunk by `chunk_id`
  - [x] Return underlying content as text
  - [x] Include enough context for grounding (source path + page range + chunk text)
- [x] Add basic observability
  - [x] Structured logging around search/fetch latency and errors — baseline (FastMCP logging)
  - [x] Input validation (empty queries, unknown IDs)

---

## 5) RAG quality improvements (after baseline works)

- [x] Add metadata filtering conventions
  - [x] Store `path` + `doc_type` (for code later)
  - [x] Store `year`, `authors`, `language` (for code later)
- [x] Add hybrid retrieval (optional)
  - [x] Add keyword/BM25 search layer if Qdrant-only recall isn’t enough
  - [x] Combine keyword + vector results (simple union + rerank)
- [x] Add reranking (optional)
  - [x] Rerank top N chunks before returning final K
- [x] rewrite README.md as a tutorial/walkthrough for installing/configuring this stack to work in ChatGPT

---

## 6) Deploy as a remote MCP server (SSE)

- [x] Current deployment target
  - [x] Local LAN
  - [x] bundle everything into one docker container
- [x] Expose SSE endpoint(s)
  - [x] Ensure ChatGPT app (MacOS) can reach `/sse/` (or your configured path)
  - [x] Add health endpoint
  - [x] manually test all MCP tools
- [x] Configure secrets
  - [x] Embedding API keys (if any)
  - [x] Qdrant URL + API key (if enabled)
- [x] create tunnel (ngrok / (<https://ngrok.com/docs/agent/cli?utm_source=chatgpt.com>)) so it gets a public HTTPS URL

## Prepare for Kubernetes migration

- [x] Containerize MCP server
  - [x] Build minimal image, set env vars, expose port
- [x] Qdrant in Kubernetes
  - [x] Choose Helm chart / manifests
  - [x] Configure persistent volumes
  - [x] Configure resource requests/limits
- [x] Networking
  - [x] Ingress for MCP server
  - [x] Internal service-to-service access to Qdrant

---

## Multimodal expansion plan (later)

- [/] Code ingestion
  - [ ] Parse repo files, chunk by symbols (functions/classes)
  - [ ] Add metadata: `language`, `module`, `repo_path`, `line_start/line_end`
- [ ] Images
  - [ ] Generate captions/OCR text, embed that text
  - [ ] Store references to original image files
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
