# CVAT investigation closeout

Two historical investigations leave the active backlog. This closes their investigation scope.
It does not claim an engine repair or a known outage cause. The user requests bounded closure
of recovered or non-blocking investigations and continued migration work.

## Response-length trace

Both retained isolated recovery runs contain `Response content shorter than Content-Length`.
The traces follow a dataset download and precede authentication-rule HTTP 304 entries. Neither
trace identifies the failing response. The error repeats across fixtures, so this closeout does
not call it a confirmed transient outage or prove conditional-response correctness.

Fresh retained-file checks verify both complete 3,729,364-byte export ZIPs against their saved
hashes. ZIP integrity, the expected rectangle, the original image hash, and complete image
decode pass. Both export statuses are finished. Both annotation-write receipts record
successful readback. The East fixture retains 414 distinct frame receipts across nine tasks.
This check reads those receipts without repeating live frame downloads. The earlier application
records retain authentication, task, annotation, and recovery acceptance.

Archive further speculative reproduction. Preserve the two traces and the accepted recovery
records. Reopen for a failed authentication, task, frame, or export request associated with the
response-length error. Reopen if the error affects current production availability. A future
backend update must still pass its normal application acceptance. No header, middleware, proxy,
authentication, or backend setting changes here.

## Historical worker liveness

The September record reports a 9.413-second annotation-worker probe against a ten-second limit.
The current seven worker Pods use 60-second liveness limits. A fresh annotation-worker probe
returns zero in 8.703 seconds, including local API transport time. Its original Pod UID matches
before execution. This is one current probe, not a causal or sustained-load test.

All seven current workers are ready. Their restart counts are 1, 0, 0, 0, 2, 1, and 3 for
annotation, chunks, consensus, export, quality reports, utilities, and webhooks. The latest
retained termination on each restarted worker reports exit zero and `Completed`. That status
does not establish why the container stopped. The current retained event window contains no
worker warning. Event retention does not cover the full historical interval.

Close the stale ten-second-limit investigation. Preserve current limits and historical
evidence. Reopen for new worker probe timeouts or restart increases associated with probe
failures. Capture one failed probe, its Pod identity, current command and limit, and task
impact before changing limits. No rollout, restart, queue change, or probe-limit change occurs
here.

## Validation and remaining work

The first retained-export check uses system Python and stops because Pillow is unavailable. The
repository interpreter passes the complete check. No dependency is installed. Scoped
formatting, Markdown, prose, and diff checks pass. Repository lint exits zero. Both independent
review axes find no blockers. Runtime code is unchanged, so no new code test is needed.

CVAT regional copies, recurring capture, and production promotion remain separate migration
gates. The active East report-copy Job continues without restart.

The original traces and exports remain in the private October 9 application and cloud recovery
archives. Closeout evidence is retained in
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-cvat-investigations-closeout`.
