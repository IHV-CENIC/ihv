# Tenant cleanup and scheduled Job recovery: October 5, 2026

Remove four recovered monitoring failures and recover the East alert-audit backup. Review all
28 overdue node exclusions and verify the deployed checker with zero due records. Preserve
every existing exclusion and retain the Pacific file pause and database fences.

## Recovered failure cleanup

The following four Jobs had newer successful runs from their owning CronJobs. None had active
or terminating execution. Definitions and available failure evidence were saved before guarded
deletion.

- `ihv-chirpstack-archive-backup-deadman-29853311`.
- `ihv-chirpstack-archive-backup-deadman-29853329`.
- `ihv-prometheus-alert-email-29853187`.
- `ihv-prometheus-alert-email-29853635`.

Readback confirms all four absent. Later successes establish recovery, not the cause of each
earlier failure. No email or Slack notification test was sent.

## East audit-backup recovery

The 10:31 Pacific backup failed to connect to the West audit database from
`nrp-fiona-001.sdmz.amnh.org`. A minimal verified-TLS SQL probe reproduced the timeout at 11:25
Pacific. The same node also failed SQL through the database's direct Pod address. TCP
connection probes passed through both addresses. These results narrow the failure beyond
initial TCP reachability without identifying its network cause.

The same image and credentials completed read-only SQL on `k8s-gen4-02.ampath.net`. An owned
full backup retry then completed at 11:28:56 Pacific. Its receipt reports a private,
21,896-byte encrypted archive with verified remote bytes and SHA-256. This is backup
publication proof. No restore or decryption test ran.

The new `audit-backup-east` profile excludes only the failing node from the East schedule. A
guarded live patch changed only its required hostname affinity. The next natural Job,
`ihv-alert-audit-backup-east-29853751`, completed at 11:31:14 Pacific on `sidco-ps.sox.net`.
Its separate encrypted archive also passed remote verification. The original failed Job was
archived and removed after the full retry succeeded.

West and Central backup templates, regional constraints, credentials, resources, schedules,
retention, and database ownership stay unchanged. Review the scoped exclusion by October 12.

## Node-review decisions

All 28 overdue nodes received bounded read-only probes with normal hostname scheduling. The
probes used maintained runtime images and relevant resource requests. They had no production
PVCs or Kubernetes API tokens. Monitoring probes used only the existing heartbeat token
reference. They did not send alerts or write monitor state.

Twenty-one probes passed. Six reached the 180-second deadline because their target nodes lacked
requested CPU or memory. One Dagster dependency probe timed out during image startup. The
[per-node record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-05-tenant-node-review.json)
preserves prior reasons and results.

Retain all existing profile memberships. Startup, heartbeat reads, version reads, and a GraphQL
query do not qualify full builds, active Dagster steps, storage recovery, or email delivery.
Set October 12 as the next review date for these bounded retain decisions.

The scoped ConfigMap patch changed the 28 reviewed records and added the East backup profile,
node record, and render target. It preserved the deployed script and unrelated registry drift.
The API rejected a whole-data test because of JSON string escaping. Equivalent escaped string
tests passed before the guarded patch. An initial checker retry retained the old payload and
failed with 28 due records. Its evidence was saved before cleanup.

Job `ihv-cluster-node-review-retry2-20261005` ran the native mounted checker and completed at
11:36 Pacific. It printed an empty due list and exited zero. The CronJob recorded the
successful retry. Both the original weekly failure and the stale-payload retry were removed.
The next natural weekly run remains future proof.

## Preservation and evidence

Readback verifies all 109 PVC names and UIDs unchanged. Every Deployment and StatefulSet
specification is unchanged. Only the intended East backup CronJob affinity differs. All 32
disposable diagnostic or backup-retry Jobs and their Pods are absent after cleanup. The
successful node-review Job remains as normal controller history.

No terminating production Pod remains in either audited namespace at the final inventory. The
last sorter Pod cleared during this work without an action from this cleanup. Kubernetes object
removal alone does not establish old process or mount shutdown. Pacific filesystem recovery and
database isolation remain separate work.

At 11:46 Pacific, no failed-Job or failed-CronJob alert fires. All 43 orphaned attachment
alerts still fire, including 37 for `ihv-data-cephfs`. ThingsBoard replica `-4` has a startup
connection to its primary. Streaming and catch-up remain unqualified.

Private definitions, logs, events, action journals, scripts, backup receipts, and preservation
checks are in:

`/Users/josephording/Downloads/ihv/tmp/ihv-health-evidence/2026-10-05-tenant-cleanup-20261005T182407Z/`.

Focused registry and backup validation passed 44 tests. The aggregate lint, build, and test
gate passed. Markdown, registry generation, and preservation checks also passed.
