# tmp Scratch

`tmp/` is the repo's short-lived scratch workspace. Keep only files that are useful during the
current local debugging session, and promote anything reusable to the owning subsystem before
it becomes part of normal workflow.

## Promotion Rules

- Reusable operational scripts belong under the closest owner, such as `scripts/`,
  `storage/scripts/`, `map/scripts/`, or `mcp/scripts/`, with a docstring and usage notes in
  that owner's README.
- Kubernetes manifests, ConfigMap snapshots, and generated YAML belong under the owning
  `*/k8s/` directory only when they are maintained source. One-off output from commands such
  as `kubectl create configmap --dry-run -o yaml` should stay untracked and be deleted after
  the rollout is validated.
- Sorter reports, large SRT sidecars, progress files, and local comparison snapshots are
  debugging artifacts. Preserve their behavior in focused tests or documentation, then remove
  the local copies from `tmp/`.
- Credential handoff files, registry auth JSON, port-forward PID files, terminal logs,
  `.DS_Store`, and `__pycache__/` directories should not be promoted.

## Current Intended State

The tracked inventory for this directory is this README only. If `find tmp -mindepth 1`
shows anything else, either promote it to an owner directory with documentation or delete it
when the debugging session is over.

Useful cleanup commands:

```bash
find tmp -mindepth 1 ! -name README.md -print
find tmp -mindepth 1 ! -name README.md -exec rm -rf {} +
```
