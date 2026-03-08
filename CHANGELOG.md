# Changelog

## 2026-03-07

- **S3 local mounts**: Set explicit macOS `rclone mount --volname` defaults so Finder shows
  stable names like `ihv-cenic` instead of generated `s3{...}` labels; add CLI/env overrides
  for root and import/export mount names, and document usage in `splat/README.md`.
- **S3 local mounts**: Standardize local mount defaults to `~/mnt/ihv-cenic` (no hardcoded
  username paths) and add aggressive, configurable directory/stat caching defaults for both
  `rclone` and `s3fs` mount paths.

## 2026-02-24

- **Nextcloud ingestion**: Add public-share WebDAV support and listing-only inventory script
  (`src/ihv/nextcloud_share.py`, `scripts/list_nextcloud_share.py`).
- **Kubernetes**: Add nightly Nextcloud→S3 mirror CronJob at 02:00 targeting
  `s3://ihv-splat-ordingj-e9076de2/IHV_UPLOAD/` (`k8s/mcp/nextcloud-mirror-cronjob.yaml`).
- **Kubernetes**: Add scoped RBAC + ServiceAccount for a Lease-based mutex that prevents
  overlap between scheduled and manual mirror runs (`k8s/mcp/nextcloud-mirror-rbac.yaml`).
- **Reliability**: Add `activeDeadlineSeconds` to force-stop hung mirror runs and keep
  `concurrencyPolicy: Forbid`.
- **Ops workflow**: Add CronJob-based ad hoc trigger helper and document single execution path
  (`scripts/trigger_nextcloud_mirror_now.sh`, `README.md`).
- **Documentation**: Add an operations runbook subsection for Nextcloud mirror monitoring,
  failure triage, and safe retries (`README.md`).
- **Cleanup**: Remove standalone mirror Job manifest so mirror runs are created from CronJob
  template only (`k8s/mcp/nextcloud-mirror-job.yaml`).
- **Storage config**: Switch active S3 target bucket from `ihv-splat-ordingj-e9076de2` to
  `ihv-cenic` in mirror config/docs and local env defaults.

## 2026-01-22

- **Documentation**: Confirm MCP restart CronJob configuration and close the TODO task.
- **Kubernetes**: Add a Qdrant restart CronJob (every 48 hours at 02:00) with scoped RBAC.
- **Kubernetes**: Add resource requests/limits for the Qdrant restart CronJob to satisfy
  Gatekeeper.
- **Kubernetes**: Bump kubectl image tags for restart CronJobs to a valid release.
- **Kubernetes**: Switch restart CronJobs to the official kubectl image registry and align
  resource ratios.
- **Kubernetes**: Call kubectl directly in restart CronJobs (image has no shell).

## 2026-01-21

- **Kubernetes**: Add an MCP restart CronJob (every 48 hours at 02:00) with scoped RBAC.
- **Video ingestion**: Add ASR + keyframe OCR/caption indexing with time-range chunking.
- **Image captions**: Enable optional BLIP-based captioning when dependencies are installed.
- **Splat docs**: Record H4 PLY header validation and note viewer verification guidance.
- **Security**: Tag `fetch` metadata as untrusted and document prompt-injection handling.
- **Security**: Add API key/CIDR access control and optional path prefix scoping.
- **Shell scripts**: Apply shfmt and resolve shellcheck warnings in splat and MCP helper
  scripts.

## 2026-01-20

- **Documentation**: Replace the splat RBAC RoleBinding heredoc example with a file-based
  manifest and apply command.
- **Splat RBAC**: Add gitlab RoleBinding and service-account token Secret manifests, and
  document the file-based Secret example.

## 2026-01-19

- **VS Code terminal**: Override macOS zsh profile/args in workspace settings to avoid the
  failing venv activation wrapper when launching integrated terminals.
- **VS Code terminal**: Run zsh without login args to avoid .zshrc failures killing the
  integrated terminal.
- **Documentation**: Reconcile README script examples and defaults (image indexing line
  continuations, embedding defaults, and `MCP_SSE_PATH` guidance).
- **Documentation**: Remove local MCP/Qdrant run paths and tailor README to Kubernetes-only
  deployment and ingress access.
- **S3 tooling**: Auto-detect the rclone binary (prefer official) in the bucket-root mount
  helper.

## 2026-01-15

- **Splat H4 defaults**: Updated the H4 scene env files to use the gsplat-enabled trainer image
  tag and explicitly enable Gaussian splat PLY exports.
- **Splat trainer**: Prefer `--steps-per-save` over deprecated logging flags to avoid
  `ns-train` argument errors during training.
- **Splat COLMAP runner**: Switched the COLMAP runner image to a CUDA-enabled prebuilt COLMAP
  base image (`colmap/colmap:20231022.10`).
- **Splat image builds**: Use the public ECR AWS CLI image in Kaniko build Jobs to avoid Docker
  Hub pull failures.

## 2026-01-13

- **Documentation**: Added verbose module/class/function docstrings across `src/ihv/` and
  module-level docstrings across Python entrypoint scripts, plus header comments for key
  shell/Kubernetes/Helm assets, to make the codebase easier to understand and maintain.

## 2026-01-10

- **Code ingestion**: Added support for indexing code repositories
  - New module `src/ihv/code_extract.py` for extracting Python symbols (functions, classes,
    methods)
  - Extended `src/ihv/chunking.py` with `CodeSymbolRecord` and `chunk_code_symbols()` for
    code-specific chunking
  - Added `index_code_files()` function in `src/ihv/indexer.py` to index code files into Qdrant
  - New script `scripts/index_code.py` for command-line code indexing
  - Code chunks include metadata: `language`, `module`, `repo_path`, `line_start`, `line_end`,
    `symbol_name`, `symbol_type`
- **Image ingestion**: Added support for indexing images via OCR and captioning
  - New module `src/ihv/image_extract.py` for extracting text from images via OCR (Tesseract)
    and optional captioning
  - Extended `src/ihv/chunking.py` with `ImageTextChunk` and `chunk_images()` for
    image-specific chunking
  - Added `index_images()` function in `src/ihv/indexer.py` to index images into Qdrant
  - New script `scripts/index_images.py` for command-line image indexing
  - Image chunks include metadata: `width`, `height`, `format`, `image_url`
  - Optional dependencies documented in `requirements.txt`: `Pillow` and `pytesseract`

## 2026-01-06

- Decide on embeddings: local `BAAI/bge-base-en-v1.5` with 768-dim vectors for the Qdrant
  collection.
- Decide canonical IDs: deterministic UUIDv5 for `doc_id`/`chunk_id`.
- Decide PDF chunking policy: ~900-token chunks with ~150-token overlap.
- Validate local Qdrant workflow and document detached Docker run command.
- Decide Qdrant collection: `ihv_chunks` with Cosine distance.
- Add initial PDF per-page text extraction script (`scripts/extract_papers.py`).
- Add chunking module + CLI to produce stable, overlap-aware chunks (`src/ihv/chunking.py`,
  `scripts/chunk_pages.py`).
- Add local embedding + Qdrant upsert scripts (`src/ihv/embeddings.py`,
  `scripts/embed_chunks.py`, `scripts/upsert_points.py`).
- Update Python dependencies for embeddings/Qdrant client (`requirements.txt`).
- Add incremental indexer to skip unchanged PDFs and delete/re-upsert changed docs
  (`scripts/index_papers.py`, `src/ihv/indexer.py`).
- Add MCP server exposing exactly `search` and `fetch` backed by Qdrant
  (`src/ihv/mcp_server.py`, `scripts/run_mcp_server.py`).
- Add hybrid retrieval in `search` by combining Qdrant vector hits with a lightweight BM25
  keyword scorer.
- Add optional reranking of top-N `search` candidates (enable with `RERANKING=1`).
- Rewrite README as a concise setup/tutorial for running Qdrant + indexing PDFs + connecting
  the MCP server from ChatGPT.
- Choose Local LAN as the initial deployment target and document the LAN URL shape for ChatGPT
  (`http://<lan-ip>:9291/sse`).
- Add `GET /health` endpoint and an SSE smoke test script (`scripts/smoke_mcp_sse.py`).
- Add `QDRANT_API_KEY` support across Qdrant clients and provide `.env.example` for deployment
  configuration.
- Add `doc_type` and `path` metadata to Qdrant payloads for future filtering.
- Add best-effort PDF metadata extraction and propagate `authors`/`year`/`language` into chunk
  payloads.
- Add a single-container Docker image that bundles Qdrant + the MCP server (`Dockerfile`,
  `docker/supervisord.conf`).
- Add Kubernetes manifests to run Qdrant as a persistent single-replica StatefulSet
  (`k8s/qdrant/qdrant.yaml`) and document in-cluster usage.
- Add an MCP-only container definition (`Dockerfile.mcp`) plus Kubernetes
  Service/Deployment/Ingress manifests for exposing the MCP server in-cluster (`k8s/mcp/*`).
- Document how to create a public HTTPS tunnel for the MCP server via ngrok (plus a small
  helper script).
- Add a macOS LaunchAgent + bootstrap script to auto-start the MCP server and ngrok tunnel on
  login, and fix the ngrok helper invocation.

## 2026-01-08

- Add Ruff configuration (line length 95) and a dev requirements file for Python
  formatting/linting (`pyproject.toml`, `requirements-dev.txt`).
- Add Prettier configuration (print width 95) and npm scripts for formatting non-Python files
  (`.prettierrc.json`, `.prettierignore`, `package.json`).
- Align common Python linters with 95-char lines via `setup.cfg` (flake8/pycodestyle).
- Harden MCP SSE reliability behind HAProxy ingress by setting long server/tunnel timeouts
  (`k8s/mcp/ingress.yaml`).
- Add configurable Qdrant client timeouts via `QDRANT_TIMEOUT_SECONDS` (deployment env + client
  initialization) to fail fast on stalled requests (`k8s/mcp/mcp.yaml`,
  `src/ihv/mcp_server.py`).
- Add a GPU compatibility smoke-test Job for the splat trainer image and document Nerfstudio
  input/output expectations (`splat/k8s/jobs/gpu-smoke.job.yaml`,
  `splat/scripts/submit_gpu_smoke.sh`, `splat/README.md`).
- Add optional GitHub Actions workflow to build and push splat images on `splat-*` tags
  (`.github/workflows/splat-images.yml`).
- Add a template for Kubernetes registry imagePullSecrets for private registries
  (`splat/k8s/secrets/image-pull-secret.yaml.example`).
- Add a minimal kustomize base + example per-scene overlay for Argo workflow submissions
  (`splat/k8s/kustomization.yaml`, `splat/k8s/overlays/example-scene/*`).
- Add an optional Helm chart that installs an Argo GPU semaphore ConfigMap and a reusable
  `WorkflowTemplate` for the splat pipeline (`splat/helm/splat-argo/*`).
- Add a simple JSON scene-manifest format and a helper to submit per-scene Jobs from that
  manifest (`splat/scenes/example-scene.json`, `splat/scripts/submit_scene_manifest.py`).
- Record key software versions and run parameters into `/work/logs/versions.json` (COLMAP +
  trainer) and into trainer outputs under `/work/out/nerfstudio/metadata/versions.json`
  (`splat/images/colmap-runner/run_colmap.sh`, `splat/images/splat-trainer/run_train.sh`).
- Add optional separate S3 upload Job support in the manual submission script, and template the
  upload manifest (`splat/scripts/submit_scene.sh`, `splat/k8s/jobs/upload.job.yaml`,
  `splat/k8s/jobs/train-3dgs.job.yaml`).
