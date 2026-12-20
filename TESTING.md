# Testing

How we check IHV before a push: the gates, their environments, the files that each runner
reads, and the known gaps. [tests/README.md](tests/README.md) explains the test layout and the
shared test helpers. [GIT.md](GIT.md) explains commit and push.

No CI runs these checks. The GitLab pipeline only publishes images, so the local gate is our
only gate.

## Gates

| Command             | What it runs                                                                                                                                                                                                                                                           |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make lint`         | The node exclusion registry check, the lint scope check, Prettier, actionlint, Ruff format and Ruff check, markdownlint, `node --check`, hadolint, PSScriptAnalyzer, xmllint, plutil, the INI and Nginx checks, ShellCheck, `git diff --check`, and the Mypy type gate |
| `make build`        | The map frontend typecheck (`tsc`) and the Vite build                                                                                                                                                                                                                  |
| `make test`         | The Better Auth Node tests, the shell tests, the main pytest suite, and then `make test-dagster`                                                                                                                                                                       |
| `make test-dagster` | The Dagster tests in `map/.venv`                                                                                                                                                                                                                                       |
| `make all`          | `make format`, `make lint`, `make build`, and `make test`, in that order                                                                                                                                                                                               |
| `make lint-repos`   | The lint scope check of IHV, `mcp`, and `coder`                                                                                                                                                                                                                        |

## Which checks to run

1. Run `make lint` before each push. It includes the Mypy type gate, which the tests do not
   run.
2. Run the tests of each changed module. Tests mirror the source path, so the tests of
   `ingestion/media/capture/gallery.py` are in `tests/ingestion/media/capture/test_gallery.py`.
3. Run `make test` when a change reaches shared code, dependencies, the Makefile, test
   collection, or more than one area.
4. Run `make test-dagster` when a change reaches `ingestion/dagster/`.
5. Run `make build` when a change reaches `map/frontend/`.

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
- Node comes from `.nvmrc`. Run `npm ci` in the root, in `map/frontend`, and in
  `map/better_auth`.
- Some tests use host tools. A test skips when FFmpeg, jq, a C compiler, rclone, kubectl, or
  the PostgreSQL 18 server tools are missing. A test fails when Helm, Nginx, or Prometheus
  `promtool` is missing.

## Files that each runner reads

- **pytest** collects the `test_*.py` files under `tests/`. The main suite skips
  `tests/ingestion/dagster/`, which `make test-dagster` runs. Files in `tests/support/`, such
  as `postgres_runtime_test_support.py`, are helpers, not test files.
- **Node**: `npm --prefix map/better_auth test` runs the `map/better_auth` tests one at a time.
  `tests/dev/test_node_tests.py` runs every other tracked `*.test.js`, `*.test.mjs`, or
  `*.test.cjs` file with `node --test`. A new Node test file joins the gate when Git tracks it.
- **Shell**: `make test` runs every tracked `tests/**/test_*.sh` file with `bash`. A failure in
  any script fails `make test`. The scripts in `splat/scripts/test/` submit GPU Jobs to the
  cluster. They are live checks, not part of `make test`. ShellCheck reads them.
- **Lint and format** read the files that Git tracks, less the files that `.gitattributes`
  marks `ihv-lint-exclude`. See [common commands](README.md#common-commands).
- **Mypy** reads the tracked first-party Python sources. It skips tests, marked files, and the
  task records under `tmp/`.

## Rules for a run

- `-W error` makes each warning fail the run.
- `pyproject.toml` sets `--maxfail=1`, so a run stops at the first failure. To see more
  failures while we find a cause, add a larger value, such as `--maxfail=100`.
- `TEST_WORKERS` sets the pytest-xdist workers. The default is 2. On our 12-core Mac,
  `TEST_WORKERS=8 make test` ran the main suite in 129 s instead of 317 s, with the same
  results.
- `--durations=25` lists the 25 slowest tests of each suite.
- The `dev.checks.pytest_timeout_policy` plugin records a test that ends in a timeout as
  `inconclusive`, with a `TIMEOUT` status. The run continues, and the run still exits 0. Read
  the `Inconclusive timeouts` section of the output. Do not count an inconclusive test as a
  pass.
- We have no coverage tool and no coverage threshold.

## Skipped tests

A full `make test` on our Mac shows 9 skipped pytest cases and 2 skipped Node cases. No gate
runs these 11 tests:

| Tests                                                      | Count | Needs                                                                       |
| ---------------------------------------------------------- | ----: | --------------------------------------------------------------------------- |
| `tests/map/tiler/test_titiler_alpha.py`                    |     7 | `rio_tiler` and `titiler`, from the pinned TiTiler image                    |
| `tests/map/field_capture/persistence/test_revisions_db.py` |     2 | `FIELD_CAPTURE_TEST_POSTGIS_DSN`, for an isolated PostGIS database          |
| `map/better_auth/test/account_issuer_migration.test.js`    |     1 | `IHV_AUTH_MIGRATION_TEST_DATABASE_URL`, for an isolated PostgreSQL database |
| `map/better_auth/test/account_schema_runtime.test.js`      |     1 | `IHV_AUTH_MIGRATION_TEST_DATABASE_URL`, for an isolated PostgreSQL database |

[map/README.md](map/README.md) explains how to run the TiTiler tests in the image by hand. A
different skip count means that a host tool is missing or that a test changed.

## Run times

These times are from our Mac on December 19, 2026, at commit `424ec5fdf`:

| Step                                                | Time  |
| --------------------------------------------------- | ----- |
| `make lint`                                         | 40 s  |
| `make build`                                        | 2 s   |
| `make test`                                         | 351 s |
| Main pytest suite, 2 workers                        | 317 s |
| Main pytest suite, 8 workers                        | 129 s |
| Dagster suite, 2 workers                            | 22 s  |
| Slowest test, `test_resource_rules_with_prometheus` | 60 s  |

## Known risks

- No server checks a push. Only the local gate checks our work.
- The 11 tests in [Skipped tests](#skipped-tests) do not run in any gate.
- A test that times out does not fail the gate. See [Rules for a run](#rules-for-a-run).
- `--maxfail=1` shows only the first failure of a run.
