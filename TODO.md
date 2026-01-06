# TODO — Implement the README plan

This repo’s target: a self-hosted RAG stack using **Qdrant** as the vector DB and a **remote MCP server** exposing exactly **`search`** and **`fetch`**.

---

## 0) Project decisions (1-time)

- [ ] Decide embedding model + dimensionality (must match Qdrant collection)
  - [ ] Choose provider (local model vs API) and expected costs/latency
  - [ ] Record the embedding dimension (e.g., 768 / 1024 / 1536 / 3072)
- [ ] Decide canonical IDs
  - [ ] `doc_id` format (stable across re-ingest)
  - [ ] `chunk_id` format (stable per chunk)
- [ ] Decide chunking policy for PDFs
  - [ ] Target chunk size (e.g., ~500–1200 tokens)
  - [ ] Overlap policy (e.g., 10–20%)

---

## 1) Run Qdrant locally

- [ ] Start Qdrant via Docker (persist storage)
  - [ ] Create/confirm local volume folder `qdrant_storage/`
  - [ ] Run: `docker run --rm -p 6333:6333 -p 6334:6334 -v "$PWD/qdrant_storage:/qdrant/storage" qdrant/qdrant`
- [ ] Verify Qdrant health
  - [ ] Confirm `http://localhost:6333` responds
  - [ ] Confirm you can create/delete a test collection

---

## 2) Define the data model (chunks + metadata)

Goal: keep payload rich enough to filter tightly and to return grounded `fetch` results.

- [ ] Define Qdrant collection(s)
  - [ ] Collection name (e.g., `ihv_chunks`)
  - [ ] Distance metric (cosine is typical for embeddings)
  - [ ] Payload schema (fields to store)
- [ ] Define required payload fields for each chunk
  - [ ] `source_path` (e.g., `papers/foo.pdf`)
  - [ ] `title` (paper title if available)
  - [ ] `doc_id`
  - [ ] `chunk_index`
  - [ ] `text` (the chunk text returned by `fetch`)
  - [ ] `page_start` / `page_end` (or page number for PDFs)
  - [ ] `last_modified` (timestamp)
  - [ ] Optional: tags such as `doc_type=paper`, `authors`, `year`

---

## 3) Build the ingestion pipeline (PDF → chunks → embeddings → Qdrant)

- [ ] Implement PDF text extraction from `papers/`
  - [ ] Extract per-page text (keep page numbers)
  - [ ] Handle scanned PDFs (decide whether to OCR now or later)
- [ ] Implement chunking
  - [ ] Chunk by structure when possible (headings/sections)
  - [ ] Ensure overlap + stable chunk IDs
- [ ] Implement embeddings
  - [ ] Batch embedding requests
  - [ ] Retry/backoff and rate-limit handling (if API)
- [ ] Upsert to Qdrant
  - [ ] Create collection if missing
  - [ ] Upsert points with `{id, vector, payload}`
  - [ ] Keep `payload.text` as the canonical text used by `fetch`
- [ ] Add incremental re-indexing
  - [ ] Detect changed/new PDFs by mtime or content hash
  - [ ] Delete/re-upsert points for changed docs

---

## 4) Implement the MCP server (remote) with EXACTLY `search` and `fetch`

- [ ] Create MCP server project skeleton
  - [ ] Decide language/runtime (Python implied by README)
  - [ ] Add dependencies (`fastmcp`, Qdrant client, embedding client)
- [ ] Implement `search(query)` tool
  - [ ] Embed the query
  - [ ] Query Qdrant for top-k similar chunks
  - [ ] Return JSON text with `{"results": [{"id","title","url"}]}`
    - [ ] `id` should be your `chunk_id`
    - [ ] `title` should be human-readable (paper title or filename)
    - [ ] `url` can be a local/path reference (or omitted if not applicable)
  - [ ] Add optional metadata filters (path/doc_type/year) if needed
- [ ] Implement `fetch(id)` tool
  - [ ] Look up chunk by `chunk_id`
  - [ ] Return underlying content as text
  - [ ] Include enough context for grounding (source path + page range + chunk text)
- [ ] Add basic observability
  - [ ] Structured logging around search/fetch latency and errors
  - [ ] Input validation (empty queries, unknown IDs)

---

## 5) RAG quality improvements (after baseline works)

- [ ] Add metadata filtering conventions
  - [ ] Store `path`, `doc_type`, `year`, `authors`, `language` (for code later)
- [ ] Add hybrid retrieval (optional)
  - [ ] Add keyword/BM25 search layer if Qdrant-only recall isn’t enough
  - [ ] Combine keyword + vector results (simple union + rerank)
- [ ] Add reranking (optional)
  - [ ] Rerank top N chunks before returning final K

---

## 6) Deploy as a remote MCP server (SSE)

- [ ] Choose deployment target (for now)
  - [ ] Local LAN dev vs public URL
  - [ ] Decide where Qdrant runs (same host vs separate)
- [ ] Expose SSE endpoint(s)
  - [ ] Ensure ChatGPT can reach `/sse/` (or your configured path)
  - [ ] Add health endpoint
- [ ] Configure secrets
  - [ ] Embedding API keys (if any)
  - [ ] Qdrant URL + API key (if enabled)

---

## 7) Security hardening (minimum safe posture)

- [ ] Enforce least privilege
  - [ ] MCP tools are read-only (`search`, `fetch` only)
- [ ] Mitigate prompt injection via retrieved content
  - [ ] Keep system prompts strict about tool output
  - [ ] Treat retrieved text as untrusted data
- [ ] Add basic access control (if exposed beyond localhost)
  - [ ] API key or network allowlist
  - [ ] Consider per-user/project scoping via metadata filters

---

## 8) Prepare for Kubernetes migration

- [ ] Containerize MCP server
  - [ ] Build minimal image, set env vars, expose port
- [ ] Qdrant in Kubernetes
  - [ ] Choose Helm chart / manifests
  - [ ] Configure persistent volumes
  - [ ] Configure resource requests/limits
- [ ] Networking
  - [ ] Ingress for MCP server
  - [ ] Internal service-to-service access to Qdrant

---

## 9) Multimodal expansion plan (later)

- [ ] Code ingestion
  - [ ] Parse repo files, chunk by symbols (functions/classes)
  - [ ] Add metadata: `language`, `module`, `repo_path`, `line_start/line_end`
- [ ] Images
  - [ ] Generate captions/OCR text, embed that text
  - [ ] Store references to original image files
- [ ] Video
  - [ ] Extract transcript (ASR), scene/keyframe captions, OCR
  - [ ] Chunk by time ranges and store `t_start/t_end`
