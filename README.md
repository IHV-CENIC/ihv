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
- `notebooks/` - shared interactive notebooks plus the notebook-specific setup and S3 access
  guide
- `k8s/` - non-MCP Kubernetes manifests such as dashboard and RBAC support assets
- `scripts/` - shared operational helpers that are not MCP-only
- `GIS/` - KML, QGIS, and block geometry assets used by ingestion/sorting workflows

## Start here

- MCP stack overview and runbook: [mcp/README.md](mcp/README.md)
- Gaussian splatting pipeline: [splat/README.md](splat/README.md)
- Notebook setup and usage: [notebooks/README.md](notebooks/README.md)
- Drone and i360 field planning:
  [GIS/Field Capture Schedule.md](GIS/Field%20Capture%20Schedule.md)
- Project task tracking: [TODO.md](TODO.md)
- Change history: [CHANGELOG.md](CHANGELOG.md)

## MCP stack summary

The retrieval side of the repo is a self-hosted RAG stack with these core pieces:

- Qdrant stores vectors plus structured metadata.
- [mcp/src/ihv/mcp_server.py](mcp/src/ihv/mcp_server.py) exposes exactly two MCP tools:
  `search` and `fetch`.
- Indexing helpers under `mcp/scripts/` populate collections from papers, code, images, and
  video.
- Kubernetes manifests under `mcp/k8s/` deploy Qdrant, the server, ingress, scheduled jobs, and
  related operational resources.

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

./splat/scripts/storage/mount_s3_local.sh --mode import-export

# If you want to traverse the entire bucket (all prefixes), mount the bucket root instead:
./splat/scripts/storage/mount_s3_local.sh --mode root --use-rclone

# Linux alternative for root mode (mount whole bucket with s3fs):
# ./splat/scripts/storage/mount_s3_local.sh --mode root --use-s3fs
```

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
./splat/scripts/storage/unmount_s3_local.sh ~/mnt/ihv-cenic/import
./splat/scripts/storage/unmount_s3_local.sh ~/mnt/ihv-cenic/export
./splat/scripts/storage/unmount_s3_local.sh ~/mnt/ihv-cenic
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
  `NAMESPACE=ihv-cenic S3_BUCKET=ihv-cenic S3_SOURCE_PREFIX=IHV_UPLOAD/_unsorted S3_OUTPUT_PREFIX=_test SAMPLE_DENSITY=10 FOLDER_DENSITY=10 bash scripts/trigger_sort_unsorted_job.sh`

## Validation

This repo currently uses config-driven validation rather than a `Makefile`.

- Python lint: `./.venv/bin/python -m ruff check mcp/src mcp/scripts scripts tests`
- Tests with coverage:
  `./.venv/bin/python -m pytest tests/test_sort_unsorted_media_reporting.py tests/test_video_chunking.py tests/test_moved_module_coverage.py tests/test_helper_scripts_coverage.py --cov=mcp/src --cov=scripts --cov-report=term-missing`
- Formatting: `npm run format:check`

Focused helper-script coverage check:

- `./.venv/bin/python -m coverage run -m pytest tests/test_helper_scripts_coverage.py`
- `./.venv/bin/python -m coverage report --include='scripts/nextcloud_share.py,scripts/list_nextcloud_share.py'`

Pytest path bootstrap for the moved `ihv` package lives in `tests/conftest.py`, which adds
`mcp/src` to `sys.path` for repository tests.

## GitLab push helper

Use `scripts/gitlab_push_https.sh` when you need to push this repo to the NRP GitLab project
over HTTPS with a PAT from the repo-local `.env`. Use REST v4.

- Start by copying `.env.example` to `.env`, then fill in `GITLAB_URL`, `GITLAB_USER`, and
  `GITLAB_TOKEN`.
- The helper reads `GITLAB_URL`, `GITLAB_USER`, and `GITLAB_TOKEN` from `.env` by default.
- The expected project user for this repo is `ihv-cenic`, so the remote resolves to
  `https://gitlab.nrp-nautilus.io/ihv-cenic/ihv.git`.
- Run `VERIFY_ONLY=1 bash scripts/gitlab_push_https.sh` first to confirm auth without pushing.
- Run `BRANCH=<branch> bash scripts/gitlab_push_https.sh` to push once verification succeeds.

If you are validating the token itself, `GET /api/v4/personal_access_tokens/self` with the
`PRIVATE-TOKEN` header should return JSON for the token. For registry-related validation, use
GitLab API v4 checks such as `GET /api/v4/projects/<path>` and
`GET /api/v4/projects/<id>/registry/repositories` to confirm the project and registry are
present.

### GitLab auth troubleshooting

If `VERIFY_ONLY=1 bash scripts/gitlab_push_https.sh` succeeds but plain Git or the VS Code
Source Control panel still fails with an error like:

- `remote: The project you were looking for could not be found or you don't have permission to view it.`
- `fatal: repository 'https://gitlab.nrp-nautilus.io/ihv-cenic/ihv.git/' not found`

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

The unsorted-media sorter lives in `scripts/sort_unsorted_media_by_block.py`. It now produces
two report outputs for each scan:

- a dated plaintext report such as `SORTED_2026-03-13.txt`
- a persistent JSON snapshot named `unsorted_media_report.json`

The JSON snapshot stores the current unsorted file/directory tree, the per-set routing results,
and a diff against the previous snapshot so later runs can detect additions, metadata changes,
and deletions.

Each set entry now reports a `Set created` date derived from the earliest media file in the
set. The sorter prefers embedded capture metadata when `exiftool` is available, falls back to a
date parsed from the filename when needed, and notes any filename-versus-metadata mismatch
greater than one day in the plaintext and JSON reports.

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
refreshed JSON back under `_test/`.

Concrete manual run command:

```bash
NAMESPACE=ihv-cenic \
S3_BUCKET=ihv-cenic \
S3_SOURCE_PREFIX=IHV_UPLOAD/_unsorted \
S3_OUTPUT_PREFIX=_test \
SAMPLE_DENSITY=10 \
FOLDER_DENSITY=10 \
bash scripts/trigger_sort_unsorted_job.sh
```

For an unattended nightly run at 01:00 Pacific time, install the CronJob from
[mcp/k8s/sort-unsorted-cronjob.yaml](mcp/k8s/sort-unsorted-cronjob.yaml) with
[mcp/scripts/install_sort_unsorted_cronjob.sh](mcp/scripts/install_sort_unsorted_cronjob.sh).

When the sorter reads from `s3://` input, it stages one media file and its sidecars at a time
in pod-local scratch space and deletes those local copies immediately after analysis so the run
stays within the Job's storage limits.

## Current priorities

Active implementation work is tracked in [TODO.md](TODO.md). If you are changing MCP-specific
assets, keep [mcp/README.md](mcp/README.md), [CHANGELOG.md](CHANGELOG.md), and the relevant
`mcp/k8s/` manifests in sync.
