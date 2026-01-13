# ihv

\***\*DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH\*\***

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*SPLIT FILE EDITS INTO CHUNKS (<50 LINES) TO AVOID LINT ERRORS\*\***

\***\*IF YOU HAVE ERRORS AFTER EDITS, INCREMENTAL FIXES NOT BIG ONES\*\***

\***\*NEVER USE SLEEP COMMANDS >60 SECONDS\*\***

\***\*DON'T BE LAZY!\*\***

This repo is a small self-hosted RAG stack:

- Qdrant stores PDF “chunks” as vectors + rich payload metadata.
- A FastMCP server exposes exactly two MCP tools: `search(query)` and `fetch(id)`.
- ChatGPT can call the server over SSE (the `/sse` endpoint) and retrieve grounded chunks.

Tool result shapes follow the OpenAI MCP guide (JSON-encoded strings in a single `text` content
item):

- `search(query)` returns `{"results": [{"id","title","url"}, ...]}`
- `fetch(id)` returns `{"id","title","text","url","metadata"}`

## Project decisions (already baked in)

- Embeddings: local `fastembed` model `BAAI/bge-base-en-v1.5`
- Vector size: `768`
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

## 2) Run Qdrant locally

```bash
docker run -d --name ihv-qdrant \
  -p 6333:6333 -p 6334:6334 \
  -v "$PWD/qdrant_storage:/qdrant/storage" \
  qdrant/qdrant
```

Qdrant should be reachable at `http://localhost:6333`.

## 2b) Run Qdrant on Kubernetes (manifest)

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

## 2c) Run the MCP server on Kubernetes (Service + Ingress)

This repo includes minimal manifests for running the MCP server as a Deployment that talks to
the in-cluster Qdrant Service (`http://qdrant:6333`).

Build and push an MCP-only image (no Qdrant) using [Dockerfile.mcp](Dockerfile.mcp), then
update `image: ihv-mcp:latest` in [k8s/mcp/mcp.yaml](k8s/mcp/mcp.yaml) to your registry.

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
    ingestion-only state (`/app/data/index_state.json`)
- On container start, the pod symlinks `/app/papers -> /storage/papers` and
  `/app/data -> /storage/data`.
- The Deployment uses `strategy: Recreate` for conservative rollouts.

To upload PDFs into the running pod:

```bash
pod=$(kubectl -n ordingj get pod -l app=ihv-mcp -o jsonpath='{.items[0].metadata.name}')
kubectl -n ordingj cp papers/. "$pod":/app/papers/
```

If `kubectl cp` fails on macOS (some tar/filename edge cases), use a tar stream instead:

```bash
pod=$(kubectl -n ordingj get pod -l app=ihv-mcp -o jsonpath='{.items[0].metadata.name}')
tar -cf - -C papers . | kubectl -n ordingj exec -i "$pod" -- tar -xf - -C /app/papers
```

Expose it via Ingress:

```bash
kubectl apply -f k8s/mcp/ingress.yaml
```

Notes:

- NRP Nautilus: the Ingress manifest is configured for `ingressClassName: haproxy` and a
  `*.nrp-nautilus.io` hostname (see <https://nrp.ai/documentation/userdocs/tutorial/basic2/>).
- Choose a unique host under `*.nrp-nautilus.io` and your namespace (this repo currently uses
  `ihv-mcp-ordingj.nrp-nautilus.io` in [k8s/mcp/ingress.yaml](k8s/mcp/ingress.yaml)).
- The MCP server serves SSE at `/sse/` (so your external URL should end in `/sse/`). For
  convenience, `/sse` redirects → `/sse/`.

Verify external access (HTTPS):

```bash
curl -fsS -i https://ihv-mcp-ordingj.nrp-nautilus.io/health
```

Expected response:

- `HTTP/2 200`
- `{"status":"ok"}`

### Optional: run everything in one Docker container (Qdrant + MCP server)

If you want a single container that runs both Qdrant and the MCP server:

```bash
docker build -t ihv-bundled .

docker run --rm --name ihv-bundled \
  -p 6333:6333 -p 6334:6334 \
  -p 9291:9291 \
  -v "$PWD/qdrant_storage:/qdrant/storage" \
  ihv-bundled
```

- Qdrant is available on `http://localhost:6333` (so you can still run
  `scripts/index_papers.py` from your host).
- The MCP server is available at `http://localhost:9291/sse`.

You can override server settings with `-e` (for example, `-e MCP_PORT=9291`).

## 3) Index your PDFs (papers/ → Qdrant)

Put PDFs in `papers/`, then run incremental indexing:

```bash
python scripts/index_papers.py \
  --papers-dir papers \
  --collection ihv_chunks \
  --qdrant-url http://localhost:6333 \
  --state data/index_state.json
```

If your Qdrant requires auth, set `QDRANT_API_KEY` in the environment.

While testing, you can cap work:

```bash
python scripts/index_papers.py \
  --papers-dir papers \
  --collection ihv_chunks \
  --qdrant-url http://localhost:6333 \
  --state data/index_state.json \
  --max-files 1
```

### Optional: hierarchical parent/child indexing

To also index parent chunks (enables parent expansion at retrieval time), pass
`--parent-target-tokens`/`--parent-overlap-tokens`. When hierarchical chunks exist, the server
can retrieve via child chunks and expand results with parent context.

Recommended settings (used by the Kubernetes GPU ingestion Job):

```bash
python scripts/index_papers.py \
  --papers-dir papers \
  --collection ihv_chunks \
  --qdrant-url http://localhost:6333 \
  --state data/index_state.json \
  --target-tokens 300 \
  --overlap-tokens 50 \
  --parent-target-tokens 1200 \
  --parent-overlap-tokens 150
```

Indexing state notes:

- The state file includes an `index_config` hash so config changes trigger reindexing.
- You can force a full reindex with `--force`.
- You can wipe and recreate the collection with `--recreate-collection` (destructive).

### Optional: confirm chunk counts

This repo includes a helper that prints total points and the breakdown by `chunk_level`:

```bash
python scripts/qdrant_counts.py --url http://localhost:6333 --collection ihv_chunks
```

If Qdrant is in Kubernetes:

```bash
kubectl -n ordingj port-forward svc/qdrant 6333:6333
python scripts/qdrant_counts.py --url http://127.0.0.1:6333 --collection ihv_chunks
```

## 3c) Index code repositories (optional)

To enable semantic search over code (functions, classes, methods), use the code indexing
script:

```bash
python scripts/index_code.py \
  --repo-root . \
  --collection ihv_code \
  --qdrant-url http://localhost:6333 \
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

## 3d) Index images (optional)

To enable semantic search over images via OCR text extraction:

```bash
python scripts/index_images.py \\
  --images-dir images \\
  --collection ihv_images \\
  --qdrant-url http://localhost:6333 \\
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
- `--use-caption` — generate image captions (requires vision model, not yet implemented)
- `--max-files` — limit files for testing
- `--force-reindex` — force reindex all files

Image chunks include metadata:

- `width`, `height` — image dimensions
- `format` — image format (e.g., "JPEG", "PNG")
- `image_url` — path/reference to original image

## 3b) Optional: GPU-accelerated embeddings (Kubernetes)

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
kubectl -n ordingj delete job ihv-ingest-gpu --ignore-not-found
kubectl -n ordingj apply -f k8s/mcp/ingest-gpu-job.yaml
kubectl -n ordingj logs -f job/ihv-ingest-gpu
```

## 4) Run the MCP server (SSE)

```bash
export QDRANT_URL=http://localhost:6333
export QDRANT_COLLECTION=ihv_chunks

# optional: only if Qdrant requires auth
# export QDRANT_API_KEY=...

python scripts/run_mcp_server.py
```

Optional retrieval knobs:

```bash
# hybrid retrieval (vector + keyword BM25)
# export HYBRID_RETRIEVAL=0

# rerank top-N candidates locally before returning top-k
# export RERANKING=1
```

By default, the server listens on `0.0.0.0:9291` and serves SSE at `/sse` (override with
`MCP_PORT`).

The server also exposes a lightweight health check endpoint:

- `GET /health` → `{ "status": "ok" }`

## 5) Connect it to ChatGPT

ChatGPT must be able to reach your server over the network. `localhost` usually won’t work
unless ChatGPT is running on the same host and is allowed to connect to it.

You need an accessible URL like:

- `http://<your-hostname-or-ip>:9291/sse`

Then, in ChatGPT’s MCP/Connectors settings, add your MCP server URL.

### Local LAN (recommended first deployment target)

If you’re running the MCP server on your laptop/desktop and want ChatGPT to reach it from the
same LAN:

- Ensure the server binds to all interfaces (default): `MCP_HOST=0.0.0.0`
- Ensure the port is reachable from other devices on the LAN (default: `9291`)
- Use your machine’s LAN IP/hostname in the MCP URL:
  - `http://<lan-ip>:9291/sse`

If you’re unsure of your LAN IP, you can find it in macOS System Settings → Network.

### Public HTTPS URL (ngrok)

If you need ChatGPT to reach your MCP server from outside your LAN, the quickest way is to
create a temporary public HTTPS tunnel.

1. Install + authenticate ngrok (once):

```bash
ngrok config add-authtoken <your-token>
```

1. Start your MCP server as usual (it must be listening on `0.0.0.0:9291`).

2. Create a tunnel to your local MCP port:

```bash
ngrok http 127.0.0.1:9291
```

ngrok will print a forwarding URL like `https://<something>.ngrok-free.app`.

1. In ChatGPT’s MCP/Connectors settings, use:

- `https://<something>.ngrok-free.app/sse`

Notes:

- Free ngrok URLs change each time you start the tunnel.
- Treat this as a dev/test path; if you expose this beyond localhost, consider adding access
  control (API key / allowlist) before relying on it.

## 6) Autostart on macOS (LaunchAgent)

If you want the MCP server + ngrok tunnel to start automatically on login, this repo includes a
LaunchAgent installer.

Prereqs:

- You’ve created your virtualenv at `.venv/` and installed `requirements.txt`
- `ngrok` is installed and authenticated (`ngrok config add-authtoken ...`)

Install + start the LaunchAgent:

```bash
chmod +x scripts/*.sh
./scripts/install_launchagent.sh
```

Uninstall:

```bash
./scripts/uninstall_launchagent.sh
```

Logs are written to `~/Library/Logs/ihv/`.

## 7) Quick sanity check

Once connected, ChatGPT should be able to:

- call `search("...")` and get `{ "results": [ {"id","title","url"}, ... ] }`
- call `fetch(<id>)` and receive the chunk text plus source context (path + page range)

You can also run a simple automated smoke test (expects the server to be running):

```bash
python scripts/smoke_mcp_sse.py --base-url http://localhost:9291
```

⸻
