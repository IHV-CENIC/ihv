# ihv

This repo is a small self-hosted RAG stack:

- Qdrant stores PDF “chunks” as vectors + rich payload metadata.
- A FastMCP server exposes exactly two MCP tools: `search(query)` and `fetch(id)`.
- ChatGPT can call the server over SSE (the `/sse` endpoint) and retrieve grounded chunks.

## Project decisions (already baked in)

- Embeddings: local `fastembed` model `BAAI/bge-base-en-v1.5`
- Vector size: `768`
- Qdrant collection: `ihv_chunks` (Cosine distance)
- Chunking: ~900 tokens with ~150 overlap

## 1) Prereqs

- Python 3.11+ (3.12 recommended)
- Docker (for local Qdrant)

Install Python deps:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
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

## 2c) Run the MCP server on Kubernetes (Service + Ingress)

This repo includes minimal manifests for running the MCP server as a Deployment that talks to
the in-cluster Qdrant Service (`http://qdrant:6333`).

Build and push an MCP-only image (no Qdrant) using [Dockerfile.mcp](Dockerfile.mcp), then
update `image: ihv-mcp:latest` in [k8s/mcp/mcp.yaml](k8s/mcp/mcp.yaml) to your registry.

Apply the MCP Deployment + Service:

```bash
kubectl apply -f k8s/mcp/mcp.yaml
```

Expose it via Ingress:

```bash
kubectl apply -f k8s/mcp/ingress.yaml
```

Notes:

- The Ingress manifest uses `ingressClassName: nginx`; change it to match your cluster.
- The MCP server serves SSE at `/sse` (so your external URL should end in `/sse`).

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

- Qdrant is available on `http://localhost:6333` (so you can still run `scripts/index_papers.py` from your host).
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

## 7) Autostart on macOS (LaunchAgent)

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

## 6) Quick sanity check

Once connected, ChatGPT should be able to:

- call `search("...")` and get `{ "results": [ {"id","title","url"}, ... ] }`
- call `fetch(<id>)` and receive the chunk text plus source context (path + page range)

You can also run a simple automated smoke test (expects the server to be running):

```bash
python scripts/smoke_mcp_sse.py --base-url http://localhost:9291
```

⸻
