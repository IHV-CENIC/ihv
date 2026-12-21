# Testing

How we check IHV before a push: the gates, their environments, the files that each runner
reads, and the known gaps. [tests/README.md](tests/README.md) explains the test layout and the
shared test helpers. [GIT.md](GIT.md) explains commit and push.

Each push to `main` also runs these gates on our NRP GitLab runner, on Linux. That check starts
after the push, so run the local gate first.

## Gates

| Command             | What it runs                                                                                                                                                                                                                                                                                                                                         |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make lint`         | The node exclusion registry check, the lint scope check, the Kubernetes request/limit ratio check of each maintained manifest, Prettier, actionlint, Ruff format and Ruff check, markdownlint, `node --check`, hadolint, PSScriptAnalyzer, xmllint, the property-list, INI, and Nginx checks, ShellCheck, `git diff --check`, and the Mypy type gate |
| `make build`        | The map frontend typecheck (`tsc`) and the Vite build                                                                                                                                                                                                                                                                                                |
| `make test`         | `make test-main`, `make test-dagster`, and `make test-titiler`, in that order                                                                                                                                                                                                                                                                        |
| `make test-main`    | The shell tests, and the main pytest suite with the Node tests                                                                                                                                                                                                                                                                                       |
| `make test-dagster` | The Dagster tests in `map/.venv`                                                                                                                                                                                                                                                                                                                     |
| `make test-titiler` | The TiTiler reader cases in the pinned TiTiler image, with Docker                                                                                                                                                                                                                                                                                    |
| `make all`          | `make format`, `make lint`, `make build`, and `make test`, in that order                                                                                                                                                                                                                                                                             |
| `make lint-repos`   | The lint scope check of IHV, `mcp`, and `coder`                                                                                                                                                                                                                                                                                                      |

## Which checks to run

1. Run `make lint` before each push. It includes the Mypy type gate, which the tests do not
   run.
2. Run the tests of each changed module. Tests mirror the source path, so the tests of
   `ingestion/media/capture/gallery.py` are in `tests/ingestion/media/capture/test_gallery.py`.
3. Run `make test` when a change reaches shared code, dependencies, the Makefile, test
   collection, or more than one area.
4. Run `make test-dagster` when a change reaches `ingestion/dagster/`.
5. Run `make test-titiler` when a change reaches `map/tiler/` or the TiTiler image.
6. Run `make build` when a change reaches `map/frontend/`.

Commit before the final checks. The contract tests read the files that Git tracks, so they skip
a new file until it is staged or committed.

## Environments

The README section on [common commands](README.md#common-commands) has the install commands.

- `.venv` runs lint and the main suite. It uses the latest Python 3.14 patch with
  `requirements.txt` and `requirements-dev.txt`.
- `map/.venv` runs the Dagster tests. It uses Python 3.14 with `requirements-dagster.txt` and
  `requirements-dev.txt`. Dagster has its own environment because its Protobuf constraint does
  not agree with the ChirpStack API runtime. When `map/.venv` is missing, `make test-dagster`
  fails. It does not skip.
- Node comes from `.nvmrc`. Run `npm ci` in the root, in `map/frontend`, in `map/better_auth`,
  and in `splat/tools`.
- Docker Desktop must run. It starts at login on our Mac. `make test-titiler` runs
  `tests.map.tiler.titiler_alpha_cases` in the pinned TiTiler image, which
  `map/k8s/titiler.yaml` names. The first run pulls the image. The target fails when Docker
  cannot run the image, or when a case fails or skips.
- Some tests use host tools. A test skips when FFmpeg, jq, a C compiler, rclone, kubectl, or
  the PostgreSQL 18 server tools are missing. A test fails when Helm, Nginx, Prometheus
  `promtool`, or PostGIS for PostgreSQL 18 is missing.

## Checks on each push

The pipeline in `.gitlab-ci.yml` runs four check jobs for each push to `main`, and for each
pipeline that we start from the Run pipeline form.

| Job             | What it runs                                         | Size           |
| --------------- | ---------------------------------------------------- | -------------- |
| `lint`          | `make lint`                                          | 2 CPUs, 4 GiB  |
| `build`         | `make build`                                         | 2 CPUs, 4 GiB  |
| `test`          | `make test-main test-dagster` with 4 workers         | 4 CPUs, 8 GiB  |
| `titiler-cases` | The TiTiler reader cases in the pinned TiTiler image | 0.5 CPU, 1 GiB |

- The first three jobs run in the `ci-check` image, which `k8s/ci/Dockerfile.ci-check` builds.
  It holds both Python environments, Node, PostgreSQL 18 with PostGIS, Nginx, and the pinned
  lint tools. `k8s/ci/prepare_check_checkout.sh` links the environments into the checkout,
  installs a requirement that a newer commit adds, and runs `npm ci`.
- A CI Pod has no Docker, so the `titiler-cases` job runs the command of `make test-titiler` in
  the TiTiler image itself.
- The jobs run as the `ihv-check-jobs` service account, which no Role binds. They also unset
  the cluster API address, so a test cannot reach the cluster.
- Each job stops after 30 minutes, and `titiler-cases` after 15 minutes.
- The tests see our local environment. `tests/conftest.py` removes `CI`, `CI_*`, and `GITLAB_*`
  before each test, so a test that needs a CI variable sets it.
- GitLab emails the pusher when a job fails. Fix the failure with a new commit.

## Files that each runner reads

- **pytest** collects the `test_*.py` files under `tests/`. The main suite skips
  `tests/ingestion/dagster/`, which `make test-dagster` runs. Files in `tests/support/`, such
  as `postgres_runtime_test_support.py`, are helpers, not test files.
  `tests/map/tiler/titiler_alpha_cases.py` is not a pytest file either. `make test-titiler`
  runs it.
- **Node**: `tests/map/better_auth/test_node_suite.py` runs `npm test` in `map/better_auth`,
  which runs those tests one at a time. It gives them a temporary PostgreSQL 18 database, and
  it fails when a test skips. `tests/dev/test_node_tests.py` runs every other tracked
  `*.test.js`, `*.test.mjs`, or `*.test.cjs` file with `node --test`. A new Node test file
  joins the gate when Git tracks it.
- **Shell**: `make test-main` runs every tracked `tests/**/test_*.sh` file with `bash`. A
  failure in any script fails the target. The scripts in `splat/scripts/test/` submit GPU Jobs
  to the cluster. They are live checks, not part of `make test`. ShellCheck reads them.
- **Lint and format** read the files that Git tracks, less the files that `.gitattributes`
  marks `ihv-lint-exclude`. See [common commands](README.md#common-commands).
- **Mypy** reads the tracked first-party Python sources. It skips tests, marked files, and the
  task records under `tmp/`.

## Rules for a run

- `-W error` makes each warning fail the run.
- A run reports every failure. To stop at the first failure while we find a cause, add `-x`.
- `TEST_WORKERS` sets the pytest-xdist workers. The default is 2. On our 12-core Mac,
  `TEST_WORKERS=8 make test` ran the main suite in 129 s instead of 317 s, with the same
  results.
- `--durations=25` lists the 25 slowest tests of each suite.
- The `dev.checks.pytest_timeout_policy` plugin records a test that ends in a timeout as
  `inconclusive`, with a `TIMEOUT` status. The run continues to the later tests. At the end,
  the run fails when any test timed out. The `Inconclusive timeouts` section of the output
  lists each one. A test can attach evidence that is safe to show as an `ihv_timeout_evidence`
  user property, and the section prints its first 4,000 characters.
- We have no coverage tool and no coverage threshold.

## Skipped tests

A full `make test` on our Mac skips no test. Each skip means that a host tool is missing or
that a test changed.

## Run times

These times are from our Mac on December 19, 2026, at commit `424ec5fdf`:

| Step                                                | Time                                                                          |
| --------------------------------------------------- | ----------------------------------------------------------------------------- |
| `make lint`                                         | 40 s                                                                          |
| `make build`                                        | 2 s                                                                           |
| `make test`                                         | `make test-main`, `make test-dagster`, and `make test-titiler`, in that order |
| `make test-main`                                    | The shell tests, and the main pytest suite with the Node tests                |
| Main pytest suite, 2 workers                        | 317 s                                                                         |
| Main pytest suite, 8 workers                        | 129 s                                                                         |
| NRP `test` job, 4 CPUs                              | 19 min, with 16 min for the main suite                                        |
| Dagster suite, 2 workers                            | 22 s                                                                          |
| Slowest test, `test_resource_rules_with_prometheus` | 60 s                                                                          |

## Known risks

- The push checks start after the push. A commit that fails them stays on `main` until a new
  commit repairs it.
- The NRP `test` job took 7 to 23 of its 30 minutes in six passing pipelines on December 20.
  The time changes with the runner node. A slower node or a larger suite can reach the limit.
- The `ci-check` image holds the requirements of the commit that built it. A newer requirement
  installs at the start of each job until we publish the image again.
