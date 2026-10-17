# Full image-matrix verification

The full matrix remains open. Pipeline 89473 publishes source commit `596728bc` on main. Both
remotes contain that commit. The unfiltered matrix has 26 jobs on the scoped project runner.
Application images stay at their current versions.

Pipeline 89463 retains the healthy GPU upload that reached the old attempt limit. Its canceled
native Job is terminal with the original UID. Pipeline 89469 retains two inventory failures and
one successful CVAT publication. Its 23 remaining jobs were canceled after the replacement was
concrete. Its original CVAT Job remains Complete with no active owned Pods. See the
[budget](../mcp-publish-budget-2026-10-17/README.md) and
[inventory](../ci-inventory-timeout-2026-10-17/README.md) records.

Require successful jobs and immutable image receipts for all 26 images at the intended source
commit. Published receipts must match native Job UIDs and Complete status. No active owned Pods
can remain. Reused images must have no deterministic native Job for that CI job. Retain failure
history and compare application workload identities with the recorded baseline.

The feature branch also contains the separate Splat refactor. Its changed build recipes are
outside this main-source publication claim. The broader refactor and its native qualification
remain open. Source hashes retain the two reviewed parent changes through their integration.
