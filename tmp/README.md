# tmp Scratch

`tmp/` is the short-lived scratch workspace of this repository. Keep only the files that help
the current local debugging session. Promote anything reusable to its owning subsystem before
it becomes part of a normal workflow.

## Promotion Rules

- Reusable operational scripts belong under the closest owner, such as `scripts/`,
  `storage/scripts/`, `map/scripts/`, or `mcp/scripts/`. Give each one a docstring and usage
  notes in that owner README.

- Kubernetes manifests, ConfigMap snapshots, and generated YAML belong under the owning
  `*/k8s/` directory, but only when they are maintained source. Keep one-off command output
  untracked, such as the output of `kubectl create configmap --dry-run -o yaml`. Delete it
  after the rollout passes validation.

- Treat sorter reports, large SRT sidecars, progress files, and local comparison snapshots as
  debugging artifacts. Record their behavior in a focused test or in documentation, then delete
  the local copies from `tmp/`.

- Never promote a credential handoff file, registry auth JSON, port-forward PID file, terminal
  log, `.DS_Store`, or `__pycache__/` directory.

## Current Intended State

Only this README belongs in this directory. Run `find tmp -mindepth 1` to list anything else.
Promote each result to an owner directory with documentation, or delete it at the end of the
debugging session.

Useful cleanup commands:

```bash
find tmp -mindepth 1 ! -name README.md -print
find tmp -mindepth 1 ! -name README.md -exec rm -rf {} +
```
