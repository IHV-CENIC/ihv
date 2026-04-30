# ihv

This repository contains two related workstreams for the Iron Horse Vineyard project:

- an MCP-backed retrieval stack for documents, code, images, and video, built around Qdrant
- a Kubernetes-based Gaussian splatting pipeline for reconstruction and training workloads

The repo also contains project data, GIS assets, helper scripts, and cluster manifests used to
operate both stacks.

## Repository layout

- `mcp/` - MCP/Qdrant operational assets, helper scripts, container definitions, and usage
  documentation, including the retrieval source tree and Kubernetes manifests
- `splat/` - Gaussian splatting pipeline configs, scripts, and documentation
- `notebooks/` - shared interactive notebooks, the notebook-specific setup and S3 access guide,
  and the JupyterHub Helm values file
- `k8s/` - non-MCP Kubernetes manifests such as dashboard and RBAC support assets
- `scripts/` - shared operational helpers that are not MCP-only or storage-only
- `storage/` - all field-data storage resources: S3/CephFS scripts, K8s manifests, and macOS
  LaunchAgent files; see [storage/README.md](storage/README.md)
- `GIS/` - KML, QGIS, and block geometry assets used by ingestion/sorting workflows
- `map/` - planning docs for the map-first vineyard application, including source assets,
  schemas, implementation phases, and task tracking
- `tmp/` - scratch workspace for reusable one-off helpers, notebook staging directories,
  build-context archives, and dated debug artifacts; see [tmp/README.md](tmp/README.md) for the
  intentionally kept entries

## Start here

- MCP stack overview and runbook: [mcp/README.md](mcp/README.md)
- Gaussian splatting pipeline: [splat/README.md](splat/README.md)
- Notebook setup, JupyterHub access, and usage: [notebooks/README.md](notebooks/README.md)
- Drone and i360 field planning:
  [GIS/Field Capture Schedule.md](GIS/Field%20Capture%20Schedule.md)
- Map application planning: [map/MAP.md](map/MAP.md),
  [map/ASSET_SOURCES.md](map/ASSET_SOURCES.md), [map/SCHEMA.md](map/SCHEMA.md), and
  [map/TODO.md](map/TODO.md)
- Scratch workspace inventory: [tmp/README.md](tmp/README.md)
- Project task tracking: [TODO.md](TODO.md)
- Change history: [CHANGELOG.md](CHANGELOG.md)

## Shared JupyterHub access

Use the shared `ihv-cenic` JupyterHub when you want a browser-based notebook environment on the
cluster instead of running notebooks locally.

- URL: <https://ihv-cenic.nrp-nautilus.io/>
- Authentication: click the CILogon sign-in button, then choose Sonoma State University,
  University of California, San Diego, or University of California, Riverside.
- Allowed identities currently map to `sonoma.edu`, `ucsd.edu`, and `ucr.edu` email addresses.
- JupyterLab is the default landing page after login.
- The deployed Helm values for this service live in
  [notebooks/config.yaml](notebooks/config.yaml).

Use [notebooks/README.md](notebooks/README.md) for the step-by-step login flow, available
profiles, and notebook storage guidance.

The shared field-data CephFS PVC `ihv-data-cephfs` is mounted read-only into every JupyterHub
user pod at `/home/shared/ihv-data`; notebook workflows also receive `NOTEBOOK_DATA_ROOT`
pointing at that path.

## MCP stack summary

The retrieval side of the repo is a self-hosted RAG stack with these core pieces:

- Qdrant stores vectors plus structured metadata.
- [mcp/src/ihv/mcp_server.py](mcp/src/ihv/mcp_server.py) remains the MCP entrypoint and exposes
  exactly two MCP tools: `search` and `fetch`.
- Transport helpers for that server now live alongside it in
  [mcp/src/ihv/mcp_server_config.py](mcp/src/ihv/mcp_server_config.py),
  [mcp/src/ihv/mcp_server_auth.py](mcp/src/ihv/mcp_server_auth.py), and
  [mcp/src/ihv/mcp_server_http.py](mcp/src/ihv/mcp_server_http.py), which keep config, access
  control, and HTTP route wiring separate from server assembly, with nested access/transport
  config loaders now keeping auth-only settings out of the retrieval/runtime config surface.
- Indexing helpers under `mcp/scripts/` populate collections from papers, code, images, and
  video.
- Kubernetes manifests under `mcp/k8s/` deploy Qdrant, the server, ingress, scheduled jobs, and
  related operational resources.

Shared `fastembed` runtime settings for the MCP server and all retrieval indexers now live in
[mcp/src/ihv/embeddings.py](mcp/src/ihv/embeddings.py). Use `EMBEDDING_THREADS`,
`EMBEDDING_CUDA`, `EMBEDDING_DEVICE_IDS`, `EMBEDDING_BATCH_SIZE`, and `FASTEMBED_CACHE_PATH`
when you need to tune embedding throughput or recover from a stale optimized-model cache.

Shared environment parsing helpers for the same retrieval stack now live in
[mcp/src/ihv/env_helpers.py](mcp/src/ihv/env_helpers.py), which keeps boolean, integer, float,
CSV, and embedding device-id env parsing semantics aligned across the embedding runtime and MCP
server.

Shared subprocess helpers for shell-driven retrieval utilities now live in
[mcp/src/ihv/subprocess_helpers.py](mcp/src/ihv/subprocess_helpers.py), which keeps required
binary lookup and captured process execution aligned across the video indexing path.

Shared video extraction helpers now live in
[mcp/src/ihv/video_extract.py](mcp/src/ihv/video_extract.py), which keeps ffprobe/ffmpeg
probing, audio extraction, Whisper transcription, timestamp labeling, and transcript/keyframe
segment shaping separate from the higher-level `index_videos()` orchestration in
[mcp/src/ihv/video_indexer.py](mcp/src/ihv/video_indexer.py).

Shared Qdrant client/bootstrap helpers for the same retrieval stack now live in
[mcp/src/ihv/qdrant_helpers.py](mcp/src/ihv/qdrant_helpers.py), which keeps env-driven client
construction, collection creation/reset, per-document point deletion, and the shared batched
embed-and-upsert flow plus the shared chunk-payload base builder and per-type payload factories
aligned across the papers/code/image/video indexers, MCP server, and batch upsert CLI.

Shared retrieval indexer state/config/runtime helpers now live in
[mcp/src/ihv/indexing_runtime.py](mcp/src/ihv/indexing_runtime.py), which keeps state-file
loading/saving, shared config-signature assembly, config-change detection, embedder/client
setup, the shared per-file indexing loop, unchanged-file skips, processed-result shaping,
per-path chunk upsert handoff, and per-document state persistence aligned across the
papers/code/image/video indexers.

Shared retrieval indexer wrapper helpers now live in
[mcp/src/ihv/indexer_entrypoint_helpers.py](mcp/src/ihv/indexer_entrypoint_helpers.py), which
keeps extension resolution, outer index-config assembly, and the discovery-to-runtime wrapper
flow aligned across the paper/code/image/video indexers while leaving extraction, chunking, and
post-chunk result/upsert behavior in their artifact-specific or runtime modules.

Shared retrieval chunk records and chunk builders now live across
[mcp/src/ihv/chunk_models.py](mcp/src/ihv/chunk_models.py),
[mcp/src/ihv/chunk_utils.py](mcp/src/ihv/chunk_utils.py),
[mcp/src/ihv/page_chunking.py](mcp/src/ihv/page_chunking.py), and
[mcp/src/ihv/artifact_chunking.py](mcp/src/ihv/artifact_chunking.py), which keeps the stable
chunk schema, normalized chunk-document context, shared `ChunkRecord` builders, ID/path
helpers, the shared sliding-window overlap grouping logic, page text packing, and code/image/
video chunk assembly aligned without a single oversized chunking module.

Shared retrieval file-discovery helpers now live in
[mcp/src/ihv/file_discovery.py](mcp/src/ihv/file_discovery.py), which keeps extension matching,
hidden/platform artifact filtering, and stable path ordering aligned across the code/pdf/image/
video ingestion paths.

Shared retrieval search/fetch pipeline helpers now live in
[mcp/src/ihv/retrieval_runtime.py](mcp/src/ihv/retrieval_runtime.py), which keeps hierarchical
child filtering, config-aware child-filter reuse, BM25 refresh, shared payload-field
normalization, vector/keyword score fusion, reranking, parent deduplication, and parent payload
fetch behavior aligned behind the MCP server transport layer.

Shared retrieval result-formatting helpers now live in
[mcp/src/ihv/result_formatting.py](mcp/src/ihv/result_formatting.py), which keeps the shared
search result shape, fetch payload assembly, HTTP not-found payloads, and MCP text-response
wrapping aligned between `retrieval_runtime.py`, `mcp_server.py`, and `mcp_server_http.py`.

Use [mcp/README.md](mcp/README.md) for image builds, Kubernetes deployment, ingestion, and
smoke testing.

## Splat stack summary

The splat pipeline is organized as a separate subsystem with its own configs, images, jobs, and
runbooks. Use [splat/README.md](splat/README.md) for scene preparation, COLMAP processing,
trainer execution, and artifact handling.

## Shared development notes

- Python dependencies live in `requirements.txt` and `requirements-dev.txt`.
- Markdown linting uses `markdownlint` with the repo's Prettier-compatible config. Run
  `npm run lint:markdown` to check the maintained Markdown docs and `npm run lint:markdown:fix`
  to apply the auto-fixable rules.
- `tmp/` is intentionally used for scratch scripts and local artifacts while workflows are
  still moving. Keep incident-local helpers there, and promote them into `scripts/` or
  `splat/scripts/` once they become part of a documented repeatable workflow. The currently
  active and reusable entries are cataloged in [tmp/README.md](tmp/README.md).
- Project metadata and tooling configuration live in `pyproject.toml`, `setup.cfg`, `mypy.ini`,
  and `pyrightconfig.json`.
- Kubernetes usage in this repo assumes the `ihv-cenic` namespace unless a manifest explicitly
  says otherwise.

## Local env files

- Copy `.env.example` to `.env` when you need to use `scripts/gitlab_push_https.sh`.
- Copy `mcp/.env.example` to `mcp/.env` when you want local MCP/Qdrant defaults.
- Keep local `.env` files untracked. This repo ignores `.env`, `mcp/.env`, and
  `notebooks/.env.notebook` so personal tokens and notebook settings do not end up in git.

Notebook-specific package setup, `.env.notebook` usage, and S3 access examples now live in
[notebooks/README.md](notebooks/README.md).

## Field data upload (primary flow)

Field data is stored via a **local → S3 → CephFS** pipeline:

1. The backup machine reads the external `ihv-studio-ext` volume at `/Volumes/ihv-studio-ext`
   (`disk5s2`) and syncs it to the existing `s3://ihv-cenic/` bucket with
   `storage/scripts/upload_ihv_data.sh`.
2. The K8s CronJob `ihv-s3-to-cephfs-nightly` runs daily at 02:00 UTC and syncs the bucket into
   the `ihv-data-cephfs` PVC. Trigger a manual sync at any time with:
   ```bash
   storage/scripts/trigger_s3_to_cephfs_now.sh
   ```
3. CephFS is available in-cluster and over WebDAV for jobs and operator access.
4. During cutover, the existing local → Nextcloud → S3 path can remain active through
   `ihv-nextcloud-mirror-nightly` until the backup machine's S3 upload is verified.

**One-time setup on the backup Mac:**

```bash
# Apply the CephFS PVC and WebDAV server (cluster side — once per cluster):
kubectl -n ihv-cenic apply -f storage/k8s/ihv-data-cephfs-pvc.yaml
cp storage/k8s/cephfs-webdav-credentials.yaml.example storage/k8s/cephfs-webdav-credentials.yaml
# Edit: set base64-encoded WEBDAV_USER and WEBDAV_PASS
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav-credentials.yaml
kubectl -n ihv-cenic apply -f storage/k8s/cephfs-webdav.yaml
kubectl -n ihv-cenic apply -f storage/k8s/s3-to-cephfs-cronjob.yaml

# Client side — install LaunchAgents and fill credentials:
cd /path/to/ihv-repo
storage/macos/install.sh
# Edit ~/.config/ihv/upload.env:
# - set AWS credentials for upload_ihv_data.sh / com.ihv.nightly-upload
# - keep LOCAL_DIR=/Volumes/ihv-studio-ext, EXPECTED_VOLUME_DEVICE=disk5s2
# - set WEBDAV_URL, WEBDAV_USER, WEBDAV_PASS if mounting CephFS locally
launchctl kickstart -k gui/$(id -u)/com.ihv.nightly-upload
launchctl kickstart -k gui/$(id -u)/com.ihv.cephfs-mount
```

See [tmp/migration-plan-local-s3-nextcloud.md](tmp/migration-plan-local-s3-nextcloud.md) for
the full migration plan and cutover steps.

## Working with S3 storage locally

### Mounting S3 as a local filesystem

For easier file transfer between your local machine and S3 storage, you can mount S3 as a local
directory.

Prerequisites:

- macOS (recommended): `rclone mount` + macFUSE
  - Install macFUSE: `brew install --cask macfuse` (reboot may be required)
  - Install the rclone official binary. Homebrew builds may not support `rclone mount`:
    <https://rclone.org/downloads/>
  - Optional: set `RCLONE_BIN` to your downloaded binary path, for example
    `~/bin/rclone-official`
- Linux: `s3fs-fuse` or `rclone`
  - Ubuntu/Debian: `sudo apt-get install s3fs`
  - RHEL/CentOS: `sudo yum install s3fs-fuse`

Usage:

```bash
export S3_BUCKET=<your-bucket-name>
export AWS_ACCESS_KEY_ID='...'
export AWS_SECRET_ACCESS_KEY='...'
# Optional: export S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# If you installed the official rclone binary somewhere non-default:
# export RCLONE_BIN=$HOME/bin/rclone-official

./storage/scripts/mount_s3_local.sh --mode import-export

# If you want to traverse the entire bucket (all prefixes), mount the bucket root instead:
./storage/scripts/mount_s3_local.sh --mode root --use-rclone

# Linux alternative for root mode (mount whole bucket with s3fs):
# ./storage/scripts/mount_s3_local.sh --mode root --use-s3fs
```

The public entrypoint remains `./storage/scripts/mount_s3_local.sh`; the backend-specific
`rclone` and `s3fs` execution paths now live in sibling helper libraries under
`storage/scripts/` so the CLI and defaults stay centralized without keeping every mount branch
in one oversized shell script.

By default, this mounts:

- Import prefix (`S3_PREFIX_IN`) at `~/mnt/ihv-cenic/import`
- Export prefix (`S3_PREFIX_OUT`) at `~/mnt/ihv-cenic/export`

If you mount the bucket root instead, it mounts:

- Bucket root (`s3://$S3_BUCKET/`) at `~/mnt/ihv-cenic`
- On macOS, Finder display name defaults to the bucket name, for example `ihv-cenic`, to avoid
  generated labels like `s3{...}...`

You can then browse and transfer files:

```bash
# Browse bucket contents
ls -lh ~/mnt/ihv-cenic/import/
ls -lh ~/mnt/ihv-cenic/export/

# Copy files to S3
cp -r my-images/ ~/mnt/ihv-cenic/import/

# Copy files from S3
cp -r ~/mnt/ihv-cenic/export/ ./local-output/
```

To unmount:

```bash
./storage/scripts/unmount_s3_local.sh ~/mnt/ihv-cenic/import
./storage/scripts/unmount_s3_local.sh ~/mnt/ihv-cenic/export
./storage/scripts/unmount_s3_local.sh ~/mnt/ihv-cenic
```

### macOS rclone mount recovery notes

If a local `rclone mount` looks stuck on macOS, check the mountpoint before retrying. `rclone`
will refuse to mount onto a non-empty directory, and Finder commonly drops a hidden `.DS_Store`
file into `~/mnt/ihv-cenic`.

Recommended recovery sequence for the bucket-root mount:

```bash
pkill -f "rclone mount .* /Users/$USER/mnt/ihv-cenic"
pkill -f "mount_macfuse .* /Users/$USER/mnt/ihv-cenic"
umount -f /Users/$USER/mnt/ihv-cenic 2>/dev/null || true
rm -f /Users/$USER/mnt/ihv-cenic/.DS_Store

rclone mount ":s3,provider=Other,endpoint='https://s3-west.nrp-nautilus.io',anonymous=true:ihv-cenic" \
  /Users/$USER/mnt/ihv-cenic \
  --vfs-cache-mode full \
  --dir-cache-time 1m \
  --poll-interval 0 \
  --log-level INFO \
  --daemon
```

## Common tasks

- Python setup:
  `python3 -m venv .venv && ./.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt`
- Formatting dependencies: `npm install`
- Verify GitLab auth without pushing: `VERIFY_ONLY=1 bash scripts/gitlab_push_https.sh`
- Trigger the in-cluster unsorted-media sorter:
  `NAMESPACE=ihv-cenic S3_BUCKET=ihv-cenic CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted S3_OUTPUT_PREFIX=_test SAMPLE_DENSITY=10 FOLDER_DENSITY=10 bash scripts/trigger_sort_unsorted_job.sh`

## Validation

This repo currently uses config-driven validation rather than a `Makefile`.

- Python lint: `./.venv/bin/python -m ruff check mcp/src mcp/scripts scripts tests`
- Repo-wide tests: `./.venv/bin/python -m pytest -W error`
- Tests with coverage:
  `./.venv/bin/python -m pytest tests/ --cov=mcp/src --cov=scripts --cov-report=term-missing`
- Formatting: `npm run format:check`

Pytest path bootstrap for the moved `ihv` package lives in `tests/conftest.py`, which adds
`mcp/src` to `sys.path` for repository tests. Default pytest discovery is scoped to `tests/`,
which keeps vendored or upstream-only suites such as `splat/3dgrut/` out of the repo's normal
validation pass unless you opt into them explicitly.

The current focused test suite covers GPS seam detection, GPS sidecar helpers, sorter reporting
paths and output, and subprocess helpers. Test files live directly under `tests/` with no
shared loader or support stubs currently in place.

The smaller first-party Python utilities under `scripts/` are expected to keep module and
function Google-style docstrings current. Shell entrypoints and sourced helper libraries should
likewise keep top-of-file purpose/usage comments current, with inline comments reserved for
non-obvious shell control flow or backend selection decisions.

## GitLab push helper

Use `scripts/gitlab_push_https.sh` when you need to push this repo to the NRP GitLab project
over HTTPS with a PAT from the repo-local `.env`. Use REST v4.

- Start by copying `.env.example` to `.env`, then fill in `GITLAB_URL`, `GITLAB_USER`, and
  `GITLAB_TOKEN`.
- The helper reads `GITLAB_URL`, `GITLAB_USER`, and `GITLAB_TOKEN` from `.env` by default.
- The expected project user for this repo is `ihv-cenic1`, so the remote resolves to
  `https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git`.
- Run `VERIFY_ONLY=1 bash scripts/gitlab_push_https.sh` first to confirm auth without pushing.
- Run `BRANCH=<branch> bash scripts/gitlab_push_https.sh` to push once verification succeeds.

If you are validating the token itself, `GET /api/v4/personal_access_tokens/self` with the
`PRIVATE-TOKEN` header should return JSON for the token. For registry-related validation, use
GitLab API v4 checks such as `GET /api/v4/projects/<path>` and
`GET /api/v4/projects/<id>/registry/repositories` to confirm the project and registry are
present.

When a registry request returns `401`, inspect the `WWW-Authenticate` header before blaming the
credentials. A Bearer challenge from `https://gitlab.nrp-nautilus.io/jwt/auth` means the
registry is asking for a scoped token exchange, not that the credentials are necessarily bad.
Use
`python3 scripts/dev/gitlab_registry_diagnose.py --project-path <group>/<repo> --registry-repo <group>/<repo>/<image> --tag <tag>`
to check GitLab API v4 metadata first and treat a `/v2` Bearer challenge as an auth handshake.

If the logs mention `POST https://gitlab-registry.nrp-nautilus.io/v2/...`, that is the Docker
Registry HTTP API used for image push/pull. It is expected registry behavior, not a GitLab REST
endpoint, and it cannot be switched to `/api/v4`. For NRP GitLab, the registry challenge is a
Bearer exchange at `https://gitlab.nrp-nautilus.io/jwt/auth` with `service=container_registry`;
clients exchange their GitLab credentials there for a registry token and then use that token on
the `/v2/` endpoints.

### GitLab auth troubleshooting

If `VERIFY_ONLY=1 bash scripts/gitlab_push_https.sh` succeeds but plain Git or the VS Code
Source Control panel still fails with an error like:

- `remote: The project you were looking for could not be found or you don't have permission to view it.`
- `fatal: repository 'https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git/' not found`

then the usual cause is stale macOS Keychain credentials from the global `osxkeychain`
credential helper. In that state, the repo-local PAT in `.env` is valid, but plain Git is not
actually using it.

Recommended sequence:

- First verify the PAT path with `VERIFY_ONLY=1 bash scripts/gitlab_push_https.sh`.
- If that passes, refresh or remove the saved Keychain credential for `gitlab.nrp-nautilus.io`,
  then retry plain Git.
- If VS Code keeps showing the old auth error after credentials are corrected, reload the
  window so the Git extension picks up the updated auth state.

For this repository, a successful plain-Git check looks like:

- `git fetch --tags gitlab main`
- `git pull --tags gitlab main`

## Unsorted media reporting

The unsorted-media sorter lives in `scripts/ihv_sorter/sort_unsorted_media_by_block.py`. It now
produces two report outputs for each scan:

The entrypoint remains that script, while the extracted helper modules under
`scripts/ihv_sorter/` now hold the shared sorter dataclasses, split set-date cache and
resolution helpers, per-set routing/report-record assembly, report-output logic plus
report-date/path resolution, source payload shaping, and heartbeat writes, a dedicated
orchestration module for progress tracking, inventory preparation, set discovery, per-set
processing, and final summary writes, focused runtime/bootstrap helpers for CLI parsing,
filesystem and S3 input resolution, path validation, exiftool selection, and source
normalization, dedicated scan-discovery and scan-inventory helpers for media-set discovery,
local and S3 inventory loading, inventory tree/diff generation, and persisted JSON report-state
loading, plus a split GPS/KML helper stack with dedicated modules for polygon/track parsing and
sampling, S3 media localization, and per-set block assignment that used to live inline first in
the main sorter and later in one large GPS helper.

- a dated plaintext report such as `SORTED_2026-03-13.txt`
- a persistent JSON snapshot named `unsorted_media_report.json`

The JSON snapshot stores the current unsorted file/directory tree, the per-set routing results,
and a diff against the previous snapshot so later runs can detect additions, metadata changes,
and deletions.

When a folder-set has a sidecar GPS track, the sorter now aligns that track across every media
file in the folder instead of sampling a few files and projecting nearest-sample guesses across
the rest. If `--force-sidecar-and-metadata` is enabled, sampled embedded metadata still runs as
an overlay and can replace the sidecar-derived block for the sampled files.

Each set entry now reports a `Set created` date derived from the earliest media file in the
set. The sorter now prefers a date parsed from the filename, then falls back to S3
`LastModified` in `s3://` mode (or local mtime for filesystem runs), and only reuses embedded
capture metadata from the persistent cache or extracts it as a last resort. When the JSON
snapshot already has a cached capture-date entry for the same S3 key and ETag, the sorter
reuses that metadata without re-downloading the object. Any filename-versus-metadata mismatch
greater than one day is still called out in the plaintext and JSON reports.

Assigned-block summaries now include raw counts as well as percentages, for example
`N (6/10, 60%)`. When `UNKNOWN` hits are at least as common as the strongest known block, or
when the top known blocks are tied, the set-level destination stays `UNKNOWN` and the report
adds a routing note instead of arbitrarily picking a block.

When a folder-set's GPS metadata spans non-adjacent block regions, the report also adds a GPS
seam hint and the compressed split ranges so the folder can be broken into block-specific sets
at the boundary.

The `Changes since last scan` section is intentionally count-only for added, changed, and
deleted entries. It now lists detail lines only for meaningful scan discrepancies such as date
conflicts, rather than dumping every touched file path.

For in-cluster runs, `mcp/k8s/sort-unsorted-job.yaml` and
`scripts/trigger_sort_unsorted_job.sh` treat `_test/unsorted_media_report.json` as the
persistent state file. Each run downloads the previous JSON snapshot if it exists, generates
the new plaintext and JSON outputs, then uploads the dated `SORTED_<date>.txt` report and
refreshed JSON back under `_test/`. The persistent JSON now also carries a `media_metadata`
section keyed by S3 key plus ETag so unchanged objects can reuse previously derived capture
dates. During long in-cluster runs, the Job periodically uploads the partial text report and a
small `unsorted_media_progress.json` heartbeat file under the same output prefix.

The focused sorter regression coverage lives in `tests/test_sorter_reporting.py` and
`tests/test_sorter_reporting_paths.py`, which cover report output, date/path resolution, and
set-date helpers.

Concrete manual run command:

```bash
NAMESPACE=ihv-cenic \
S3_BUCKET=ihv-cenic \
CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted \
S3_OUTPUT_PREFIX=_test \
SAMPLE_DENSITY=10 \
FOLDER_DENSITY=10 \
bash scripts/trigger_sort_unsorted_job.sh
```

For an unattended nightly run at 01:00 Pacific time, install the CronJob from
[mcp/k8s/sort-unsorted-cronjob.yaml](mcp/k8s/sort-unsorted-cronjob.yaml) with
[mcp/scripts/install_sort_unsorted_cronjob.sh](mcp/scripts/install_sort_unsorted_cronjob.sh).

The sorter Job now uses a dedicated image built from
[mcp/Dockerfile.sort-unsorted](mcp/Dockerfile.sort-unsorted), which installs a current
`Image::ExifTool` from CPAN. A simple local build tag is:

```bash
docker build -f mcp/Dockerfile.sort-unsorted -t ihv-sort-unsorted:latest .
```

Then point the launcher at that tag, or at the registry URL where you pushed it:

```bash
SORTER_IMAGE=ihv-sort-unsorted:latest bash scripts/trigger_sort_unsorted_job.sh
```

The in-cluster launcher exports `PYTHONPATH=/work/repo` inside the pod, so the helper scripts
can import the shared `scripts.ihv_sorter` package when they are executed by file path.

The sorter tolerates ExifTool warning exit codes when usable GPS or capture-date data is still
present, which helps large Insta360 and M3M video files parse cleanly even when ExifTool emits
minor warnings.

The sorter pod loads block polygons from the newest `IHV*.kmz` object under `S3_KMZ_PREFIX`,
which defaults to `IHV_UPLOAD/GIS/IHV`. If a newer KMZ export lands in S3, the pod prefers the
latest object by `LastModified` before extracting the KML placemarks.

When the sorter reads from `s3://` input, it stages one media file and its sidecars at a time
in pod-local scratch space and deletes those local copies immediately after analysis so the run
stays within the Job's storage limits.

## Current priorities

Active implementation work is tracked in [TODO.md](TODO.md). If you are changing MCP-specific
assets, keep [mcp/README.md](mcp/README.md), [CHANGELOG.md](CHANGELOG.md), and the relevant
`mcp/k8s/` manifests in sync.
