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
| `make test-main`    | The shell tests, and the main pytest suite with the Node and Vitest tests                                                                                                                                                                                                                                                                            |
| `make test-dagster` | The Dagster tests in `map/.venv`                                                                                                                                                                                                                                                                                                                     |
| `make test-titiler` | The TiTiler reader cases in the pinned TiTiler image, with Docker                                                                                                                                                                                                                                                                                    |
| `make map-test`     | The map frontend Vitest suite, which `make test-main` also runs                                                                                                                                                                                                                                                                                      |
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
6. Run `make build` and `make map-test` when a change reaches `map/frontend/`.

Commit before the final checks. The contract tests read the files that Git tracks, so they skip
a new file until it is staged or committed. `python3 -m dev.tools.check_commit lint test` runs
make targets on a clean worktree of the commit, as [GIT.md](GIT.md#before-a-push) says.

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

The pipeline in `.gitlab-ci.yml` runs three check jobs for each push to `main`, and for each
pipeline that we start from the Run pipeline form.

| Job             | What it runs                                         | Size           |
| --------------- | ---------------------------------------------------- | -------------- |
| `lint-build`    | `make -k lint build`                                 | 2 CPUs, 4 GiB  |
| `test`          | `make test-main test-dagster` with 4 workers         | 4 CPUs, 8 GiB  |
| `titiler-cases` | The TiTiler reader cases in the pinned TiTiler image | 0.5 CPU, 1 GiB |

- The first two jobs run in the `ci-check` image, which `k8s/ci/Dockerfile.ci-check` builds. It
  holds both Python environments, Node, PostgreSQL 18 with PostGIS, Nginx, and the pinned lint
  tools. `k8s/ci/prepare_check_checkout.sh` links the environments into the checkout, installs
  a requirement that a newer commit adds, and runs `npm ci` in the package folders that
  `CHECK_NPM_PACKAGES` names. `lint-build` installs the root and `map/frontend` packages, and
  `test` installs all four.
- The frontend build takes seconds, so it runs in the lint Pod. Its own Pod spent 81 to 340 s
  on the Pod start, the checkout, and `npm ci`. `make -k` runs the build also after a lint
  failure.
- A CI Pod has no Docker, so the `titiler-cases` job runs the command of `make test-titiler` in
  the TiTiler image itself.
- The jobs run as the `ihv-check-jobs` service account, which no Role binds, and unset the
  cluster API address. The Pod still mounts the token of the account, and our client then calls
  `kubernetes.default.svc`, as a test did in pipeline 101457. The network guard fails a test
  that reaches a host outside the Pod.
- The `test` job stops after 45 minutes, `titiler-cases` after 15 minutes, and each other job
  after 30 minutes.
- The tests see our local environment. Before each test, `tests/conftest.py` removes `CI`,
  `CI_*`, and `GITLAB_*`, and points `KUBERNETES_SERVICEACCOUNT_DIR` at a missing directory. A
  test that needs a CI variable or a service account sets it.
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
- **Vitest**: `tests/map/frontend/test_vitest_suite.py` runs `npm test` in `map/frontend`.
  Vitest runs each `map/frontend/test/**/*.test.ts` and `*.test.tsx` file. It resolves imports
  with `vite.config.ts`, so a test can import any frontend module through `@/`. The gate fails
  when a test fails or skips, when no test runs, or when a test file does not run. `tsc` checks
  the test files too. Test paths mirror `src`: the tests of `src/catalog/mapCatalogRecords.ts`
  are in `test/catalog/mapCatalogRecords.test.ts`. A component test is a `*.test.tsx` file
  whose first comment names `@vitest-environment jsdom`. It renders the component with Testing
  Library and acts on it with `user-event`.
- **Shell**: `tests/dev/test_shell_tests.py` runs every tracked `tests/**/test_*.sh` file with
  `bash`, as one test each, so pytest-xdist runs them beside the Python tests. The scripts in
  `splat/scripts/test/` submit GPU Jobs to the cluster. They are live checks, not part of
  `make test`. ShellCheck reads them.
- **Lint and format** read the files that Git tracks, less the files that `.gitattributes`
  marks `ihv-lint-exclude`. See [common commands](README.md#common-commands).
- **Mypy** reads the tracked first-party Python sources. It skips tests, marked files, and the
  task records under `tmp/`.

## Rules for a run

- `-W error` makes each warning fail the run.
- A run reports every failure. To stop at the first failure while we find a cause, add `-x`.
- `TEST_WORKERS` sets the pytest-xdist workers. The default is 8. On December 19, on our
  12-core Mac, `TEST_WORKERS=8 make test` ran the main suite in 129 s instead of 317 s with 2
  workers, with the same results. On December 30, 8 and 12 workers each took 162 to 172 s for
  11,579 tests, so more workers do not help. The CI `test` job sets 4 for its 4 CPUs.
- `--durations=25` lists the 25 slowest tests of each suite.
- `LINT_JOBS` sets the parallel jobs of Prettier, ShellCheck, and `node --check` in `make lint`
  and `make format`. The default is 4, because a CI Pod sees the CPUs of its host, not its
  quota. Prettier runs its parallel CLI, `--experimental-cli`, without a cache.
- The `dev.checks.pytest_timeout_policy` plugin records a test that ends in a timeout as
  `inconclusive`, with a `TIMEOUT` status. The run continues to the later tests. At the end,
  the run fails when any test timed out. The `Inconclusive timeouts` section of the output
  lists each one. A test can attach evidence that is safe to show as an `ihv_timeout_evidence`
  user property, and the section prints its first 4,000 characters.
- The `dev.checks.pytest_network_guard` plugin fails a test that looks up or connects to a host
  other than this machine, also when the test catches the error. Loopback addresses,
  `localhost`, and Unix sockets stay open. On December 30, three tests sent a HEAD request to
  public S3 and failed the CI `test` job after 30 s, and two asked the cloud metadata service
  for S3 keys. Replace such a call with a test double, or give stand-in keys.
- We have no coverage tool and no coverage threshold.

## Skipped tests

A full `make test` on our Mac skips no test, and neither does the NRP `test` job. Only a
missing host tool skips a test. A missing Python package fails the run: the Dagster tests and
the COG coverage test import their packages directly, so a broken `.venv` or `map/.venv` shows
as failures.

## Run times

Our Mac times are from December 31, 2026, at commit `8e2c062e7`, in a `check_commit` worktree
with `TEST_WORKERS=8` and the shared Mypy cache. Other sessions also used the Mac. The NRP
times are from pipeline 101469 of December 31, at commit `b8b0ca23a`. Its `test` job ran on an
AMD EPYC 9254 with 4 workers. The NRP column gives the job time for `lint-build` and
`titiler-cases`, and the pytest time for the two suites.

| Step              | Our Mac, December 31 | NRP pipeline 101469, December 31 |
| ----------------- | -------------------- | -------------------------------- |
| `make lint`       | 28 s                 | 221 s, with the build            |
| `make build`      | 1.5 s                | in `lint-build`                  |
| Main pytest suite | 168 s                | 404 s                            |
| Dagster suite     | 18 s                 | 32 s                             |
| TiTiler cases     | 0.9 s                | 153 s                            |

The Mypy gate of `make lint` runs its main, Dagster, and GIS groups one after another. Run at
the same time, they took 19 s instead of 30 s with a cold cache on our Mac, but no less in the
2-CPU `lint-build` job, so we kept the serial gate. The two macOS mount shell tests give the
scripts a `sleep` that waits 0.05 s, because their fakes answer at once. The recovery test took
10.5 s with the real waits and now takes 3.1 s, most of it in the first-run check below.

The NRP times change with the node. On December 31 the main suite took 404 s on an AMD EPYC
9254 (pipeline 101469), 455 s on an Intel Xeon Gold 6338 (101477), and 1,057 s on an Intel Xeon
Silver 4116 (101457). The whole `test` job took 555, 710, and 1,312 s.

On our Mac, Cisco Secure Endpoint checks each new executable file at its first run. That run
takes 130 to 300 ms. The next run of the same file takes 5 to 10 ms, and so does a hard link to
a checked file. The main suite writes 1,114 executable test doubles in 619 tests, but only 303
contents. So `write_executable` writes each content once in each test process, read-only, and
hard-links it to each double. A run now makes about 415 new executable files instead of 1,114.
In three alternating pairs of runs on December 31, the main suite took 171 to 178 s without the
shared files and 139 to 168 s with them. In one pair, the 624 tests that write doubles used 613
s of worker time without them and 353 s with them. The NRP jobs run on Linux without the check.
A Mac duration of a test that writes test doubles includes this check.

## Known risks

- The push checks start after the push. A commit that fails them stays on `main` until a new
  commit repairs it.
- The NRP `test` job took 7 to 23 minutes in six passing pipelines on December 20. The time
  changes with the runner node. On December 26 the job of pipeline 100184 reached its limit,
  then 30 minutes, at 96% of the main suite on an Intel Xeon E5-2680 v3. Its retry took 22
  minutes on an AMD EPYC 7402P, which took 16 to 18 minutes the day before. So the job has 45
  minutes. A slower node or a larger suite can still reach the limit.
- Each of the 26 React components in `map/frontend/src` outside `components/ui/` has a
  component test. The primitives in `components/ui/` have none of their own. A component test
  reaches one only through the component that uses it.
- The `ci-check` image holds the requirements of the commit that built it. A newer requirement
  installs at the start of each job until we publish the image again.
