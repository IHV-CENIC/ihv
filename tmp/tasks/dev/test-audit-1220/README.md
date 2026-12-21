# Test suite audit (December 20)

Goal: check the gates again after the audit of [December 19](../test-audit-1219/README.md), and
find files that no gate reads.

## Kickoff

We ran the full gate in the main checkout at `3a39cf77a`, with a clean working tree.

| Step                         | Result                             | Time  |
| ---------------------------- | ---------------------------------- | ----- |
| `make lint`                  | passed, with no warnings           | 41 s  |
| `make build`                 | passed, 3108 modules               | 2 s   |
| Shell tests                  | 3 scripts passed                   | <1 s  |
| Main pytest suite, 8 workers | 9288 passed, 0 skipped, 0 warnings | 165 s |
| `make test-dagster`          | 292 passed                         | 19 s  |
| `make test-titiler`          | `Ran 7 tests`, `OK`                | 1 s   |
| `TEST_WORKERS=8 make test`   | passed                             | 201 s |

Python 3.14.8 runs both environments. Node v26.15.0 meets `>=26.7.0`. Docker 29.10.2 ran.

## Scope

- Git tracks 1001 `test_*.py` files under `tests/`, less `tests/support/`: 962 main and 39
  Dagster. The 6 Node test files and the 3 shell tests are in their gates.
- The `ihv-lint-exclude` marks are correct. Three marks are imported trees with `LICENSE` and
  `NOTICE` files. A Job pins the SHA-256 of `copy_regional_s3_reports.sh`. `vision/trials/`
  holds the SAM3 trial evidence that we keep.
- Mypy skips the tests. TESTING.md names that exception.
- No test has an `xfail` mark. No skip guard fired in the full run.

## Gap: the ratio check ran only in the hook

`python -m k8s.dev.check_k8s_resource_ratio` found 4 CPU violations, above the 1.2 limit:

| Manifest line                              | Container  | CPU request to limit | Ratio |
| ------------------------------------------ | ---------- | -------------------- | ----- |
| `vision/k8s/label-studio-postgres.yaml:96` | Postgres   | 500m to 1            | 2.00  |
| `vision/k8s/label-studio.yaml:146`         | app        | 500m to 2            | 4.00  |
| `vision/k8s/label-studio.yaml:184`         | nginx      | 100m to 500m         | 5.00  |
| `vision/k8s/label-studio.yaml:366`         | S3 gateway | 100m to 1            | 10.00 |

Commits `970ddb092` and `a81e19d08` of December 20 added them. The clone has `core.hooksPath`
set, but a commit from a private index with `git commit-tree` does not run the pre-commit hook.
`make lint` and the CI `lint` job did not run the check. So the violations reached `main`.

### Repair

- `make lint` runs `$(K8S_RESOURCE_RATIO_CHECK)` after the lint scope check. It takes 0.08 s.
  `tests/dev/test_makefile_s3_targets.py` failed before the Makefile change and passed after
  it.
- Our decision: raise each CPU request to its limit divided by 1.2, and keep the limits. Live
  use was 1 to 7 millicores of CPU. The requests are now 850m, 1700m, 420m, and 850m.
- `kubectl diff` showed only the 4 requests. We applied both manifests at 04:31 UTC on
  December 21. The `label-studio` and `label-studio-s3-gateway` Deployments rolled out. The
  CloudNativePG cluster reported `Cluster in healthy state` with 1 ready instance. Each Pod
  showed the new request, and `/health` on the Ingress returned 200.

## Other findings

- `make lint` runs `node --check` on tracked `*.js` files only. The 8 tracked `*.mjs` and
  `*.cjs` files pass `node --check` by hand.
- ShellCheck reads `*.sh` and `.envrc` files only. `.githooks/pre-commit` passes ShellCheck by
  hand.
- The CI `test` job took 7.4, 11.0, 20.0, 11.0, 10.6, and 23.0 minutes in pipelines 99093 to
  99110, of its 30-minute limit. Pipeline 99110 used 23.0 minutes.
