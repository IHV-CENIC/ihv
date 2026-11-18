# Public alert count audit, November 17, 2026

The public Prometheus endpoint returns different alert results for the same timestamp. A low
firing count does not establish recovery. Keep the Pacific scratch recovery hold and all
remaining Job evidence.

## Findings

At 05:15:28 UTC, the scoped query returned 60 firing series. These included one scratch
attachment critical alert, 57 failed-Job warnings and two CPU information alerts. Three later
queries at that exact timestamp returned the same result.

At 05:26:00 UTC, eight identical queries for pending or firing scratch and failed-Job alerts
returned two result sets. Four responses contained 50 pending series. Four contained none. The
comparison fails its equality assertion. Separate runtime queries identify both
`prometheus-k8s-0` and `prometheus-k8s-1` behind the public endpoint. Rule queries also differ.
This proves inconsistent public reads. It does not identify which replica owns each response or
establish either replica as authoritative.

The main kube-state-metrics scrape reports zero at 05:18:00 and 05:18:30 UTC. The exporter
self-scrape remains up. A retained failed-Job condition disappears during the same interval and
returns at 05:19:00. The affected rule timers restart near 05:19:23. Both rules have an
unchanged 900-second pending period. This gap explains a timer reset. It does not explain every
difference between the two public views.

The scratch condition remains pending in captured rule responses. Two audit reads match its
claim UID, full specification and Bound state. No fresh filesystem inspection passes. Keep its
data and recovery hold. An absent firing series cannot qualify its mount or detach state.

## New native failures

The Splat workspace reader retains UID `0cd4948b-f0df-471a-bf8b-3bd5f1f62e6a`. It now has a
native `DeadlineExceeded` failure at 05:08:31 UTC. The observed deadline is 197,920 seconds.
The earlier 04:33 UTC preservation check recorded it active. This audit changes no Job, Pod or
deadline. Preserve its failed Pod, claim and unpublished checkpoints for owner review. Its
earlier completion warning does not describe its current native state.

The 05:03 UTC bridge Job fails after a Kubernetes alert-state GET returns HTTP 429. The normal
05:26 and 05:27 UTC bridge Jobs later succeed. No manual notification is sent. This proves
scheduled recovery for those runs, not protection against future throttling. Queue bounded read
retries separately. Preserve notification transition state and mutation semantics.

## Limits and next step

Kubernetes permits the monitoring Service read but denies monitoring Pod and EndpointSlice
reads. The public observations do not qualify a backend selection or global routing change.
Keep a separate task to qualify both replicas and the main scrape endpoint with the monitoring
owner. Do not change shared routing or declare the scratch failure repaired from this audit.

The audit changes only this report and project records. Application code and runtime settings
remain unchanged. Reuse the passing full gate for the unchanged source. Check this report's
format, links and facts against the retained evidence.

Evidence:
[fixed-time comparison](../../../tmp/tasks/k8s/alert-feed-consistency-2026-11-16/fixed-pending-results.json),
[replica observations](../../../tmp/tasks/k8s/alert-feed-consistency-2026-11-16/backend-results.json),
[scrape history](../../../tmp/tasks/k8s/alert-feed-consistency-2026-11-16/exporter-up-range.json)
and
[claim preservation](../../../tmp/tasks/k8s/alert-feed-consistency-2026-11-16/scratch-preservation.json).
