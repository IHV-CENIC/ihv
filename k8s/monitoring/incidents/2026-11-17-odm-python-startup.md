# Direct-ODM Python startup fault: November 17, 2026

The 19:02 UTC resubmitter fails before its task script starts. Python reports that
`/usr/local/lib/libpython3.14.so.1.0` is too short on `k8s-haosu-06.sdsc.optiputer.net`. A
separate startup check reproduces the same error with the same immutable image and pull policy.
That check has no data mounts or credentials. This identifies a node-specific startup failure.
It does not establish the underlying cache or filesystem cause.

The same startup check passes in West on `k8s-chase-ci-07.calit2.optiputer.net`. Python reports
version 3.14.7 and a 5,643,056-byte library. The normal 19:12 UTC resubmitter also succeeds on
that control node. The first unrestricted control waits for startup outside West. Its evidence
remains separate from the successful West control.

## Scoped placement repair

The `direct-odm-resubmitter` registry profile excludes only the failed node. It applies to
`ihv-cenic/map-direct-odm-big-sets-20261027-r2`. The maintained manifest preserves the current
CronJob specification and immutable task ConfigMap reference. Only required hostname affinity
changes. The existing ten-minute schedule, West selector, image, pull policy, resources,
read-only claim mount, token setting, task command and 120-second deadline stay unchanged.

The registry review is due November 24. Release requires the original image to start and the
original bounded workload to complete on the node. A generic Ready condition is insufficient.
Node administration remains outside this repair. No image cache or original workload is
deleted.

The live weekly-review ConfigMap has prior differences from repository data. Preserve those
entries while adding the new profile, node record and render target. Keep the existing November
18 Central deadline and November 22 GPU deadline.

## Evidence and qualification

The native evidence is under `tmp/tasks/k8s/odm-python-loader-2026-11-17/`. The task remains
open until source checks, independent review, guarded live readback and a normal scheduled run
pass. Scientific outputs and full reconstruction remain unqualified.
