# Notebook timeout timing investigation

The original full-gate timeout remains open. No notebook source, test deadline, or output
assertion changed. The pipeline source remains frozen. This investigation uses the existing
synthetic CSV fixture and separate temporary output folders.

Two restricted-access runs reach the unchanged 60-second deadline. Both stop before the first
import cell completes and report Matplotlib font-cache construction. The original October 16
gate had already produced analysis output and reported no stderr. These restricted failures do
not establish the cause of that original failure.

The unchanged normal-access control passes with a 15.73-second test call. A normal-access run
with cell markers passes in 16.90 seconds. Imports take 2.38 seconds, preprocessing takes 2.28
seconds, and the main chart cell takes 6.37 seconds. The whole subprocess uses 16.89 seconds of
wall time and 8.67 seconds of parent-process CPU time. Worker CPU time is separate. Two more
normal-access runs through the scratch harness also pass in 21.75 and 21.60 seconds. Passing
controls do not prove repair.

## Retained probe

The scratch tools are outside the repository in `/private/tmp/ihv-notebook-diagnostics/`. Their
retained review patch can reconstruct them. They add markers to a disposable generated script.
They preserve the code-cell order, original 60-second deadline, and result assertions. The
outer runner stops after 90 seconds and cleans up only its own process group. Each run retains
a new log, timing record, and synthetic-fixture directory. The cleanup control starts a leader
that exits before its child. The child ignores SIGTERM. The old cleanup leaves that child
running. The corrected cleanup sends SIGKILL after its grace period and stops the child. See
the [control](evidence/process-group-cleanup-red-green.json).

Run from the repository root with the same normal access as the aggregate gate:

```sh
.venv/bin/python /private/tmp/ihv-notebook-diagnostics/run_probe.py \
  --root "$PWD" \
  --evidence "$PWD/tmp/tasks/sensors/notebook-execution-timeout-2026-10-17/evidence"
```

The source hashes, restricted failures, normal controls, and cell timings are in `evidence/`.
The existing persistent helper overlay is absent. The configured Hub helper root is this
checkout. No temporary marker enters the maintained notebook or runtime modules.

The actual gate also passes the notebook cases. Its one-second OS sampling attempt returns
metadata and binary images without a call graph. That artifact provides no stage evidence. The
monitor stops after the notebook tests finish. The cell-timing probe provides the usable
measurements. Both review axes accept the corrected scratch tools with no blockers. See the
[review record](evidence/review-v2.json).

## Remaining work

Capture a normal-access timeout with stage timings before proposing a repair. Keep the existing
deadline and assertions. The current measurements provide a baseline and a reproducible capture
command. They do not establish a repeatable trigger for the original failure.
