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

## CI timeout of December 21

Pipeline 99106 (commit `8c83b8d4a`, test job 212357,
[excerpt](pipeline-99106-test-excerpt.txt)) failed on the same check, `[True-23]`, at 03:24
UTC. The other 9,315 checks passed. The evidence:

```text
pid 8480 ppid 303 state S wchan hrtimer_nanosleep threads 3 utime 40 stime 3 name python
pid 8558 ppid 8480 state S wchan hrtimer_nanosleep threads 1 utime 4 stime 0 name python
Wrapper stderr:
Current thread 0x000078bb1a504380 [python] (most recent call first):
  File "<string>", line 1 in <module>
```

- Pid 8558 is the child. Its one frame is the `time.sleep(30)` of its `-c` code. After 5 s it
  still sleeps, and it used 40 ms of CPU. Its SIGTERM handler ends it at once, so SIGTERM never
  reached it.
- Pid 8480 is the wrapper. It waits in its poll loop. Its reader threads still ran, because
  they relayed the child's stack. But the wrapper printed no stack for SIGUSR1, although the
  sibling check of the same run shows that it can.
- So the wrapper acted on neither SIGTERM nor SIGUSR1.

### What we ruled out

- No test leaves SIGTERM ignored in a worker. The only `SIG_IGN` of SIGTERM is inside the
  script of a PurpleAir service subprocess.
- The check before it in the file,
  `test_logging_helper_deadline_keeps_failure_status_available`, ends its helper:
  `subprocess.run` kills and reaps the helper at its deadline.
- The wrapper installs its handlers before it starts the child, and the test sends SIGTERM only
  after the child prints `ready`.
- A SIGTERM blocked in the test worker gives a timeout, because the wrapper and the child
  inherit the mask ([evidence_sample.py](local/evidence_sample.py),
  [evidence-sample-blocked.txt](local/evidence-sample-blocked.txt)). But in that case the
  wrapper still prints its stack, and both parameter cases time out. In CI only `[True-23]`
  failed, in all four runs. So a blocked SIGTERM alone does not match.

### More evidence

The evidence now also holds, on Linux:

- for each process, where SIGTERM, SIGINT, and SIGUSR1 stand: pending for the process (shd),
  blocked (blk), ignored (ign), or caught (cgt), from `/proc/<pid>/status`;
- for each thread, its wait channel and its own pending (pnd) and blocked sets;
- the same states again after the SIGUSR1 round, so a wrapper that missed SIGUSR1 shows it as
  pending, or shows that it ended.

A sample with a blocked SIGTERM is 2,549 characters with stacks, under the 4,000-character
limit of the summary. The wrapper file passes 21 of 21 in `python:3.14.7-slim-trixie`
([linux_evidence.sh](local/linux_evidence.sh)) and on our Mac. That harness installs only
pytest, pytest-xdist, and PyYAML, so other files of the folder that need `git` or `boto3` fail
there ([linux-folder-runs.txt](local/linux-folder-runs.txt)).

## Next step

Read the signal sets of the next CI timeout of this test. A wrapper with `TERM=shd,blk` has
SIGTERM behind a mask. A wrapper without `cgt` for SIGTERM never installed its handler. Keep
the 5 s limit unless the evidence shows a correct but slow path.
