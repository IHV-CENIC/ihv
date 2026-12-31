# IHV-CENIC Precision Agriculture Project

This repository contains the operational code and planning documents for the Iron Horse
Vineyard CENIC project.

**[Open the map webapp](https://map-ihv-cenic.nrp-nautilus.io/)** ·
[Field workspace](https://map-ihv-cenic.nrp-nautilus.io/field-capture) (sign-in required) ·
[Map user guide](map/WEBAPP.md). See [ACCESS.md](ACCESS.md#choose-an-access-method) for project
service links and access requirements. See [ADMIN.md](ADMIN.md) for operator-only
initialization, credentials, and access policy.

The main workstreams are:

- map-first planning for a vineyard operations application
- field-data storage infrastructure that moves local capture data through S3 into CephFS
- field telemetry dashboards managed in ThingsBoard and fed by InfluxDB, including the public
  PurpleAir dashboard, tracked fleet-health exports, and live-backed inventory artifacts
- an MCP-backed retrieval stack for documents, code, images, and video, built around Qdrant
- a Sage forwarder that republishes decoded ChirpStack LoRaWAN measurements from the H02A node
- an in-cluster media sorter that routes unsorted field media by vineyard block
- Kubernetes-based Gaussian splatting and nerfstudio workflows

## Service access

| Service             | Link or setup guide                                                                                                                             | Access                                                                         |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Map webapp          | [Open map](https://map-ihv-cenic.nrp-nautilus.io/)                                                                                              | Public viewing                                                                 |
| Field workspace     | [Open workspace](https://map-ihv-cenic.nrp-nautilus.io/field-capture)                                                                           | Sign-in required                                                               |
| ThingsBoard         | [Open ThingsBoard](https://tb.nrp-nautilus.io/) · [Service guide](sensors/thingsboard/README.md)                                                | Project account                                                                |
| Public dashboards   | [Choose a dashboard](ACCESS.md#thingsboard-public-dashboards)                                                                                   | No account when routes work. Direct links returned HTTP 404 on October 9, 2026 |
| InfluxDB            | [Open InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/) · [Service guide](sensors/influxdb/README.md)                                | Project account or scoped API token                                            |
| Sensor readings API | [Measurements](https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/measurements) · [API guide](sensors/influxdb/public_api/README.md) | No account                                                                     |
| PostGIS / pgSTAC    | [Tunnel and QGIS setup](map/QGIS.md)                                                                                                            | Approved read-only account and local tunnel                                    |
| STAC HTTP catalog   | [Open catalog](https://map-ihv-cenic.nrp-nautilus.io/stac/)                                                                                     | Public reads                                                                   |
| TimescaleDB         | [SQL workflow](sensors/dashboard/README.md#in-cluster-sensor-store-reconciliation)                                                              | Cluster access                                                                 |
| ChirpStack          | [Open ChirpStack](http://137.164.38.253:8080/) · [Service guide](sensors/CHIRPSTACK.md)                                                         | Project account                                                                |
| CVAT                | [Open CVAT](https://cvat-ihv-cenic.nrp-nautilus.io/) · [Annotation guide](vision/README.md)                                                     | CVAT account                                                                   |
| JupyterHub          | [Open JupyterHub](https://ihv-cenic.nrp-nautilus.io/) · [Notebook guide](notebooks/README.md)                                                   | Approved CILogon identity                                                      |
| MCP                 | [Endpoint health](https://mcp-ihv-cenic.nrp-nautilus.io/health) · [Client guide](ACCESS.md#ihv-mcp-server)                                      | Project API key                                                                |
| S3                  | [Endpoint](https://s3-west.nrp-nautilus.io/) · [Access guide](ACCESS.md#read-only-object-storage)                                               | Anonymous reads on documented prefixes                                         |
| CephFS WebDAV       | [Open WebDAV](https://cephfs-ihv-cenic.nrp-nautilus.io/) · [Storage guide](storage/README.md)                                                   | Project credentials                                                            |
| Dagster reports     | [Open reports](https://ihv-dagster-webdav.nrp-nautilus.io/) · [Map operations](map/README.md#quick-access)                                      | Project credentials                                                            |
| Prometheus          | [Open Prometheus](https://prometheus.nrp-nautilus.io/) · [Monitoring guide](k8s/monitoring/README.md)                                           | Cluster monitoring access                                                      |
| Coder               | [Endpoint](https://ihv-cenic-coder.nrp-nautilus.io/) · [Deployment guide](../coder/README.md)                                                   | Intentionally off. Application and database stopped. Storage retained.         |

Database services have setup links where no public browser endpoint exists.

## Repository Layout

- [`sensors/`](sensors/README.md) - sensor integrations, recovery tools, dashboards, and
  catalogs. Track sensor work in [sensors/TODO.md](sensors/TODO.md).
- `ingestion/` - intake, classification, sorting, and review workflows; Dagster lives in
  `ingestion/dagster/`.
- `common/` - Python primitives shared by multiple subsystems.
- `dev/` - development, validation, and regression-comparison tools.
- `../coder/` - standalone NRP Coder Helm values, PostgreSQL and owner-bootstrap manifests,
  deployment automation, and runtime verification
- `../mcp/` - Standalone MCP/Qdrant services, retrieval indexers, Kubernetes manifests, and
  runbooks
- [`sage/`](sage/README.md) - integration guidance for the standalone H02A forwarder
- `storage/` - S3, CephFS, WebDAV, and macOS/Windows backup and mount resources
- `splat/` - Gaussian splatting pipeline configs, jobs, scripts, and docs
- `vision/` - vineyard vision workflow notes plus the in-cluster CVAT labeling deployment
- `notebooks/` - shared JupyterHub configuration and notebook setup notes
- `gis/` - KML, QGIS, and block geometry assets used by map and sorter workflows
- `map/` - map application, frontend, planning docs, and PostGIS/pgSTAC resources
- `k8s/` - general cluster operations, shared runtime images, configuration, and monitoring
- `metadata/` - capture-hardware reference tables, vendor SDK archives, and the Meta glasses
  capture notes in `metadata/glasses/`
- `security/` - the credential-free evidence retained by the audits in `SECURITY.md`
- `tests/` - first-party pytest coverage for shared helpers and operational behavior
- `tmp/` - task documents, logs, and retained evidence; keep executable code with its owner.

## Folder organization

Project roots contain documents and subfolders. Reusable code, configuration, workflows and
data live in named subfolders. Import each module from its owner. Do not add wrappers at
retired root paths.

| Folder       | Main owners                                                                                                                                            |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `common/`    | `config/`, `gis/`, `io/`, `postgres/`, `protocols/`, `s3/`, `values/`                                                                                  |
| `dev/`       | `analysis/`, `checks/`, `install/`, `regressions/`, `scripts/`, `tools/`                                                                               |
| `ingestion/` | `catalog/`, `commands/`, `contracts/`, `dagster/`, `intake/`, `media/`, `odm/`, `review/`, `sorter/`, `sorting/`, `spatial/`, `storage/`, `workflows/` |
| `k8s/`       | `alerting/`, `failure_logging/`, `images/`, `jobs/`, `migrations/`, `monitoring/`, `nodes/`, `runtime/`, `waggle/`                                     |
| `map/`       | `postgres/`, `deployment/`, `environment/` and the existing application folders                                                                        |
| `notebooks/` | `generators/`, `images/`, `k8s/`, `scripts/`, `workflows/`                                                                                             |
| `sensors/`   | `inventory/`, `replay/`, `transport/`, `data/` and the existing integration folders                                                                    |
| `storage/`   | `config/`, `diagnostics/` and the existing recovery and platform folders                                                                               |
| `vision/`    | `cvat/`, `config/` and the existing model and deployment folders                                                                                       |
| `gis/`       | `planning/`, `maps/`, `data/` and the existing GIS tool folders                                                                                        |
| `tests/`     | Production domain folders, shared helpers in `support/`, and Dagster cases in `ingestion/dagster/`                                                     |

Some folders have a new name. Registry image names did not change. If an old link or script
names a path in the first column, use the path in the second column.

| Old path      | New path        |
| ------------- | --------------- |
| `GIS/`        | `gis/`          |
| `tests/GIS/`  | `tests/gis/`    |
| `yolo/`       | `vision/`       |
| `tests/yolo/` | `tests/vision/` |

Coder and MCP belong to separate repositories. IHV keeps cross-project links and commands but
no local source copies. The local residual folders contained only Finder metadata and Python
bytecode caches.

## Start Here

- System structure, dependency families, and related repositories:
  [architecture overview](ARCHITECTURE.md)
- Sensor integrations, directory contents, and current work:
  [sensors/README.md](sensors/README.md)
- Dashboard planning and access notes:
  [sensors/dashboard/README.md](sensors/dashboard/README.md)
- ThingsBoard upgrade, backup, and rollback runbook:
  [sensors/thingsboard/UPGRADE.md](sensors/thingsboard/UPGRADE.md)
- ChirpStack implementation and outage recovery: [sensors/CHIRPSTACK.md](sensors/CHIRPSTACK.md)
- MCP stack: [mcp/README.md](../mcp/README.md)
- Sage ChirpStack forwarder: [sage/README.md](sage/README.md)
- Field data storage and backup flow: [storage/README.md](storage/README.md)
- Shared scripts and operational helpers: [k8s/README.md](k8s/README.md)
- Unsorted media sorter: [ingestion/sorter/README.md](ingestion/sorter/README.md)
- Gaussian splatting pipeline: [splat/README.md](splat/README.md)
- YOLO labeling and CVAT deployment: [vision/README.md](vision/README.md)
- CVAT cloud recovery copies:
  [storage/recovery/protection/cvat-cloud-recovery.md](storage/recovery/protection/cvat-cloud-recovery.md)
- Notebook setup and JupyterHub access: [notebooks/README.md](notebooks/README.md)
- NRP Coder deployment and access: [coder/README.md](../coder/README.md)
- Map application planning: [map/README.md](map/README.md)
- Test suite notes: [tests/README.md](tests/README.md)
- Test gates, their scope, and known gaps: [TESTING.md](TESTING.md)
- Commit and push rules: [GIT.md](GIT.md)
- Security audit and deployment credential rules: [SECURITY.md](SECURITY.md)
- Scratch workspace policy and cleanup inventory:
  [temporary-file policy](dev/TEMPORARY_FILES.md)

Project-level tracking lives in [TODO.md](TODO.md), and user-visible history lives in
[CHANGELOG.md](CHANGELOG.md).

## Documentation lifecycle

Keep maintained setup, usage, architecture, and recovery guides with their project owner. Start
task plans and execution notes in `tmp/tasks/<owner>/<task>/`. Promote reusable guidance to the
project docs when behavior changes or a feature needs its own guide. Keep cited task evidence
local and untracked. See the [document policy](dev/TEMPORARY_FILES.md#task-documents) and
[local task record index](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/README.md).

## Shared JupyterHub Access

Use the shared `ihv-cenic` JupyterHub when we want a browser-based notebook environment on the
cluster instead of running notebooks locally.

- URL: <https://ihv-cenic.nrp-nautilus.io/>
- Authentication: click the CILogon sign-in button, then choose Sonoma State University,
  University of California, San Diego, or University of California, Riverside.
- Allowed identities currently map to `sonoma.edu`, `ucsd.edu`, and `ucr.edu` email addresses.
- JupyterLab is the default landing page after login.

The shared field-data CephFS PVC `ihv-data-cephfs-west-v1` is mounted read-only into every
JupyterHub user pod at `/home/shared/ihv-data`. Notebook workflows also receive
`NOTEBOOK_DATA_ROOT` pointing at that path. See [notebooks/README.md](notebooks/README.md) for
login, profiles, and notebook storage guidance. The YOLO profile also mounts its maintained
workflows at `/home/jovyan/ihv-notebooks`. Rebuild that profile image after notebook changes to
synchronize the visible files with their tracked sources.

## Field Data Flow

The primary field-data path is local -> S3 -> CephFS:

1. The backup Mac reads `/Volumes/ihv-studio-ext/IHV-UPLOAD` and syncs it to
   `s3://ihv-cenic/IHV_UPLOAD/`.
2. The `ihv-s3-to-cephfs-nightly` CronJob mirrors that `IHV_UPLOAD/` prefix into the
   `ihv-data-cephfs-west-v1` PVC at `/home/shared/ihv-data/IHV_UPLOAD`.
3. Cluster workloads and JupyterHub users read field data from CephFS.

Use [storage/README.md](storage/README.md) for setup, LaunchAgents, manual sync commands, and
recovery notes.

## Common Commands

```bash
# Python setup
# Use the latest Python 3.14 patch (3.14.7 at the time of this validation).
python3.14 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt

# Required isolated Dagster/Kubernetes test environment
python3.14 -m venv map/.venv
./map/.venv/bin/python -m pip install \
  -r requirements-dagster.txt -r requirements-dev.txt

# Make target discovery
make help

# Format, lint, build, or run the complete ordered validation bundle
make format
make lint
make build
make all

# Mount or unmount the configured S3 bucket
make s3-mount
make s3-unmount

# JavaScript dependencies
nvm install
nvm use
npm install --global npm@12.0.2
npm ci
npm --prefix map/frontend ci
npm --prefix map/better_auth ci
npm --prefix splat/tools ci

# macOS validation binaries and PowerShell analyzer
brew install actionlint coreutils exiftool ffmpeg gdal hadolint helm nginx \
  postgis postgresql@18 powershell prometheus rclone shellcheck
pwsh -NoProfile -NonInteractive -Command \
  'Install-Module PSScriptAnalyzer -RequiredVersion 1.25.0 -Scope CurrentUser -Force'

# Enable the repository Git hook for this clone
make install-git-hooks

# Individual validation components remain available when diagnosing a failure
make test
make map-typecheck
make map-build
make map-test
```

`make all` runs formatting, all lint checks, the frontend typecheck/build, and every Python,
JavaScript, and shell test in that order. Its tracked-file discovery covers Markdown, GitHub
Actions workflows, JavaScript, Dockerfiles, PowerShell, QGIS XML, property-list templates, INI
files, and the maintained Nginx fragment. PowerShell has no test suite, so `make format` and
`make lint` run the PSScriptAnalyzer formatter and analyzer over the tracked `.ps1` files
instead. `xmllint` parses the XML files. The property-list, INI, and Nginx commands bind their
concrete validators and help descriptions directly to one shared ordered path-validation
command owner.

Each lint and format command reads the files that Git tracks, less the files that
`.gitattributes` marks `ihv-lint-exclude`. A tracked file is ours, also under an ignored folder
such as `tmp/`. `.gitignore` keeps local output, such as environments, dependencies, and
runtime data, out of Git. The type gate and the source audits use the same list, less the task
records under `tmp/`, because those records are not source modules.

`make format` runs `python3 -m dev.tools.lint_scope write` first. That command writes
`.prettierignore`, `.markdownlint-cli2.jsonc`, and the Ruff `extend-exclude` block in
`pyproject.toml` from `.gitignore` and `.gitattributes`, so editors and other tool runs skip
the same files. `make lint` runs `python3 -m dev.tools.lint_scope check`. The check fails when
a generated list is stale, when a mark matches no tracked file, or when Prettier or Ruff would
read a marked file or skip a file of ours. Do not edit the generated lists. Mark imported files
in `.gitattributes`, or add local output to `.gitignore`, then run `make format`.

The sibling `mcp` and `coder` repositories use the same rule. `make lint-repos` runs the check
on IHV and on the checkouts at `MCP_DIR` and `CODER_DIR`, which default to `../mcp` and
`../coder`. To refresh their lists, run `python3 dev/tools/lint_scope.py write --repo ../mcp`
or `--repo ../coder`. The `mcp` lint runs the check too. `coder` stays standalone, so its own
lint does not.

Git skips whitespace checks on `.patch` files to preserve patch context.

Both development environments use the latest Python 3.14 patch. Dagster and dagster-k8s still
use the dedicated `map/.venv` environment because their Protobuf constraint is incompatible
with the ChirpStack API generated-code runtime required by the general environment. The
checked-in `map/environment/.envrc` selects that environment through
`direnv exec map/environment <command>` from the repository root. `make all` excludes Dagster
modules from the general pytest phase and runs every matching Dagster test once through
`make test-dagster`. A missing isolated environment is a hard failure rather than a skip.
`make test-titiler` then runs the TiTiler reader cases in the pinned TiTiler image with Docker.
`requirements-dagster.txt` pins the same five direct Dagster packages used by the runtime image
build, so rerun its install command after that file changes.

The checked-in VS Code settings discover both environments through the Python Environments
extension and select the root venv for general Python, Ruff, and Mypy work. Mypy is installed
from `requirements-dev.txt` and reads `mypy.ini`. Run the complete Python source gate with:

```bash
make mypy
```

`make lint` and `make all` include this gate. It checks every tracked first-party Python source
from the maintainability inventory, excluding tests, vendor code, reference material, and
runtime data. Stage new Python files before the final gate so Git discovery includes them.
Tests remain covered by the general and isolated Dagster pytest gates.

The type gate checks Dagster diagnostics with `map/.venv/bin/python`; set `DAGSTER_PYTHON` to
select another installed Dagster environment. Shared source owners remain in the main
type-check group. The GDAL map diagnostic uses the base Python environment for `osgeo`; set
`GIS_PYTHON` to a Python executable with GDAL installed when that differs from the base
interpreter. Missing runtime dependencies fail validation.

The root `.envrc` selects Homebrew Python 3.15 when its GDAL bindings are available. An
explicit `GIS_PYTHON` value takes precedence. Run `direnv allow` after changing `.envrc` to
load that configuration in the local shell.

Development dependencies supply S3, YAML, Django, pandas, protobuf, and gRPC stubs, plus the
sensor notebook, MQTT, Waggle, and Kubernetes libraries. Mypy follows installed source for the
untyped InfluxDB client, ChirpStack API, Waggle, Kubernetes, and JupyterHub packages. Dagster
stays in `map/.venv` because of its Protobuf constraint. CVAT server models and GPU inference
libraries stay in their deployment images. Their exact imports have `import-not-found`
allowances, following the existing Dagster convention. These allowances do not suppress
first-party body errors or exclude any first-party modules. Runtime tests cover the adapters
with injected clients and models. The root type gate does not verify deployment-only package
APIs.

Open `ihv.code-workspace` for IHV and the sibling Coder and MCP repositories. The local
checkout is `/Users/joeording/ihv-cenic/ihv`. Use `../ihv-cenic.code-workspace` for a local
group workspace. List `ihv` and future sibling repositories as separate folders with relative
paths. Each repository then loads its own `.vscode/settings.json`. Opening only the containing
`ihv-cenic` folder does not load the settings in `ihv/.vscode/`. Keep the group workspace
outside the individual repositories and keep interpreter and formatter settings with each
owner.

Mypy uses a window-level import strategy. Set `mypy-type-checker.importStrategy` to
`fromEnvironment` in each `.code-workspace` file, including a local group workspace. Folder
settings cannot supply that window-level value. Assign the root project to `.venv` and the map
project to `map/.venv` through the Python Projects view. Leave `ruff.configuration` unset for
normal file discovery, or give it a configuration file path. An empty string resolves to the
workspace directory and fails as a file path.

For the GitLab checkout with a GitHub mirror, keep a named `github` fetch remote for the
existing mirror at `https://github.com/joeording3/ihv.git`. Both workspace files select
`github` through `githubPullRequests.remotes`. This allows the GitHub pull request list to load
while GitLab remains the branch upstream. The extension can still issue a server mismatch
warning when its branch review or Copilot PR watcher follows a GitLab upstream. Changing the
pull request list setting does not change that branch lookup.

The Python Environments extension manages both Python projects. After moving a checkout, check
both `.venv` and `map/.venv` for old interpreter paths. Run `direnv allow` in the repository
root and `direnv allow map/environment` after reviewing both `.envrc` files. Check Git
credential-helper paths and linked worktrees as well.

Reload the VS Code window after replacing an environment so extension processes release the old
interpreter before rediscovery.

Default pytest discovery is scoped to `tests/`, which keeps vendored or upstream-only suites
out of normal validation unless we opt into them explicitly. The lint and format commands read
only tracked files, less the files marked `ihv-lint-exclude`.

## Local Environment Files

- Copy `.env.example` to `.env` to start. The template covers the Qdrant, MCP, embedding,
  S3/Ceph, and GitLab keys. Add the SMTP, ChirpStack, PurpleAir, and InfluxDB keys that each
  subsystem README documents when we need them. `dev/scripts/gitlab_push_https.sh` also needs
  `GITLAB_TOKEN`, which the template does not carry. `make coder-deploy` delegates to the
  standalone Coder repository. That repository reads its own protected `.env`, fills an empty
  `CODER_PASS` with a generated password, and enforces mode `0600`. The extraction preserves
  the original shared environment file.
- Create `../mcp/.env` with the MCP/Qdrant settings we need when we want local MCP/Qdrant
  defaults.
- Keep local `.env` files untracked. The sibling MCP repository ignores its local `.env`. This
  repo ignores `.env` and `notebooks/.env.notebook`.

Notebook-specific package setup, `.env.notebook` usage, and S3 examples live in
[notebooks/README.md](notebooks/README.md).

## Documentation Boundaries

This root README focuses on project orientation, repository structure, and the common setup
path. Workflow-specific commands and troubleshooting are in the README closest to the relevant
files:

- sensor integrations and fleet work in [sensors/README.md](sensors/README.md) and
  [sensors/TODO.md](sensors/TODO.md)
- MCP and retrieval operations in `../mcp/README.md`
- storage and backup operations in `storage/README.md`
- shared helper scripts in `k8s/README.md`
- sorter behavior and run commands in `ingestion/sorter/README.md`
- map planning context in `map/README.md`
- testing conventions in `tests/README.md`

Project-wide vineyard research is retained in the
[IHV Background Research Overview](<IHV Background Research Overview.md>).
