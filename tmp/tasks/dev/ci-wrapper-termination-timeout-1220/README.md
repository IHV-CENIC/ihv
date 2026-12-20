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

## Local checks

- The whole failure logging folder passed 25 of 25 runs with `-W error`, `-n 4`, and
  `PYTHONTRACEMALLOC=25` (`local/loop-summary.txt`).
- `local/term_latency.py` measures the time from SIGTERM to the wrapper's exit, as the test
  does. Without load, both cases took 9 to 27 ms. With 48 busy processes on 12 cores, they took
  23 to 53 ms. So CPU load alone does not explain a 5 s stall.
- Only `[True-23]` timed out in CI, in all three runs. In that case the child runs a Python
  handler and exits. In `[False-143]` the kernel ends the child.
- The CI test job has 4 CPUs and 4 workers. Its image has no `ps`.
- With alerts and persistence off, the failure path of the wrapper starts no helper process.
  After the child exits, the wrapper has only millisecond work left.
- If the child does not end, the wrapper waits its 10 s grace before SIGKILL. That is longer
  than the 5 s limit of the test.

## Changes

1. The forwarding test and the interrupt test close their pipes with `with process:`. A timeout
   no longer fails the next test of the worker.
2. On a timeout, the forwarding test records evidence before it stops the processes. The
   evidence holds the state of the wrapper and of its child, from `/proc` on Linux and `ps` on
   macOS, without command lines. It also holds the stack of each Python thread of both
   processes. Each process registers `faulthandler` for SIGUSR1, which prints the stacks and
   lets the process continue. We did not use SIGABRT, because it can write core files on shared
   NRP nodes.
3. The timeout policy prints up to 4,000 characters of an `ihv_timeout_evidence` user property
   under the check in `Inconclusive timeouts`. The property survives the xdist transport. The
   CI test job keeps no artifacts, so the job log must hold the evidence.

We checked the evidence in `python:3.14.7-slim-trixie`, the base of the CI image. A sample
line: `pid 32 ppid 31 state S wchan hrtimer_nanosleep threads 3 utime 12 stime 0 name python`.

## Next step

Read the evidence of the next CI timeout of this test. The stacks show where the wrapper or the
child waits. Keep the 5 s limit unless the evidence shows a correct but slow path.
