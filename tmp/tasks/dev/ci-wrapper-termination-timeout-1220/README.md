# CI timeout of the failure wrapper termination test

December 20, 2026. Found during the push checks of the code analysis layer 2 commits.

## Symptom

The `test` job of the NRP push pipeline failed three times on December 20, on commits that do
not touch `k8s/failure_logging/`:

| Pipeline | Commit      | Test job |
| -------- | ----------- | -------- |
| 99044    | `7bbe2acf2` | 212224   |
| 99071    | `ea568b3bc` | 212272   |
| 99073    | `e8e93096d` | 212277   |

Each run has the same two results:

- Inconclusive timeout: `test_wrapper_forwards_termination_to_its_original_child[True-23]`,
  `subprocess.TimeoutExpired`, limit 5 s. Our timeout policy fails the run for it.
- Failure: `test_wrapper_does_not_wait_for_a_child_that_left_the_process_group`, with two
  `ResourceWarning: unclosed file <_io.TextIOWrapper ...>` warnings at its `gc.collect()` on
  line 414.

`pipeline-99073-test-excerpt.txt` holds the matching lines of job 212277.

## Cause, as far as we know

1. On the CI runner, the wrapper does not end within 5 s after the test sends SIGTERM to it.
   The test then kills the wrapper in its `finally` block. In the same run, the slowest test
   took 318 s, so the runner was under load.
2. That `finally` block kills and waits, but it does not close the stdout and stderr pipes of
   its own `Popen`. The next test of the file calls `gc.collect()` under `-W error`, and the
   two unclosed text pipes fail that test.

So the hard failure is a side effect of the timeout. The second test is not at fault.

## Checks

- The whole file passes 5 of 5 times on our Mac with `-W error`, in 13.4 to 13.5 s.
- No commit changed `k8s/failure_logging/` or its tests after December 18.

## Next steps

1. Close the `Popen` pipes in the forwarding test, for example with `with process:`, so a
   timeout stays in its own test.
2. Find why the wrapper takes more than 5 s to end after SIGTERM on a loaded runner. Keep the 5
   s limit unless the cause shows that the wrapper is correct and slow for a known reason.
