# Native review-build inventory budget

The correction passes 75 focused checks and both independent reviews. The full gate passes with
5,422 tests and 148 Dagster tests. Eight tests retain their existing skip conditions.
Formatting, lint, types, and builds pass. The complete image pipeline remains open. No
application image is deployed.

Pipeline 89469 has two failures before native Job creation. Jobs 187026 and 187032 reach the
same twenty-second subprocess limit while reading the namespace Job inventory. The response
contains about 23 MB for 723 to 724 Jobs. Local reads take six to eight seconds. The live CI
Pod reproduces the timeout. A second original-budget read completes near that limit.

The leading cause is insufficient time for a healthy complete inventory. Request failure and
authorization failure were the alternatives. With only the total subprocess budget changed to
sixty seconds, the same live command completes in 22.092 seconds. It retains the fifteen-second
request bound. The successful response has no timeout or authorization error. This qualifies
the inventory budget, not general API performance.

The private transport accepts a total budget with its existing twenty-second default. Only the
two pre-build namespace inventories select sixty seconds. The full Job and Pod inventories
remain in use. Incomplete inventories still block publication. Reconciliation reads, log
capture, UID-guarded patches, and the sixty-second cleanup deadline retain their existing
bounds. Native build resources, placement, serialization, and permissions are unchanged.

The scaled control runs the real idle-check and subprocess owners with a strict fake Kubernetes
command. A quick response passes before the change. A healthy response takes thirty logical
seconds and exceeds the old budget. One logical second takes 0.1 wall seconds. The old source
has three failures and two passes. The corrected source passes the controls. Separate controls
cover both inventory budgets, expiry before builder launch, and unchanged cancellation budgets.
No scaled control makes a cluster request.

Retain the original CI failures and both native timing controls. Require successful publication
receipts for all 26 images before closing the pipeline follow-up.
