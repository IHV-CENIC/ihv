# Development tools

Run these commands from the repository root. See
[regression comparisons](regressions/README.md) for source, prose, exception, and BM25 checks.
Keep generated reports and task notes in `tmp/`. Follow the
[task document lifecycle](TEMPORARY_FILES.md#task-documents) before adding a project guide.

## Developer Diagnostics

Developer-only diagnostics live under `dev/`.

Use `python3 -m dev.checks.check_sage_delivery` to verify recent H02A application records in
Sage's cloud store. The command checks a fixed two-minute window and exits nonzero for empty,
malformed, stale or incomplete results. Pass `--plugin` with an exact published image reference
to qualify a release. The JSON output contains counts, timestamps, response hashes and failure
categories. It does not retain sensor values or device identities. A passing readback proves
destination records, while an empty readback leaves the cause undetermined. It does not qualify
native runtime, restart or previous-writer shutdown gates. See
[Sage operations](../sage/README.md).

Use `python3 -m dev.tools.audit_python_maintainability` to rank large Python modules by direct
import fan-in. It also reports exact duplicate bodies, same-name similarity candidates, and
one-call forwarding wrappers across tracked first-party source. The audit excludes tests and
vendored or scratch trees by default. Pass `--include-tests` when test helpers are also in
scope.

`dev.tools.python_sources` owns Git discovery for the audit, Mypy, and six analysis commands.
The audit and Mypy omit missing files. The similarity and forwarding-family commands retain
missing paths so reads fail. They exclude test directories at every depth. Private-function and
forwarder-reference scans count uses from tests and omit missing files. The complexity scan can
include root tests, excludes `.venv`, and skips files with filesystem or syntax errors. The
audit can also include root tests.

The Mypy gate separates caches by runtime and interpreter identity. This prevents native import
metadata from leaking between the main, Dagster, and GIS checks. `MYPY_CACHE_DIR` selects the
parent cache directory. Its null-device setting still disables caching.

Set `GIS_PYTHON` to an installed interpreter with working `osgeo.ogr` bindings when the
project's base interpreter lacks them. The core virtual environment does not need a Python
upgrade. On this Mac, the November 6 qualification uses:

```sh
GIS_PYTHON=/opt/homebrew/bin/python3.15 make all
```

The GIS group retains native source analysis with `--follow-untyped-imports`. This cache repair
adds no source exclusions or diagnostic suppressions.

`dev.tools.python_source_facts` owns parsed module records, normalized function bodies, direct
forwarder facts, and the import reader. `imported_names` resolves relative imports and also
gives each name imported from a module, because that name can be a submodule. The
maintainability fan-in, the import-direction tests, and the image source-list test use it.
`normalized_python` gives a source's executable syntax without docstrings, so
`dev.checks.check_source_preservation` and `dev.tools.document_python_definitions` can prove
that a documentation edit left the code unchanged. `tests/dev/tools/test_package_direction.py`
keeps `dev/tools` free of `dev.checks` imports. Maintainability scoring and report formatting
stay in `dev.tools.python_maintainability`. Strict queries raise source errors. Batch queries
collect them.

Direct forwarders keep lexical paths and immediate module or class scope. Full module facts
resolve paths and retain nested functions. `FunctionRecord` stays exported through the public
maintainability report interface.

Use `python3 -m dev.checks.check_emojis` to scan repo-owned text files for stray emoji
characters. The `dev.checks.emoji_scan` module owns the immutable scan request/result contract,
filesystem discovery, ignore policy, and text matching. The package command only parses flags
and renders terminal output.

The scan ignores `CHANGELOG.md` by default. That keeps the historical entry about removed emoji
characters from producing a false positive. The scan accepts repeatable `--ignore-path` globs
for narrower sweeps. It exits non-zero on any match and prints root-relative `path:line`
locations for each match.

Use `python3 -m dev.tools.document_python_definitions <mapping.json> <paths...>` to preview
docstrings for module-level definitions, or
`python3 -m dev.tools.format_python_literals <paths...>` to preview string literal wrapping.
Add `--apply` to write changes. Both commands validate all selected files before writing.
`dev.tools.source_edit_output` owns ordered diffs, UTF-8 writes, and the final count; a failed
write stops later writes but does not undo earlier writes. Both tools also support invocation
by filename without `PYTHONPATH`.

Use `python3 -m dev.tools.move_python_modules --map moves.txt` to move Python modules, for
example when a folder splits into subfolders. Each map line holds `OLD.py NEW.py`. The tool
moves the files and rewrites the tracked references: imports, dotted names in strings and `-m`
commands, file paths in lists and tests, and relative Markdown links. It leaves `CHANGELOG.md`,
`tmp/`, `k8s/archive/`, and the recorded audits in `tests/fixtures/operational_evidence/`
unchanged, because they record the past. Add `--dry-run` to list the files it would rewrite. An
import that names a moved module together with other names stops the move before any change. A
moved file keeps each `Path(__file__).parents[N]` on the same folder when that folder is above
both locations, as a repository root is. The tool prints a `check` line for each other
`__file__` use and for each string, comment, or document line that still names an old module. A
source-text assertion on an old name can pass without checking anything, so review each `check`
line. The tool does not change the Git index.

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

VERIFY_ONLY=1 bash dev/scripts/gitlab_push_https.sh
BRANCH=<branch> bash dev/scripts/gitlab_push_https.sh
```

The expected project user is `ihv-cenic1`, so the remote resolves to:

```text
https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git
```

`VERIFY_ONLY=1` runs a push dry run for `BRANCH`, which defaults to the local `main` branch.
The dry run opens GitLab's push endpoint, skips local pre-push hooks, and sends no ref updates.
GitLab checks protected branch rules and server hooks when we send an actual update.

The helper and VS Code use separate credentials. The helper reads the token from `.env`. If
plain Git or VS Code reports a missing project, refresh the saved macOS Keychain credential for
`gitlab.nrp-nautilus.io`. Then reload the VS Code Git extension.
