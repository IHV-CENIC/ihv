# Full image-matrix verification

The full matrix remains open. Pipeline 89475 publishes source commit `b30ce520` on main. Both
remotes contain that commit. The unfiltered matrix has 26 jobs on the scoped project runner.
Application images stay at their current versions.

Pipeline 89463 retains the healthy GPU upload that reached the old attempt limit. Its canceled
native Job is terminal with the original UID. Pipeline 89469 retains two inventory failures and
one successful CVAT publication. Its 23 remaining jobs were canceled after the replacement was
concrete. Its original CVAT Job remains Complete with no active owned Pods. See the
[budget](../mcp-publish-budget-2026-10-17/README.md) and
[inventory](../ci-inventory-timeout-2026-10-17/README.md) records.

Pipeline 89473 retains fourteen successful receipts and three failures. STT fails on an
incompatible dependency graph. Alert Audit Backup fails on an unavailable package revision.
Reviewed fixes are on main. Collectors publishes successfully, then its manifest read times
out. A later successful read does not establish a repair. Original receipts and native failure
history remain unchanged.

Only the eight old queued jobs were canceled after all 26 replacement jobs existed. Those
queued jobs had no native Jobs. The healthy GPU job `187066` retains its original native UID
while it uploads. The replacement waits behind that job. At 20:32 UTC, all 77 baseline
controller UIDs and specifications remain unchanged. Retain this partial proof under
`evidence/89475-kickoff/`. It does not qualify the full matrix.

Require successful jobs and immutable image receipts for all 26 images at the intended source
commit. Published receipts must match native Job UIDs and Complete status. No active owned Pods
can remain. Reused images must have no deterministic native Job for that CI job. Retain failure
history and compare application workload identities with the recorded baseline.

The feature branch also contains the separate Splat refactor. Its changed build recipes are
outside this main-source publication claim. The broader refactor and its native qualification
remain open. Source hashes retain the two reviewed parent changes through their integration.
