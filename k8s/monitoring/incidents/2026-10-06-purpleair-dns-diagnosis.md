# PurpleAir DNS diagnosis: October 6, 2026

The reported DNS symptom recurred on a second West node. A DNS check on Fiona returned
`socket.gaierror` with `EAI_AGAIN` (`-3`) while resolving `api.purpleair.com`. Later source
requests passed on Fiona and Fullerton. These results establish an intermittent DNS symptom,
not its resolver, upstream, or node cause. Node exclusions and production settings remain
unchanged. The Chase02 comparison remains open because normal admission is blocked.

## Preserved failure

The original Job `ihv-purpleair-sync-29854340` started at October 6 04:20:10 UTC. Its Chase02
Pod exited one and logged `urlopen error [Errno -3] Try again` at 04:20:20 UTC. A retry on
Fullerton exited zero, and the Job completed at 04:20:38 UTC. Both attempts used collector
digest `7665abc10268a2748db70944e1790dcce925cf6fe8c5c597eb68b7da19c5f71d`.

The original log and Job and Pod identities were copied from the durable placement checkpoint.
The original objects are no longer retained by ordinary CronJob history. The historical log
does not retain the queried hostname or DNS response. Python documents address-resolution
errors as [socket.gaierror](https://docs.python.org/3/library/socket.html#socket.gaierror),
with numeric values that map to its `EAI_*` constants.

## Current admission and controls

Chase02 reports Ready but has a remediation `NoSchedule` taint and an out-of-service
`NoExecute` taint. Their recorded times are 07:51:25 and 07:54:26 UTC, after the original
failure. A normal probe reached its 90-second deadline without a container start. These taints
block the current comparison. Their later timestamps do not establish the original DNS cause.

Fullerton first lacked CPU capacity. Its initial probe started later and reached its 300-second
Job deadline before completing the long matrix. A separate source request passed inside that
Pod. The corrected source-first matrix then completed on Fullerton in 45 seconds. It passed 30
DNS checks and four source requests, each returning 25 fields.

The normally scheduled Fiona control completed 220 DNS checks and four source requests. One
API-hostname check returned `EAI_AGAIN`. It took 6.01 seconds, including child startup. The
probe exited one to retain the failure. All four source requests later returned 25 fields. The
failure row omitted its host, but the ordered matrix and adjacent rows identify the
API-hostname check.

A smaller loop then completed 300 DNS checks on each node. Each loop tested the API hostname,
its absolute form, and the Kubernetes service name 100 times. All checks passed. Each node also
returned 12 direct UDP DNS responses with response code zero. No second error occurred for
response correlation. These samples do not identify or eliminate a root cause.

All probes used the deployed collector digest, UID 65532, and the 1 CPU and 2 GiB resource
floor. They retained normal scheduling and DNS rules, with no added tolerations or PVC mounts.
Source probes used the existing Secret and made no sink writes. An injected `EAI_AGAIN` control
verified that the deployed source path reports the same error class. Injection is separate from
the live Fiona recurrence.

## Remaining diagnosis

The tested possibilities were a shared resolver fault, an external DNS fault, and DNS search
path failures. The later green loops do not distinguish them. Keep Chase02 eligible only under
ordinary cluster controls. Do not add tolerations or remove remediation taints for this test.

Repeat the bounded source-first matrix on Chase02 after normal admission returns. Repeat the
Fullerton control during the same window. Retain error hostname, timing, and DNS responses.
Require causal evidence before changing node exclusions or DNS settings.

The bounded Chase02 candidate is prepared but unapplied. The original diagnosis task remains in
progress. Six terminal diagnostic Jobs received normal deletion with UID and resource-version
preconditions after evidence capture. Production collector settings and file pauses remain
unchanged.

## Retained earlier failure

Job `ihv-purpleair-sync-29853870` remains failed with `DeadlineExceeded` from October 5 20:30
UTC. Its Pod is no longer retained, so this checkpoint cannot assign a cause. Preserve the
failed Job and locate earlier evidence or capture a new failure before cleanup. A separate TODO
records this work. Later successful Jobs establish recovery, not the earlier cause.

Private definitions, original failure, admission events, control logs, DNS results, and cleanup
are in:

`/Users/josephording/Downloads/ihv/tmp/ihv-health-evidence/2026-10-06-purpleair-dns-20261006T172629Z/`.

See the
[structured results](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-06-purpleair-dns-diagnosis.json).
