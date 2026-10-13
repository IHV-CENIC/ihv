# Stack access, Coder shutdown, and East artifact recovery

The user requested three changes on October 13: repair public dashboard 404 responses, classify
Coder as intentionally off, and recover the stale East Dagster artifact backup. The user then
authorized stopping all Coder-only workloads, including PostgreSQL.

## Dashboard result

All three HTTPS dashboard links return 200 with no `Accept` header, with `*/*`, and with
`text/html`. Explicit `application/json` requests retain their 404 response. Missing JavaScript
files return 404, and unauthenticated API requests return 401.

The original headerless probe reproduced the 404 responses. Controls with browser headers
returned 200. The web UI requires an `Accept` header for its SPA history fallback. The gateway
now supplies `*/*` only for UI requests that omit the header. API forwarding remains unchanged.
The candidate passed native NGINX syntax checking and a two-replica gateway rollout.

PublicId-only authentication returns the public customer scope and all three dashboard
configurations. Browser checks render populated PurpleAir, Block Growing Degree Days, and
Growing Degree Days charts. Dashboard IDs, configurations, and permissions remain unchanged.
The access guide now uses the verified HTTPS links.

## Coder result

The Coder application was already absent. No project alert was firing for that endpoint. Its
HTTP 503 is expected while Coder is intentionally off.

The PostgreSQL owner now requests zero instances, and its StatefulSet requests zero replicas.
No Pods remain in the Coder namespace. All three original PostgreSQL claims retain their UIDs,
volume bindings, and Bound state. The stop script now changes the operator's desired state,
waits for shutdown, and checks claim preservation. The deploy command still starts three
instances when the user requests Coder.

## East backup diagnosis and recovery gate

The failed October 13 Job left a 96,984-file receipt without publishing success. Its Pod and
original error log are no longer available. A destination check against that fixed receipt
found a mismatch in `map-ingestion-west/reports/reviewed-capture-coverage.json`.

The destination hash is `60192eb42ce4072cd6aa2cd206780fa9`. The source hash matches the
receipt: `bc9e5fc995e1c372f8f03d5a85ac8218`. The source changed at 04:20 UTC, after the
destination copy at 04:18 UTC. This establishes a copy/receipt race for that report. It does
not recover the original Job's exact terminal error.

The daily copy now reconciles its fixed file list after receipt creation, before destination
verification. A separate version directory retains the second copy's superseded files. A
further source change still fails verification and cannot publish success. Native tests with
the production image reproduce the original failure and verify the candidate's recovery. Local
tests also verify that a later change leaves success unpublished.

Full verification found 96,983 matching paths and exactly that one report mismatch. The
recovery Job preserved the old destination version, copied the matching source file, and
published the unchanged 96,984-file receipt. An independent readback verified the published
receipt, repaired file, retained old version, and original incoming receipt.

The CronJob controller records success at `2026-10-13T17:36:26Z` (10:36 PDT). Both
`IHVCronJobLastSuccessStale` and `IHVCronJobRunFailed` are inactive. No freshness threshold or
status field was patched. Six owned probe Jobs were removed with UID and resourceVersion
preconditions. The successful CronJob-owned publication remains retained.

## Validation and preserved state

The focused manifest, Coder, and backup tests pass: 60 checks across the two focused runs.
Native routing controls, publicId-only reads, browser rendering, Coder shutdown, claim
preservation, and the native report-race controls pass. `make lint build test` passes. Python
results are 5,356 passed and 38 skipped. The same 38 optional tests were skipped in the initial
gate. All changed-behavior tests ran. JavaScript and shell checks also pass.

Standards review found zero issues. Intent review required completed recovery, final
validation, and monitoring configuration evidence. Those requirements now have native success,
readback, alert, configuration, and gate evidence. The next natural daily backup still needs
its normal operational qualification after the deployed copy change.

Existing Flux qualification and CVAT node-review changes remain outside this slice. No commit
or staging operation was requested. Backup source and destination claims, old receipts,
retained versions, and unrelated services remain preserved.

Evidence resides in
`/Users/josephording/Downloads/ihv-health-evidence/stack-repair-20261013165902/`. The final
summary belongs in [evidence/result.json](evidence/result.json).
