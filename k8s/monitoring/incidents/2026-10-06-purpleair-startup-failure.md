# Retained PurpleAir startup failure: October 6, 2026

Historical monitoring recovered the deleted Pod for Job `ihv-purpleair-sync-29853870`. The
recorded failure occurred during container startup on `cph-blade16.humboldt.edu`. The retained
samples show a scheduled, Pending Pod with `ContainerCreating`. No retained sample reports a
running or ready collector. The startup cause remains unknown. Keep the failed Job and the
diagnosis open.

## Original evidence

The Job started at `2026-10-05T20:30:09Z`. Its five-minute deadline produced a `FailureTarget`
condition at `20:35:09Z` and a final `Failed` condition at `20:38:46Z`. The historical Pod was
`ihv-purpleair-sync-29853870-894rr`, UID `6520473b-a5b5-40d1-99b8-3be28dd1cb53`. Monitoring
ties that Pod to the retained Job and the Humboldt node.

The query window was October 5, 20:29 through 20:40 UTC. Returned samples span 20:31 through
20:38:45 UTC. The Pod was scheduled and Pending in each retained sample. Its collector was
waiting with `ContainerCreating`. Running, readiness, and restart metrics remained zero. These
samples establish the recorded startup state. They do not supply a kubelet, runtime,
image-pull, or sandbox error message.

The node was Ready throughout the wider 20:25 through 20:45 UTC query window. It also reported
`CperHardwareErrorFatal`. The current condition records a fatal hardware event from 18:14:07
UTC, before the failed Job. Issue and unschedulable taints appear before admission and then
clear. This correlation does not prove that hardware caused the startup stall.

Current API event queries for the original Job and Pod returned no entries. The documented S3
failure-log prefixes for that Job, Pod, and CronJob contain no objects. The production
collector command does not use the failure-log wrapper. A local evidence search found no older
capture of this Pod.

## Current control

A normally admitted, source-only Job used the same collector image, Secret reference, resource
settings, and security settings on the original node. It added no tolerations and mounted no
claims. Its five-minute deadline matched the original. The only collector argument was
`--dry-run`.

The Pod was created at `2026-10-06T19:40:59Z`. Its collector started at `19:41:04Z` and
completed at `19:41:06Z`. The source read passed. Both sink-write counts were zero. This
control proves current startup and source-read recovery. It does not reproduce or explain the
original failure. The completed probe was archived before normal UID and resource-version
guarded deletion. The retained failed Job has the same UID, spec, and status as its baseline.

## Remaining evidence

A local, read-only watcher captures natural collector Pod states, Job status, events, and
terminal logs for 30 minutes. It started at `2026-10-06T19:47:02Z` and stops at 20:17 UTC, 1:17
PM Pacific. It changes no Kubernetes resource. Known collector credentials are removed from
captured logs. Its state file records progress and its process ID.

Keep the diagnosis open until a recurrence supplies a startup error or the original node logs
become available. Current green probes establish recovery only. Do not change node exclusions,
collector settings, or deadlines based on the hardware correlation.

## Evidence and validation

The adjacent
[evidence summary](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-06-purpleair-startup-failure.json)
records the source queries, original identities, current control, archive lookup, cleanup, and
capture process. Durable evidence is in
`/Users/josephording/Downloads/ihv/tmp/ihv-health-evidence/2026-10-06-purpleair-startup-20261006T194043Z/`.
The evidence includes raw monitoring responses and the runnable recurrence watcher.

Only evidence files and task records changed in this slice. Repository runtime source,
production specs, and the failed Job remain unchanged. The documentation gate is recorded in
the evidence summary. No implementation or operational configuration change requires another
semantic review.
