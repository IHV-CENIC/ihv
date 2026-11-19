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

`dev.tools.python_source_facts` owns parsed module records, normalized function bodies, and
direct forwarder facts. Maintainability scoring and report formatting stay in
`dev.tools.python_maintainability`. Strict queries raise source errors. Batch queries collect
them.

Direct forwarders keep lexical paths and immediate module or class scope. Full module facts
resolve paths and retain nested functions. `FunctionRecord` stays exported through the public
maintainability report interface.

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

## Image dependency installers

- `install_exiftool.sh`: installs one checksum-verified upstream ExifTool source release for
  service-image builds. The Dagster and unsorted-media sorter images share this owner.

- `install_aws_cli.sh`: installs one checksum-verified AWS CLI v2 archive for the active Linux
  architecture. The Dagster and unsorted-media sorter images share this owner.

- `install_rclone.sh`: installs one checksum-verified upstream rclone binary for the active
  Linux architecture instead of relying on lagging distribution packages.

## Review image pipeline

Publish images in the catalog through GitLab CI. A push to the default branch starts the
pipeline in `.gitlab-ci.yml`. The Kubernetes runner prepares and uploads the build context. The
native build Job publishes the image. CI saves the registry digest as a job artifact.

`image_push_pipeline.py` owns the image catalog, input hashes, registry reuse, and receipts.
Builders own context selection, native build Jobs, publication, and runtime checks. The catalog
covers 26 local-context images from the runtime, Dagster, frontend, MCP, and CVAT builders.
I360, Splat, other notebook profiles, and the CVAT semantic frontend remain outside this
catalog. Those builds need external archives, source preparation, or separate context
contracts.

Preparation exports one archive and binds it to the image and input hash. Publication passes
that archive through `BUILD_CONTEXT_INPUT`; native builders upload it without staging the
sources again. The caller keeps the archive unchanged until publication returns. Builders
remove their own scratch directories and leave the supplied archive in place.

Tags use `inputs-<sha256>`. The hash includes context paths, bytes, modes, links, builder
recipes, native Job templates, runtime image defaults, and supported builder overrides. Archive
timestamps and entry order do not affect it. An existing authenticated manifest skips the
build. Only an authenticated manifest 404 permits a new build. Missing tags also repair an
absent publication without relying on the previous push's success. External package indexes and
mutable base tags can change without a source change. The input tag identifies the build
request. The returned registry digest identifies the resulting image.

The pipeline serializes builds across images and pushes with one GitLab resource group. It
uploads contexts with the AWS CLI and retains the native build resource bounds. Receipts remain
`pending` if publication or digest readback fails. Each receipt records the source commit,
input hash, review tag, and immutable image reference.

`image_build_lifecycle.py` owns interruption and overlap checks. The planner records each CI
build name before submission. All five builders accept that name through
`IHV_IMAGE_BUILD_JOB_NAME`. Operator builds retain their existing default names.

CI cleanup captures recent native logs, checks the Job UID, and sets an unfinished build's
deadline to one second. It requires a terminal Job and no active owned Pods before recording
settlement. The Job and receipt remain available. A failed read does not count as settlement.
The CI script deadline leaves time for cleanup and artifacts. A hard runner failure can prevent
cleanup. Each new publication therefore checks previous project builds and their owned Pods
before submitting another build. An unfinished build blocks publication. Registry reuse does
not submit another build.

Set `REVIEW_IMAGE_FILTER` through a per-push CI variable to select one catalog image. Omit the
filter for the full 26-image catalog. Content tags still determine which images need a build.

The pipeline selects the project-owned `ihv-review-images` runner. See
[the runner configuration](../k8s/ci/README.md) for its two namespace identities and
installation steps. CI job Pods use the `ihv-image-builder` service account and mounted
credentials. Both CI shells initialize kubectl with the existing `kubectl_runtime.sh` helper.
The main script and cleanup run in separate shells. Each shell uses the mounted service-account
token and CA to create its own runtime configuration. No stored CI kubeconfig is required.

The runner must reach the Kubernetes API, registry, and public S3 endpoint. The pinned job
image supplies Python, Bash, Git, kubectl, tar, and the AWS CLI. The registration accepts this
project's tagged jobs on protected refs only.

Prepare one context for local inspection:

```sh
python3 -m dev.images.image_push_pipeline \
  --image operations --report tmp/image-review/operations.json
```

For a release, open the successful default-branch CI job for the image. Download
`image-review/<image>.json` from its artifacts. Verify the receipt's `commit` and pin its
`immutable_image` in the workload manifest. Apply that manifest as a separate deployment. See
the [qualification record](../tmp/tasks/dev/image-push-pipeline-2026-10-16/README.md) for the
original validation. The
[completion record](../tmp/tasks/dev/image-push-pipeline-finish-2026-10-16/README.md) tracks
default-branch activation and live interruption checks.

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

Helper verification can succeed while plain Git or VS Code still reports a missing project.
Refresh the saved macOS Keychain credential for `gitlab.nrp-nautilus.io`. Then reload the VS
Code Git extension.
