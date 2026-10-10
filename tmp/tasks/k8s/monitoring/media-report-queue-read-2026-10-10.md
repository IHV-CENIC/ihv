# Media-report queue S3 read qualification

Date: 2026-10-10

The next-successful-read gate is complete. One bounded read of persisted natural sensor ticks
returns 18 completed evaluations after two retained failures. Each completed evaluation reports
`Admitted 0 media report runs from the inventory queue.` No manual sensor evaluation runs.

The latest tick starts at 13:55:48 UTC and finishes at 13:55:52 UTC. The evidence read occurs
at 13:55:59 UTC. The first completed tick in this sample finishes at 13:49:37 UTC. The last
retained failure finishes at 13:48:14 UTC. Both failures retain S3 read timeouts for the same
lock prefix. The timeout cause remains unknown. These completed reads do not prove lasting
transport reliability or historical report recovery. Reopen for current delivery or repeated
read failures.

## Why the natural result proves the read

The deployed workspace loads the Python module from `/workspace` inside the daemon image. The
two runtime source hashes match the checkout. The sensor calls `advance_report_queue` before
returning its admission result. That function calls `store.list()` on every completed path. The
deployed store lists the configured S3 candidate prefix and reads listed candidates. A listing
or candidate-read error propagates before the result returns. The persisted result therefore
proves a successful lock-prefix read. Zero admissions is the captured queue result. It is not a
count of all pending reports.

The daemon Pod has the same UID before and after the read. The two recent report runs in the
100-record sample report success. This bounded sample does not qualify all retained history.
The historical Ceph investigation stays closed by disposition with its original unknown cause.
See the [earlier failure record](ceph-incident-closeout-2026-10-10.md).

## Scope and validation

Owned changes are the tracker paragraph, one changelog bullet, and this record. The native
operations read Pod metadata, workspace configuration, source text, and persisted Dagster
state. They do not invoke the sensor or change reports, locks, cursors, source objects, or
services. No runtime source or manifest changes. No restart or diagnostic loop is needed.

Review is a mechanical evidence-to-status reconciliation. Semantic code review is unnecessary
because no implementation, public interface, authorization, or stored application data changes.
Markdown, formatting, prose, and repository lint are the validation route. The native read and
source checks establish the operational result. The previous full aggregate belongs to the
separate checkpoint repair and is not a new queue test.

Immutable baselines and raw reads start under `/tmp/ihv-media-queue-closeout-20261010/`.
Private evidence is archived under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-media-report-queue-read/`. Each
archived file receives size and SHA-256 verification. Other dirty files and working-on markers
remain outside this closeout.

```json
{
  "daemonPodUID": "6859212b-c4e2-47b4-9614-52864ca4f461",
  "sensorOriginID": "4085ac4402fb1d97d022a74062465a7635fb2227",
  "sensorSelectorID": "9b7a995e9ea3ba5f07335fef132774d7a66891e1",
  "latestCompletedTickID": 502338,
  "latestCompletedStatus": "SKIPPED",
  "completedEvaluations": 18,
  "retainedFailures": 2,
  "admittedRunsPerCompletedEvaluation": 0,
  "runtimeSourceSHA256": {
    "dagster_report_queue.py": "0eb154535785e887d245becb0801f05f9e25b63093280154d72719e1175817e8",
    "s3_operation_lock_stores.py": "7760d099c259891cd1a2123b219cb7ff4312049271dc5e6b692616deaca84ba6"
  },
  "manualSensorEvaluation": false,
  "applicationMutation": false
}
```
