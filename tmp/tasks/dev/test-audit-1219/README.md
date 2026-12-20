# Test suite audit (December 19)

Goal: check that each gate reads all of our code, that a failure fails the gate, and that the
skips are known. Then write [TESTING.md](../../../../TESTING.md) and
[GIT.md](../../../../GIT.md).

## Kickoff

We ran `make lint`, `make build`, and `make test` in a clean worktree at `424ec5fdf`. All three
exited 0.

| Step                         | Result                 | Time  |
| ---------------------------- | ---------------------- | ----- |
| `make lint`                  | passed                 | 40 s  |
| `make build`                 | passed                 | 2 s   |
| Better Auth Node tests       | 9 passed, 2 skipped    | <1 s  |
| Shell tests                  | 3 scripts passed       | <1 s  |
| Main pytest suite, 2 workers | 9162 passed, 9 skipped | 317 s |
| `make test-dagster`          | 291 passed             | 22 s  |
| `make test` in all           | passed                 | 351 s |

The main suite with `-n 8` gave the same 9162 passed and 9 skipped in 129 s on this 12-core Mac
with 32 GiB of memory. We kept the default of 2 workers, because other sessions share the Mac.

## Collection

- pytest collected 947 main files and 39 Dagster files. Git tracks 986 test files under
  `tests/`, so pytest collects each one. The other 36 tracked matches of `*test_*.py` are the
  helpers in `tests/support/`.
- Git tracks 6 Node test files. `npm --prefix map/better_auth test` runs 4.
  `tests/splat/test_review_catalog.py` ran `splat/review/review-catalog.test.mjs`. No gate ran
  `splat/review/comments.test.mjs`. Its 4 tests pass.
- Git tracks 3 shell tests under `tests/`. The `make test` loop ran each one, but the loop exit
  status was the status of the last script. A scratch Makefile with a first script that exits 3
  returned 0.
- The 2 `test_*.py` files under `tmp/tasks/dev/simplify-pass-1212/` are task scripts. pytest
  does not collect `tmp/`.
- The 2 scripts in `splat/scripts/test/` submit GPU Jobs. They are live checks.

## Repairs

- `tests/splat/test_review_catalog.py` moved to `tests/dev/test_node_tests.py`. It now runs
  each tracked `*.test.js`, `*.test.mjs`, or `*.test.cjs` file outside `map/better_auth` under
  `node --test`. It collects both Splat viewer files. With one changed line in
  `comments.test.mjs`, the suite failed.
- `make test` runs `$(TRACKED_LINT_FILES) ':(glob)tests/**/test_*.sh' | xargs -0 -n1 bash`. The
  same scratch case now returns 1. The discovery finds the same 3 scripts.

## Skips

All 11 skips need a resource that no gate gives:

- 7 tests in `tests/map/tiler/test_titiler_alpha.py` need `rio_tiler` and `titiler`. Only the
  pinned image `ghcr.io/developmentseed/titiler:2.2.1` has them, and no gate runs the tests
  there.
- 2 tests in `tests/map/field_capture/persistence/test_revisions_db.py` need
  `FIELD_CAPTURE_TEST_POSTGIS_DSN`. Local PostgreSQL 18 has no PostGIS extension.
- 2 Better Auth tests need `IHV_AUTH_MIGRATION_TEST_DATABASE_URL`.

FFmpeg, jq, a C compiler, rclone, kubectl, and the PostgreSQL 18 tools are on this Mac, so
their tests ran.

## Timeouts

`dev.checks.pytest_timeout_policy` reports a test that ends in a timeout as `inconclusive`.
pytest counts it as skipped, so the run exits 0.
`tests/dev/checks/test_pytest_timeout_policy.py` requires that exit status. The kickoff had no
inconclusive test.

## Follow-up

On December 19 we installed PostGIS 3.7.0 for PostgreSQL 18 with Homebrew. That install also
moved Homebrew `protobuf` from 36.2 to 37.0. The 4 database tests passed by hand against a
temporary server, then in the suite:

- The 2 Field Capture tests use `postgres_socket`. The schema setup creates the PostGIS
  extension.
- `tests/map/better_auth/test_node_suite.py` creates `ihv_auth_migration_control` on the new
  `postgres_tcp` server and runs `npm test` in `map/better_auth`. It requires `ℹ skipped 0`.
  The Better Auth run has 19 tests with its subtests.
- The first wrapper run failed, and its server teardown timed out at 15 s. A smart shutdown
  waits for each open session. The helper now sends SIGINT, a fast shutdown.

We started Docker Desktop (Docker 29.10.2, Linux arm64). The 7 TiTiler cases passed by hand in
the pinned image. The first run took 64 s because Docker pulled the image.

- `tests/map/tiler/titiler_alpha_cases.py` holds the cases, without the skip guard. Pytest does
  not collect it.
- `tests/map/tiler/test_titiler_alpha.py` reads the image from `map/k8s/titiler.yaml` and runs
  the cases with `python -W error -m unittest`. It requires `Ran N tests` and a plain `OK`.
  With each case skipped, the test failed on `OK (skipped=7)`.

## Decisions

On December 19 we chose to make a timeout fail `make test` while it keeps its `TIMEOUT` label,
and to start Docker Desktop at login. The plugin tests now require `TESTS_FAILED` after a
runtime, fixture, or collection timeout, and exit 0 for a run without one. Before the plugin
change, 6 of those tests failed.

Docker Desktop kept its own login entry disabled after we set `AutoStart` in its settings file
and restarted it. We added `/Applications/Docker.app` to the macOS login items instead.
