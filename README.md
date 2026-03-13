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
over HTTPS with a PAT from the repo-local `.env`.

- Start by copying `.env.example` to `.env`, then fill in `GITLAB_URL`, `GITLAB_USER`, and
  `GITLAB_TOKEN`.
- The helper reads `GITLAB_URL`, `GITLAB_USER`, and `GITLAB_TOKEN` from `.env` by default.
- The expected project user for this repo is `ihv-cenic`, so the remote resolves to
  `https://gitlab.nrp-nautilus.io/ihv-cenic/ihv.git`.
- Run `VERIFY_ONLY=1 bash scripts/gitlab_push_https.sh` first to confirm auth without pushing.
- Run `BRANCH=<branch> bash scripts/gitlab_push_https.sh` to push once verification succeeds.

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

When the sorter reads from `s3://` input, it stages one media file and its sidecars at a time
in pod-local scratch space and deletes those local copies immediately after analysis so the run
stays within the Job's storage limits.

## Current priorities

Active implementation work is tracked in [TODO.md](TODO.md). If you are changing MCP-specific
assets, keep [mcp/README.md](mcp/README.md), [CHANGELOG.md](CHANGELOG.md), and the relevant
`mcp/k8s/` manifests in sync.
