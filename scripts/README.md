# scripts/

Shared operational helpers that are not tied exclusively to the MCP service or the storage
subsystem.

Use this directory for reusable repo-level utilities. Put storage-only helpers in
`storage/scripts/`, MCP indexing helpers in `mcp/scripts/`, and splat-specific helpers in
`splat/scripts/`.

## Main Entry Points

| Path                           | Purpose                                                                     |
| ------------------------------ | --------------------------------------------------------------------------- |
| `trigger_sort_unsorted_job.sh` | Launches the in-cluster unsorted-media sorter Job                           |
| `ihv_sorter/`                  | Python package that discovers, analyzes, routes, and reports unsorted media |
| `gitlab_push_https.sh`         | Pushes this repo to the NRP GitLab remote using credentials from `.env`     |
| `nextcloud_share.py`           | Nextcloud share helper                                                      |
| `list_nextcloud_share.py`      | Lists share contents for the configured Nextcloud path                      |
| `check_job.sh`                 | Checks Kubernetes Job state                                                 |
| `wait_job.sh`                  | Waits for Kubernetes Job completion                                         |
| `push_image_from_pod.sh`       | Pushes an image from an in-cluster helper pod                               |
| `retry_k8s_job.py`             | Recreates a Kubernetes Job from a previous manifest/spec                    |

Developer-only diagnostics live under `scripts/dev/`.

## Unsorted Media Sorter

The sorter implementation and behavior notes live in
[ihv_sorter/README.md](ihv_sorter/README.md). The common manual cluster launch from the repo
root is:

```bash
NAMESPACE=ihv-cenic \
S3_BUCKET=ihv-cenic \
CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted \
S3_OUTPUT_PREFIX=_test \
SAMPLE_DENSITY=10 \
FOLDER_DENSITY=10 \
bash scripts/trigger_sort_unsorted_job.sh
```

The launcher expects the `ihv-data-cephfs` PVC to be mounted by the Job template and reads
unsorted media from the configured CephFS path.

## GitLab HTTPS Push Helper

Use `gitlab_push_https.sh` when this repo needs to be pushed to the NRP GitLab project over
HTTPS with a personal access token from `.env`.

```bash
cp .env.example .env
# Edit GITLAB_URL, GITLAB_USER, and GITLAB_TOKEN.

VERIFY_ONLY=1 bash scripts/gitlab_push_https.sh
BRANCH=<branch> bash scripts/gitlab_push_https.sh
```

The expected project user is `ihv-cenic1`, so the remote resolves to:

```text
https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git
```

If helper verification succeeds but plain Git or VS Code still reports that the project cannot
be found, refresh the saved macOS Keychain credential for `gitlab.nrp-nautilus.io` and reload
VS Code's Git extension.

For registry-specific diagnostics, use:

```bash
python3 scripts/dev/gitlab_registry_diagnose.py \
  --project-path <group>/<repo> \
  --registry-repo <group>/<repo>/<image> \
  --tag <tag>
```

## Maintenance Notes

- Keep reusable command behavior documented here at the entrypoint level.
- Keep detailed parser, option, and control-flow notes in each script's docstring or
  top-of-file usage comment.
- Add tests under `tests/` for shared helpers or behavior that is used by more than one
  workflow.
