# Changelog

## 2026-04-03

- **Unsorted media seam hints**: Teach `scripts/sort_unsorted_media_by_block.py` to flag folder
  sets whose GPS metadata spans non-adjacent blocks, and record the split boundary in both the
  plaintext and JSON reports.
- **Splat runner**: Add a configurable `COLMAP_SFM_MODE` branch so the COLMAP job can run
  either the existing incremental mapper or the global SfM path, and thread the new mode
  through scene envs, job templating, and the runner logs.
- **Splat README**: Add a quick-start section and clean up stale repo-root vs. `splat/`
  script-path assumptions in the Gaussian splatting runbook, keeping the install and submission
  examples aligned with the checked-in helper scripts.
- **Markdown linting**: Add markdownlint with a Prettier-compatible workspace config and a
  custom exception for the in-progress `[/]` TODO marker, plus npm scripts for linting and
  autofixing Markdown files.
- **Gitignore cleanup**: Untrack the generated splat trainer zip and scratch `tmp/` outputs
  that had been added to `.gitignore`, so future commits no longer carry those generated
  artifacts.
- **GitLab secret hygiene**: Redact the committed top-level GitLab secret export so the repo
  only keeps a safe example manifest, while preserving the current PAT-based helper/docs flow
  and the in-cluster secret naming conventions already used by the build scripts.

## 2026-03-16

- **Flight planning**: Extend the GIS planning doc and reusable schedule helper with i360
  recording estimates based on the checked-in GPS-backed H5 videos, adding per-block i360
  timings plus tier and cadence guidance alongside the existing drone schedule.
- **Flight planning**: Refine the drone schedule tiers so non-bearing block `I` drops out of
  the weekly sensor tier, collapse the plan from four tiers to three, and recompute the tier
  totals and cadence guidance from the updated schedule model.
- **Flight planning**: Add a GIS-backed drone flight schedule that combines the new sensor CSV,
  KMZ block styling, and acreage-scaled flight-time estimates into priority tiers, per-block
  estimates, and cadence options; add a reusable temp analysis helper for recomputing the plan.
- **Unsorted media dates**: Update `scripts/sort_unsorted_media_by_block.py` so each set report
  shows a metadata-first `Set created` date based on the earliest file in the set, preserves
  the filename-derived date as a hint, flags discrepancies larger than one day, and documents
  the new report fields in the root and MCP runbooks.

## 2026-03-14

- **Notebook storage workflow**: Streamline the notebook CephFS guidance around the checked-in
  PVC and transfer-pod manifests, shorten the S3 <-> PVC and notebook <-> PVC copy flows, and
  remove the duplicated inline manifest-generation steps from the notebook docs.
- **Notebook training docs**: Add more explicit beginner-facing explanations for how Jupyter
  code cells map S3 bucket/key syntax to local file paths, what the Python file-operation cells
  are doing, and how notebook/local/Kubernetes command examples fit together.
- **Notebook tutorial flow**: Make the early notebook exploration cells more step-by-step for
  beginners and add a short glossary covering bucket, key, prefix, local path, PVC, pod, and
  CephFS.

## 2026-03-13

- **Notebook docs**: Move notebook-specific setup and Ceph S3 usage guidance into
  `notebooks/README.md`, add a CephFS-backed persistent notebook storage section, update the
  root README to point to the new notebook runbook, and remove the stale embedded notebook
  instructions from `splat/README.md`.
- **Notebook workflow**: Update `notebooks/s3_ihv_cenic_workflow.ipynb` to document
  `rook-cephfs`-backed persistent local storage and replace the old write-back-to-`ihv-cenic`
  examples with local CephFS staging flows.
- **Documentation**: Audit the root, MCP, and splat READMEs against the current repository
  layout; replace stale commands and links; add safe local `.env` examples/ignore rules for
  GitLab and notebook workflows.
- **Coverage**: Add focused regression coverage for moved `mcp/src/ihv` helpers and shared
  scripts, including BM25, chunking, code extraction, embeddings, PDF extraction, video
  indexing helpers, Kubernetes resource ratio checks, and Nextcloud helper/listing flows; push
  `image_extract.py`, `image_indexer.py`, `indexer.py`, `mcp_server.py`, and
  `build_i360_embedded_table.py` to the changed-file coverage target; add a reusable
  `tmp/coverage_summary.py` helper for reading JSON coverage reports.
- **GitLab push helper**: Fix `scripts/gitlab_push_https.sh` so it resolves the repository root
  correctly, reads the repo-local `.env`, reports the active GitLab user, and supports
  `VERIFY_ONLY=1` auth checks before pushing to `ihv-cenic/ihv.git`.
- **GitLab auth docs**: Document the macOS `osxkeychain` stale-credential failure mode where
  plain Git or VS Code can report `repository not found` for `ihv-cenic/ihv.git` even though
  the repo-local PAT is valid, and record the expected verify/fetch/pull troubleshooting path
  in `README.md`.
- **Validation**: Fix Ruff module-header violations after the `mcp/src` package move, add a
  shared pytest path bootstrap for `ihv` imports, and document the repo validation commands in
  `README.md`.
- **Unsorted media reporting**: Extend `scripts/sort_unsorted_media_by_block.py` with a
  persistent JSON snapshot that records the unsorted file/directory tree, diffs against the
  prior run, emits a plaintext change summary, and cleans up per-file S3 downloads after
  analysis; update the in-cluster sorter Job to reuse the previous
  `_test/unsorted_media_report.json` and publish the refreshed snapshot alongside the dated
  `SORTED_<date>.txt` report.

## 2026-03-12

- **MCP layout**: Move the remaining retrieval source package, ingestion helpers, env template,
  and Kubernetes manifests under `mcp/`, and update tooling/runtime references to the
  consolidated `mcp/src`, `mcp/scripts`, and `mcp/k8s` layout.
- **Sorter output**: Change the in-cluster unsorted sorter defaults so `SORTED_<date>.txt`
  publishes under bucket-root `_test/` instead of `IHV_UPLOAD/_unsorted`, avoiding deletion by
  the nightly Nextcloud mirror sync.

## 2026-03-10

- **MCP layout**: Move MCP-only Dockerfiles and helper scripts under `mcp/`, update runtime
  references, add `mcp/README.md`, and reduce the root README to a project-level overview.
- **MCP layout**: Move the remaining MCP-only local bootstrap helpers and combined Qdrant+MCP
  container assets under `mcp/` to make the operational layout strict.
- **Sorter launcher**: Harden `scripts/trigger_sort_unsorted_job.sh` log following by retrying
  while pods are still initializing, reducing false-negative exits caused by early
  `ContainerCreating` races.
- **Documentation**: Update unsorted sorter runbook defaults to publish reports under
  `IHV_UPLOAD/_unsorted` and document expected `SORTED_<date>.txt` output path (`README.md`).

## 2026-03-07

- **S3 local mounts**: Set explicit macOS `rclone mount --volname` defaults so Finder shows
  stable names like `ihv-cenic` instead of generated `s3{...}` labels; add CLI/env overrides
  for root and import/export mount names, and document usage in `splat/README.md`.
- **S3 local mounts**: Standardize local mount defaults to `~/mnt/ihv-cenic` (no hardcoded
  username paths) and add aggressive, configurable directory/stat caching defaults for both
  `rclone` and `s3fs` mount paths.
- **Kubernetes jobs**: Add an in-cluster unsorted-media sorter Job template and launcher script
  to avoid local mount bottlenecks by syncing from S3 in pod-local storage, running
  `scripts/sort_unsorted_media_by_block.py`, and uploading `SORTED_<date>.txt` back to S3
  (`mcp/k8s/sort-unsorted-job.yaml`, `scripts/trigger_sort_unsorted_job.sh`, `README.md`).
- **Sorter**: Add native `s3://` input mode to `scripts/sort_unsorted_media_by_block.py` so it
  can enumerate S3 keys and download only sampled media/sidecars on demand instead of requiring
  a full `aws s3 sync` first; wire the Kubernetes sorter Job to this mode.

## 2026-02-24

- **Nextcloud ingestion**: Add public-share WebDAV support and listing-only inventory script
  (`mcp/src/ihv/nextcloud_share.py`, `scripts/list_nextcloud_share.py`).
- **Kubernetes**: Add nightly Nextcloud→S3 mirror CronJob at 02:00 targeting
  `s3://ihv-splat-ordingj-e9076de2/IHV_UPLOAD/` (`mcp/k8s/nextcloud-mirror-cronjob.yaml`).
- **Kubernetes**: Add scoped RBAC + ServiceAccount for a Lease-based mutex that prevents
  overlap between scheduled and manual mirror runs (`mcp/k8s/nextcloud-mirror-rbac.yaml`).
- **Reliability**: Add `activeDeadlineSeconds` to force-stop hung mirror runs and keep
  `concurrencyPolicy: Forbid`.
- **Ops workflow**: Add CronJob-based ad hoc trigger helper and document single execution path
  (`scripts/trigger_nextcloud_mirror_now.sh`, `README.md`).
- **Documentation**: Add an operations runbook subsection for Nextcloud mirror monitoring,
  failure triage, and safe retries (`README.md`).
- **Cleanup**: Remove standalone mirror Job manifest so mirror runs are created from CronJob
  template only (`mcp/k8s/nextcloud-mirror-job.yaml`).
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

- **Documentation**: Added verbose module/class/function docstrings across `mcp/src/ihv/` and
  module-level docstrings across Python entrypoint scripts, plus header comments for key
  shell/Kubernetes/Helm assets, to make the codebase easier to understand and maintain.

## 2026-01-10

- **Code ingestion**: Added support for indexing code repositories
  - New module `mcp/src/ihv/code_extract.py` for extracting Python symbols (functions, classes,
    methods)
  - Extended `mcp/src/ihv/chunking.py` with `CodeSymbolRecord` and `chunk_code_symbols()` for
    code-specific chunking
  - Added `index_code_files()` function in `mcp/src/ihv/indexer.py` to index code files into
    Qdrant
  - New script `mcp/scripts/index_code.py` for command-line code indexing
  - Code chunks include metadata: `language`, `module`, `repo_path`, `line_start`, `line_end`,
    `symbol_name`, `symbol_type`
- **Image ingestion**: Added support for indexing images via OCR and captioning
  - New module `mcp/src/ihv/image_extract.py` for extracting text from images via OCR
    (Tesseract) and optional captioning
  - Extended `mcp/src/ihv/chunking.py` with `ImageTextChunk` and `chunk_images()` for
    image-specific chunking
  - Added `index_images()` function in `mcp/src/ihv/indexer.py` to index images into Qdrant
  - New script `mcp/scripts/index_images.py` for command-line image indexing
  - Image chunks include metadata: `width`, `height`, `format`, `image_url`
  - Optional dependencies documented in `requirements.txt`: `Pillow` and `pytesseract`

## 2026-01-06

- Decide on embeddings: local `BAAI/bge-base-en-v1.5` with 768-dim vectors for the Qdrant
  collection.
- Decide canonical IDs: deterministic UUIDv5 for `doc_id`/`chunk_id`.
- Decide PDF chunking policy: ~900-token chunks with ~150-token overlap.
- Validate local Qdrant workflow and document detached Docker run command.
- Decide Qdrant collection: `ihv_chunks` with Cosine distance.
- Add initial PDF per-page text extraction script (`mcp/scripts/extract_papers.py`).
- Add chunking module + CLI to produce stable, overlap-aware chunks (`mcp/src/ihv/chunking.py`,
  `mcp/scripts/chunk_pages.py`).
- Add local embedding + Qdrant upsert scripts (`mcp/src/ihv/embeddings.py`,
  `mcp/scripts/embed_chunks.py`, `mcp/scripts/upsert_points.py`).
- Update Python dependencies for embeddings/Qdrant client (`requirements.txt`).
- Add incremental indexer to skip unchanged PDFs and delete/re-upsert changed docs
  (`mcp/scripts/index_papers.py`, `mcp/src/ihv/indexer.py`).
- Add MCP server exposing exactly `search` and `fetch` backed by Qdrant
  (`mcp/src/ihv/mcp_server.py`, `mcp/scripts/run_mcp_server.py`).
- Add hybrid retrieval in `search` by combining Qdrant vector hits with a lightweight BM25
  keyword scorer.
- Add optional reranking of top-N `search` candidates (enable with `RERANKING=1`).
- Rewrite README as a concise setup/tutorial for running Qdrant + indexing PDFs + connecting
  the MCP server from ChatGPT.
- Choose Local LAN as the initial deployment target and document the LAN URL shape for ChatGPT
  (`http://<lan-ip>:9291/sse`).
- Add `GET /health` endpoint and an SSE smoke test script (`mcp/scripts/smoke_mcp_sse.py`).
- Add `QDRANT_API_KEY` support across Qdrant clients and provide `mcp/.env.example` for
  deployment configuration.
- Add `doc_type` and `path` metadata to Qdrant payloads for future filtering.
- Add best-effort PDF metadata extraction and propagate `authors`/`year`/`language` into chunk
  payloads.
- Add a single-container Docker image that bundles Qdrant + the MCP server
  (`mcp/Dockerfile.combined`, `mcp/supervisord.conf`).
- Add Kubernetes manifests to run Qdrant as a persistent single-replica StatefulSet
  (`mcp/k8s/qdrant.yaml`) and document in-cluster usage.
- Add an MCP-only container definition (`mcp/Dockerfile`) plus Kubernetes
  Service/Deployment/Ingress manifests for exposing the MCP server in-cluster (`mcp/k8s/*`).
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
  (`mcp/k8s/ingress.yaml`).
- Add configurable Qdrant client timeouts via `QDRANT_TIMEOUT_SECONDS` (deployment env + client
  initialization) to fail fast on stalled requests (`mcp/k8s/mcp.yaml`,
  `mcp/src/ihv/mcp_server.py`).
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
