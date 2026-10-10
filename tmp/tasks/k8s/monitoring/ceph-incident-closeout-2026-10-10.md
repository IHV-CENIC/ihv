# September 14 Ceph incident closeout

Date: 2026-10-10

## Disposition

Close the historical investigation by disposition. The daemon OOM is confirmed. Its memory
growth cause remains unknown. The two dead-man Job creation gaps remain confirmed, with their
controller cause unknown. Later recovery does not explain either failure. Keep the original
[incident record](../../../../k8s/monitoring/incidents/2026-09-14-alert-investigation.md)
unchanged. Do not continue node, CSI, or controller forensics without useful new evidence.

The user's backlog instruction permits this bounded closeout. It does not waive data recovery,
backup qualification, or unavailable-writer isolation. Those tasks remain separate.

## Current application and backup evidence

The current Dagster daemon Deployment has UID `a5fe0a72-7de6-4fe5-b1d0-cbfa520ba862`. Its
available replica uses Pod `map-dagster-daemon-7d98c897fb-zgrnd`, UID
`6859212b-c4e2-47b4-9614-52864ca4f461`. The persisted read at 12:15:15 UTC returns all seven
daemon heartbeats. Their ages range from 2.9 to 21.2 seconds. The three latest run records
report `SUCCESS`. This proves current heartbeat and database reads. It does not prove that the
old September 14 pending run resumed.

The same read returns two sensor errors. The clean-heartbeat assertion fails with exit 1. A
separate bounded read identifies `media_report_queue_sensor` and S3 read timeouts while listing
`IHV_UPLOAD/_coordination/media-inventory.lock.d/`. A later cause read retains three errors for
that endpoint. No queue cursor, lock, report, or source object changes. Keep a separate bounded
operational gate for the next successful sensor lock-prefix read. Do not infer a node cause
from these errors.

The archive dead-man CronJob has UID `99ac6dfe-65a1-4230-a592-709e6f28df8c`. At 12:14 UTC it
records a recent success and an unsuspended minute schedule. Its persisted alert state reports
a 37.1-second heartbeat age, within the 180-second limit. Job
`ihv-chirpstack-archive-deadman-29860574`, UID `44ba924d-bf93-496a-9028-b7c9d4d50b72`,
completes at 12:14:06 UTC. The retained 12:00 failure reports a fresh Mac heartbeat with failed
check `archive-backup-heartbeat`. This differs from the historical Job creation gap. Cause
remains unknown. The selected 12:14 Job is missing at its later log read. The CronJob retains
one successful Job. This is consistent with normal retention, but does not prove who removed
it. Keep that NotFound result.

The
[Central metadata qualification](../../storage/influx-central-metadata-recovery-2026-10-10.md)
provides real filesystem access, a new snapshot, an independent watchdog read, and isolated
metadata startup on the original claim. All three resumed schedules also complete naturally.
All 192 historical metadata snapshots remain outside normal retention with unchanged file
hashes and attributes. The separate staged full backup passes all 92-file readback checks. Its
full-data restore and query parity gate remains open. Keep the daily full schedule suspended.

## Preserved limits and remaining work

The current account lacks node and Central backend inspection permissions. Administrator access
remains optional evidence, not a prerequisite for tenant operation. No live resource is
patched, restarted, or deleted for this closeout. Keep original claims and the earlier failed
graceful-restart evidence. Do not force detach or treat a healthy Pod as storage proof.

Retained Central Dagster history reconciliation, full-backup qualification, and unavailable
writer isolation remain tracked separately in TODO. Current S3 queue errors receive their own
bounded recovery gate. Reopen the historical investigation only for useful new cause evidence.
Reopen application recovery for current delivery, freshness, or integrity failures.

## Validation and evidence

Owned files: TODO, changelog, and this dated record. The historical incident, runtime sources,
manifests, resources, and other actors' changes remain unchanged. Immutable baselines record
pre-existing dirty and staged work. Markdown, formatting, prose, and repository lint pass.
Final review and archive receipts appear below. The failed clean-heartbeat assertion remains
preserved as current failure evidence.

Scratch baseline: `/tmp/ihv-ceph-closeout-20261010/`. Current read receipts are under
`/tmp/ihv-influx-central-full-20261010/current-*`. The durable archive receipt below records
final publication and independent hash verification.

```json
{
  "historicalTask": "closed by disposition; cause unknown",
  "reviewAxes": {
    "Standards": "clear after wording correction",
    "Intent": "clear"
  },
  "repositoryLintExitCode": 0,
  "markdownIssues": 0,
  "formattingExitCode": 0,
  "durableEvidence": {
    "archive": "/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-ceph-closeout-and-full-attempt1",
    "fileCount": 158,
    "byteTotal": 3213079,
    "inventorySHA256": "fbfc018470eaeda436260d487a591ca01ada578f3d4662f4a1c7f857c8ab5598",
    "allHashesVerifiedAfterPublication": true
  },
  "currentSensorErrors": "retained; separate bounded S3 queue recovery task remains open"
}
```
