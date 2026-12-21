# Failure wrapper stderr race of December 21

## Symptom

Push pipeline 99204 for `ea423b845` failed one test on December 21. That commit changed only
`map/TODO.md`.

```text
FAILED tests/k8s/failure_logging/test_wrap_k8s_job_with_logging.py::test_wrap_k8s_job_with_logging_ignores_removed_aliases[job-name] - AssertionError: assert not True
1 failed, 9369 passed in 328.34s (0:05:28)
```

The test asserts `not details_path.exists()`. It found `/tmp/ihv-wrapped-command.APqnjn` after
the wrapper exited. Pipelines 99210 and 99218 passed the same test with no change to the
wrapper or the test.

## Cause

These are lines 53, 54, and 68 of `k8s/failure_logging/wrap_k8s_job_with_logging.sh`:

```bash
command_stderr="$(mktemp "${TMPDIR:-/tmp}/ihv-wrapped-command.XXXXXX")"
trap 'rm -f "${command_stderr}"' EXIT
"${wrapped_command[@]}" 2> >(tee "${command_stderr}" >&2) || exit_code=$?
```

The `tee` runs in a process substitution, and the wrapper never waits for it. If `tee` opens
the file after the EXIT trap runs `rm -f`, `tee` makes the file again. The same race lets the
failure alert read `--details-file` before `tee` writes all of stderr. So an alert can lose the
last stderr lines of the failed command.

## Reproduction

We ran each variant 6,000 times with `xargs -P 32` on the Mac, with GNU bash 5.3.20 and a
private `TMPDIR`. The wrapped command was `bash -c 'exit 5'`.

| Variant                                                                            | Files left  |
| ---------------------------------------------------------------------------------- | ----------- |
| The wrapper pattern                                                                | 17 of 6,000 |
| The pattern with `wait "$!"` after the command                                     | 7 of 6,000  |
| `tee` on file descriptor 3, with its PID saved, then close 3 and wait for that PID | 0 of 6,000  |

An earlier run of 3,000 left 15 files with the wrapper pattern and 1 file with `wait "$!"`. So
`wait "$!"` is not enough. This is the variant that left no file:

```bash
exec 3> >(tee "${command_stderr}" >&2)
tee_pid=$!
"${wrapped_command[@]}" 2>&3 || exit_code=$?
exec 3>&-
wait "${tee_pid}" 2>/dev/null || true
```

## Rollout

The wrapper ships in the failure-runtime image, `k8s/images/Dockerfile.failure-runtime`. The
restart CronJobs run it, such as `ingestion/deploy/dagster/k8s/dagster-restart.yaml` and
`map/k8s/stac-api-restart.yaml`. The mcp CronJobs use the same image.
