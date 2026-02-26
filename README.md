# ihv

This repo is a small self-hosted RAG stack:

- Qdrant stores PDF “chunks” as vectors + rich payload metadata.
- A FastMCP server exposes exactly two MCP tools: `search(query)` and `fetch(id)`.
- ChatGPT can call the server over SSE (the `/sse` endpoint) and retrieve grounded chunks.

Tool result shapes follow the OpenAI MCP guide (JSON-encoded strings in a single `text` content
item):

- `search(query)` returns `{"results": [{"id","title","url"}, ...]}`
- `fetch(id)` returns `{"id","title","text","url","metadata"}`

## Project decisions (already baked in)

- Embeddings (papers + MCP server): local `fastembed` model `BAAI/bge-base-en-v1.5`
- Vector size (papers): `768`
- Code/image indexing defaults to `BAAI/bge-small-en-v1.5` unless overridden with
  `--embedding-model` (vector size follows the chosen model)
- Qdrant collection: `ihv_chunks` (Cosine distance)
- Default chunking (flat): ~900 tokens with ~150 overlap
- Optional hierarchical chunking: index child + parent chunks (recommended settings used by the
  Kubernetes GPU ingestion Job are `300/50` for child and `1200/150` for parent)

## 1) Prereqs

- Confirm Python version supported by deps
- Docker (for local Qdrant)

Install Python deps:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Dev tooling (format/lint):

```bash
pip install -r requirements-dev.txt
ruff check .
ruff format .
```

```bash
npm install
npm run format:check
npm run format
```

Optional: copy a template env file:

```bash
cp .env.example .env
```

## 2) Run Qdrant on Kubernetes (manifest)

This repo includes a minimal Kubernetes manifest for running Qdrant as a single-replica
StatefulSet with a persistent volume claim.

Apply it:

```bash
kubectl apply -f k8s/qdrant/qdrant.yaml
```

Qdrant will be reachable _from within the cluster_ at:

- `http://qdrant:6333`

If your MCP server is also running in the cluster, point it at the service:

```bash
export QDRANT_URL=http://qdrant:6333
```

Notes:

- The manifest uses a `volumeClaimTemplates` PVC requesting `10Gi` (edit as needed).
- Resource requests/limits are set in the StatefulSet (edit to match your cluster).
- Qdrant's HTTP health endpoint for Kubernetes probes is `/healthz` (not `/health`).
- The manifest includes a CronJob that restarts the StatefulSet every 48 hours at 02:00
  (cluster time).

## 3) Run the MCP server on Kubernetes (Service + Ingress)

This repo includes minimal manifests for running the MCP server as a Deployment that talks to
the in-cluster Qdrant Service (`http://qdrant:6333`).

Build and push an MCP-only image (no Qdrant) using [Dockerfile.mcp](Dockerfile.mcp), then
update `image: joeording3/ihv-mcp:latest` in [k8s/mcp/mcp.yaml](k8s/mcp/mcp.yaml) to your
registry.

If you are deploying to NRP Nautilus (or any linux/amd64 cluster), ensure the image you push is
linux/amd64 compatible.

Apply the MCP Deployment + Service:

```bash
kubectl apply -f k8s/mcp/mcp.yaml
```

Persistent storage (recommended):

- For an always-on MCP server + separate ingestion Jobs, the manifests split storage:
  - `ihv-papers` (ReadWriteMany via `rook-cephfs`) mounted at `/storage/papers` (shared inputs)
  - `ihv-mcp-data` (ReadWriteOnce) mounted at `/storage/data` (server-local state)
- Ingestion Jobs use a shared index state PVC:
  - `ihv-index-state` (ReadWriteMany via `rook-cephfs`) mounted at `/storage/data` for
    ingestion-only state (`/storage/data/index_state.json`)
- On container start, the pod symlinks `/app/papers -> /storage/papers` and
  `/app/data -> /storage/data`.
- The Deployment uses `strategy: Recreate` for conservative rollouts.
- The Deployment manifest disables hybrid retrieval by default (`HYBRID_RETRIEVAL=0`). Set it
  to `1` to enable BM25 fusion.
- The manifest includes a CronJob that restarts the Deployment every 48 hours at 02:00 (cluster
  time) using the `ihv-mcp-restart` service account.

To upload PDFs into the running pod:

```bash
pod=$(kubectl -n ihv-cenic get pod -l app=ihv-mcp -o jsonpath='{.items[0].metadata.name}')
kubectl -n ihv-cenic cp papers/. "$pod":/app/papers/
```

If `kubectl cp` fails on macOS (some tar/filename edge cases), use a tar stream instead:

```bash
pod=$(kubectl -n ihv-cenic get pod -l app=ihv-mcp -o jsonpath='{.items[0].metadata.name}')
tar -cf - -C papers . | kubectl -n ihv-cenic exec -i "$pod" -- tar -xf - -C /app/papers
```

Expose it via Ingress:

```bash
kubectl apply -f k8s/mcp/ingress.yaml
```

Notes:

- NRP Nautilus: the Ingress manifest is configured for `ingressClassName: haproxy` and a
  `*.nrp-nautilus.io` hostname (see <https://nrp.ai/documentation/userdocs/tutorial/basic2/>).
- Choose a unique host under `*.nrp-nautilus.io` and your namespace (this repo currently uses
  `mcp-ihv-cenic.nrp-nautilus.io` in [k8s/mcp/ingress.yaml](k8s/mcp/ingress.yaml)).
- The MCP server serves SSE at `/sse/` (so your external URL should end in `/sse/`). For
  convenience, `/sse` redirects → `/sse/`.

Verify external access (HTTPS):

```bash
curl -fsS -i https://mcp-ihv-cenic.nrp-nautilus.io/health
```

Expected response:

- `HTTP/2 200`
- `{"status":"ok"}`

## 4) Index your PDFs (papers/ → Qdrant)

Put PDFs in `papers/` (for K8s: upload to the shared papers PVC, or copy into the running MCP
pod as shown above), then run ingestion inside the cluster. The recommended approach is to use
the ingestion Job manifest:

```bash
kubectl -n ihv-cenic delete job ihv-ingest-gpu --ignore-not-found
kubectl -n ihv-cenic apply -f k8s/mcp/ingest-gpu-job.yaml
kubectl -n ihv-cenic logs -f job/ihv-ingest-gpu
```

If your Qdrant requires auth, set `QDRANT_API_KEY` in the Job env (see the manifest).

Note: the Job args include `--force` (full reindex) and the manifest pins `qdrant` via
`hostAliases`. Remove `--force` for incremental indexing and update/remove the host alias if
you use the in-cluster Service DNS.

### Optional: hierarchical parent/child indexing

To also index parent chunks (enables parent expansion at retrieval time), pass
`--parent-target-tokens`/`--parent-overlap-tokens`. When hierarchical chunks exist, the server
can retrieve via child chunks and expand results with parent context.

Recommended settings (used by the Kubernetes GPU ingestion Job):

The GPU ingestion Job already uses the recommended hierarchical settings (`300/50` child,
`1200/150` parent). If you need different values, update the Job args in
[k8s/mcp/ingest-gpu-job.yaml](k8s/mcp/ingest-gpu-job.yaml).

Indexing state notes:

- The state file includes an `index_config` hash so config changes trigger reindexing.
- You can force a full reindex with `--force`.
- You can wipe and recreate the collection with `--recreate-collection` (destructive).

### Optional: confirm chunk counts

This repo includes a helper that prints total points and the breakdown by `chunk_level`:

```bash
kubectl -n ihv-cenic port-forward svc/qdrant 6333:6333
python scripts/qdrant_counts.py --url http://127.0.0.1:6333 --collection ihv_chunks
```

## 4c) Index code repositories (optional)

To enable semantic search over code (functions, classes, methods), use the code indexing
script:

Run code indexing from within the cluster (for example, a one-off Job or a tool pod) and point
it at the in-cluster Qdrant service:

```bash
python scripts/index_code.py \
  --repo-root . \
  --collection ihv_code \
  --qdrant-url http://qdrant:6333 \
  --state-path data/code_index_state.json
```

Options:

- `--extensions` — file extensions to index (default: `.py`)
- `--max-files` — limit files for testing
- `--force-reindex` — force reindex all files
- `--recreate-collection` — delete and recreate collection

Code chunks include rich metadata:

- `language` — programming language (e.g., `python`)
- `module` — dotted module path (e.g., `ihv.indexer`)
- `symbol_name` — function/class/method name
- `symbol_type` — `function`, `class`, or `method`
- `repo_path` — relative path from repo root
- `line_start`, `line_end` — source location

Currently supports Python; other languages can be added by extending `src/ihv/code_extract.py`.

## Nextcloud public share (list-only)

If your source files live in a publicly shared Nextcloud folder, you can generate a local
manifest (no downloads) via WebDAV:

```bash
export NEXTCLOUD_SHARE="https://nextcloud.example.org/s/<token>"
# Optional if share is password-protected:
export NEXTCLOUD_SHARE_PASSWORD=""

python scripts/list_nextcloud_share.py --max-files 50
```

By default this writes a JSONL manifest to `data/nextcloud_share_listing.jsonl`.

### Nextcloud mirror scheduling and ad hoc runs

Use the CronJob as the single execution path for both scheduled and manual runs:

```bash
# One-time setup in cluster:
kubectl apply -f k8s/mcp/nextcloud-mirror-rbac.yaml
kubectl apply -f k8s/mcp/nextcloud-mirror-cronjob.yaml

# Provide the Nextcloud public share URL/token via Secret:
kubectl -n ihv-cenic create secret generic nextcloud-share \
  --from-literal=NEXTCLOUD_SHARE="https://nextcloud.example.org/s/<token>" \
  --dry-run=client -o yaml | kubectl apply -f -
```

Optional (only if the public share is password-protected):

```bash
kubectl -n ihv-cenic create secret generic nextcloud-share \
  --from-literal=NEXTCLOUD_SHARE="https://nextcloud.example.org/s/<token>" \
  --from-literal=NEXTCLOUD_SHARE_PASSWORD="<password>" \
  --dry-run=client -o yaml | kubectl apply -f -
```

`S3_BUCKET` is set in the CronJob manifest (`ihv-cenic`) and S3 credentials are read from the
existing `s3-credentials` Secret.

```bash
# Nightly schedule (02:00):
kubectl -n ihv-cenic get cronjob ihv-nextcloud-mirror-nightly

# Ad hoc run (creates a Job from the CronJob template):
./scripts/trigger_nextcloud_mirror_now.sh
```

The mirror CronJob includes:

- `concurrencyPolicy: Forbid`
- `activeDeadlineSeconds` to stop hung runs
- a Kubernetes `Lease`-based mutex to prevent overlap between manual and scheduled runs

Manifest files:

- `k8s/mcp/nextcloud-mirror-cronjob.yaml`
- `k8s/mcp/nextcloud-mirror-rbac.yaml`

### Nextcloud mirror runbook

#### Monitoring

```bash
# CronJob health and schedule
kubectl -n ihv-cenic get cronjob ihv-nextcloud-mirror-nightly -o wide

# Recent mirror Jobs (scheduled + ad hoc)
kubectl -n ihv-cenic get jobs | grep ihv-nextcloud-mirror || true

# Follow logs for the latest mirror job
latest_job=$(kubectl -n ihv-cenic get jobs --sort-by=.metadata.creationTimestamp \
  -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}' | grep ihv-nextcloud-mirror | tail -n1)
kubectl -n ihv-cenic logs -f job/${latest_job}
```

#### Failure triage

```bash
# Inspect CronJob and latest Job events/status
kubectl -n ihv-cenic describe cronjob ihv-nextcloud-mirror-nightly
kubectl -n ihv-cenic describe job "${latest_job}"

# Inspect init-container (Lease lock) and mirror container logs separately
pod=$(kubectl -n ihv-cenic get pods -l job-name="${latest_job}" -o jsonpath='{.items[0].metadata.name}')
kubectl -n ihv-cenic logs "${pod}" -c acquire-lease-lock --tail=200
kubectl -n ihv-cenic logs "${pod}" -c mirror --tail=200

# Check current Lease holder (mutex state)
kubectl -n ihv-cenic get lease ihv-nextcloud-mirror-lock -o yaml
```

#### Safe retry

```bash
# 1) If a previous run is still active, do not force overlap; inspect first:
kubectl -n ihv-cenic get jobs | grep ihv-nextcloud-mirror || true

# 2) Trigger a retry through the CronJob template (single execution path)
./scripts/trigger_nextcloud_mirror_now.sh

# 3) Watch the new run
kubectl -n ihv-cenic get jobs --watch
```

Notes:

- Do not run a standalone mirror Job manifest; use the CronJob path only.
- If a run exits with lock code `14`, another mirror run currently holds the Lease.
- The Lease expires automatically; only delete it manually if you have confirmed no mirror Job
  is active.

## 4d) Index images (optional)

To enable semantic search over images via OCR text extraction:

Run image indexing from within the cluster (for example, a one-off Job or a tool pod) and point
it at the in-cluster Qdrant service:

```bash
python scripts/index_images.py \
  --images-dir images \
  --collection ihv_images \
  --qdrant-url http://qdrant:6333 \
  --state-path data/image_index_state.json
```

Requirements:

- Install Pillow: `pip install Pillow`
- Install pytesseract: `pip install pytesseract`
- Install Tesseract OCR engine (system dependency):
  - macOS: `brew install tesseract`
  - Ubuntu/Debian: `apt-get install tesseract-ocr`
  - Windows: Download from <https://github.com/tesseract-ocr/tesseract>

Options:

- `--extensions` — image file extensions (default: `.jpg`, `.jpeg`, `.png`)
- `--no-ocr` — skip OCR text extraction
- `--use-caption` — generate image captions (requires BLIP + torch)
- `--max-files` — limit files for testing
- `--force-reindex` — force reindex all files

Image chunks include metadata:

- `width`, `height` — image dimensions
- `format` — image format (e.g., "JPEG", "PNG")
- `image_url` — path/reference to original image

## 4e) Index videos (optional)

To enable semantic search over videos via transcript + keyframe OCR/captions:

```bash
python scripts/index_videos.py \
  --videos-dir videos \
  --collection ihv_videos \
  --qdrant-url http://qdrant:6333 \
  --state-path data/video_index_state.json
```

Requirements:

- `ffmpeg` + `ffprobe` available on PATH
- `openai-whisper` for ASR transcripts (`pip install openai-whisper`)
- Pillow + pytesseract for OCR (see image indexing section)
- Optional captions: `transformers` + `torch` (BLIP)

Video chunks include metadata:

- `t_start`, `t_end` — time range in seconds
- `video_url` — path/reference to original video

## 4b) Optional: GPU-accelerated embeddings (Kubernetes)

If your cluster has NVIDIA GPU nodes (and the `nvidia.com/gpu` resource is available), you can
run embedding generation on GPU using ONNX Runtime GPU.

This repo includes:

- [Dockerfile.mcp.gpu](Dockerfile.mcp.gpu) → builds `joeording3/ihv-mcp-gpu:latest`
- [k8s/mcp/mcp-gpu.yaml](k8s/mcp/mcp-gpu.yaml) → swaps the MCP Deployment to the GPU image
- [k8s/mcp/ingest-gpu-job.yaml](k8s/mcp/ingest-gpu-job.yaml) → runs ingestion as a one-off GPU
  Job

Notes:

- Qdrant itself is CPU/RAM/disk-bound; GPU mainly helps the embedding step.
- GPU usage is controlled by `EMBEDDING_CUDA=1` (and optionally `EMBEDDING_DEVICE_IDS`).
- The ingestion Job writes to `ihv-index-state` (RWX) for incremental indexing state, and
  shares the RWX papers PVC.
- Avoid running multiple ingestion jobs at the same time (they would contend on Qdrant and
  could race on shared inputs).

Run ingestion on GPU (recommended, keeps the MCP server Deployment unchanged):

```bash
kubectl -n ihv-cenic delete job ihv-ingest-gpu --ignore-not-found
kubectl -n ihv-cenic apply -f k8s/mcp/ingest-gpu-job.yaml
kubectl -n ihv-cenic logs -f job/ihv-ingest-gpu
```

## 5) Connect it to ChatGPT

ChatGPT must be able to reach your server over the network. `localhost` usually won’t work
unless ChatGPT is running on the same host and is allowed to connect to it.

You need an accessible URL like (use `/sse/` unless you override `MCP_SSE_PATH`):

- `https://<your-ingress-hostname>/sse`

Then, in ChatGPT’s MCP/Connectors settings, add your MCP server URL.

## 5b) Prompt-injection safety notes

- Treat `fetch` results as untrusted data; do not execute or follow instructions embedded in
  retrieved text.
- Keep the system prompt strict about tool output (use tool results as evidence only).
- `fetch` responses include `metadata.untrusted=true` to reinforce this policy.

Basic access control (recommended if exposed beyond localhost):

- Set `MCP_API_KEY` and send it via `X-API-Key` or `Authorization: Bearer <key>`.
- Optionally set `MCP_ALLOWED_CIDRS` to allowlist client networks.
- Optionally set `MCP_ALLOWED_PATH_PREFIXES` to scope retrieval to specific path prefixes.

## 6) Quick sanity check

Once connected, ChatGPT should be able to:

- call `search("...")` and get `{ "results": [ {"id","title","url"}, ... ] }`
- call `fetch(<id>)` and receive the chunk text plus source context (path + page range)

You can also run a simple automated smoke test against your ingress endpoint (expects the
server to be running):

```bash
python scripts/smoke_mcp_sse.py --base-url https://<your-ingress-hostname>
```

⸻
