# Development tools

Run these commands from the repository root. See
[regression comparisons](regressions/README.md) for source, prose, exception, and BM25 checks.
Keep generated reports and task notes in `tmp/`. Follow the
[task document lifecycle](../tmp/README.md#task-documents) before adding a project guide.

## Developer Diagnostics

Developer-only diagnostics live under `dev/`.

Use `python3 -m dev.audit_python_maintainability` to rank large Python modules by direct import
fan-in. It also reports exact duplicate bodies, same-name similarity candidates, and one-call
forwarding wrappers across tracked first-party source. The audit excludes tests and vendored or
scratch trees by default. Pass `--include-tests` when test helpers are also in scope.

`dev.python_sources` owns Git discovery for the audit, Mypy, and six analysis commands. The
audit and Mypy omit missing files. The similarity and forwarding-family commands retain missing
paths so reads fail. They exclude test directories at every depth. Private-function and
forwarder-reference scans count uses from tests and omit missing files. The complexity scan can
include root tests, excludes `.venv`, and skips files with filesystem or syntax errors. The
audit can also include root tests.

Use `make prose` to score the prose that changed against `PROSE_BASE`, which defaults to
`HEAD`. CI should pass its merge base instead. A new file must score at or below
`PROSE_MAX_SCORE`, which defaults to 2.5. An existing file may keep its legacy score, but that
score must not get worse. The target also rejects an em dash, which this repository prohibits.
`make lint` runs the target last, so a clean tree checks nothing and costs nothing.

Pass checker options through `PROSE_ARGS`. Include every `--rename OLD=NEW` mapping when Git
cannot identify the moved prose. This preserves its original score without changing staging.
For example:

```sh
make prose PROSE_ARGS='--rename sensors/dragino-gateway/README.md=tmp/tasks/sensors/dragino-gateway/collection-2026-09-18.md'
```

The scoring code is vendored from the `asd-ste100` skill under `dev/_vendor/asd_ste100/`. See
[its README](_vendor/asd_ste100/README.md) for the source, the license, and how to update it.
Score a single draft directly with
`python3 dev/_vendor/asd_ste100/ste-lint.py --fail-over 2.5 <file>`.

Use `python3 -m dev.check_emojis` to scan repo-owned text files for stray emoji characters. The
`dev.emoji_scan` module owns the immutable scan request/result contract, filesystem discovery,
ignore policy, and text matching. The package command only parses flags and renders terminal
output.

The scan ignores `CHANGELOG.md` by default. That keeps the historical entry about removed emoji
characters from producing a false positive. The scan accepts repeatable `--ignore-path` globs
for narrower sweeps. It exits non-zero on any match and prints root-relative `path:line`
locations for each match.

Use `python3 -m dev.document_python_definitions <mapping.json> <paths...>` to preview
docstrings for module-level definitions, or `python3 -m dev.format_python_literals <paths...>`
to preview string literal wrapping. Add `--apply` to write changes. Both commands validate all
selected files before writing. `dev.source_edit_output` owns ordered diffs, UTF-8 writes, and
the final count; a failed write stops later writes but does not undo earlier writes. Both tools
also support invocation by filename without `PYTHONPATH`.

## Image dependency installers

- `install_exiftool.sh`: installs one checksum-verified upstream ExifTool source release for
  service-image builds. The Dagster and unsorted-media sorter images share this owner.

- `install_aws_cli.sh`: installs one checksum-verified AWS CLI v2 archive for the active Linux
  architecture. The Dagster and unsorted-media sorter images share this owner.

- `install_rclone.sh`: installs one checksum-verified upstream rclone binary for the active
  Linux architecture instead of relying on lagging distribution packages.

## GitLab HTTPS Push Helper

Use `gitlab_push_https.sh` to push this repo to the NRP GitLab project over HTTPS. It uses a
personal access token from `.env`.

```bash
# Create .env with GITLAB_URL, GITLAB_USER, and GITLAB_TOKEN.

VERIFY_ONLY=1 bash dev/gitlab_push_https.sh
BRANCH=<branch> bash dev/gitlab_push_https.sh
```

The expected project user is `ihv-cenic1`, so the remote resolves to:

```text
https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git
```

Helper verification can succeed while plain Git or VS Code still reports a missing project.
Refresh the saved macOS Keychain credential for `gitlab.nrp-nautilus.io`. Then reload the VS
Code Git extension.
