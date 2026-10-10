# Central Influx metadata recovery

## Result and scope

The retained Central backup volume passes a bounded read-only mount and payload check. A fresh
metadata snapshot, content check, and isolated metadata restore also pass. The metadata restore
reports one organization, three users, six tokens, and four buckets. These are the maintained
drill's recovered counts. They do not establish full metadata identity parity or restore
time-series shards.

The three metadata schedules resume after validation and review. The daily full-backup schedule
remains suspended. A separate full-backup Job writes only into a new qualification subtree. It
completes with 15 removed-shard warnings. Manifest classification and independent readback
pass. Full-data restore and query parity remain open. No source database, replication setting,
image, resource allocation, credential, node pin, claim, or alert threshold changes.

## Central path and preserved history

The existing claim is `influx-backup-central`, UID `8a0b78bf-45c1-48b1-b245-b110fefaceb9`. It
remains Bound with its original specification and 100 GiB allocation. The original
`nrp-c16.nysernet.org` pin stays. No attachment, CSI, node, administrator, or forced-detach
operation occurs. This proves application access to this claim on this node. It does not prove
regional infrastructure repair.

The initial namespace inventory finds no Pod using that claim. All four Central CronJobs are
suspended, without active Jobs. The read-only probe has no credentials or API token. It
completes at 11:14:04 UTC with exit zero. Job UID: `1652bc9e-b45a-4042-b833-e629158530ea`. Pod
UID: `c390120a-47d5-4696-938e-7f63be47ce0f`. It reads 192 metadata snapshots. The newest is
`2026-09-14T130039Z`. Its 86,016-byte Bolt payload passes validation but is stale.

Before a fresh snapshot, the guarded writer preserves that entire metadata directory as
`meta-legacy-20261010`. It requires the saved selection and newest Bolt hash, an absent archive
path, no symlinks, and sufficient free space. It compares every file before and after the
rename. All 768 files, totaling 2,404,630 bytes, retain their hashes, modes, owners, and
modification times. A mode-600 inventory stays beside the preserved directory. Its canonical
SHA-256 is `04c0f1087e4d74fa18bbf9bdc95b9458740951a7f402b29031972cbf77fd7632`. The normal
metadata retention owner sees only the new `meta` subtree. It does not prune the preserved
history. The `full` subtree remains separate.

The same Job then runs the existing snapshot program with its original destination and
192-snapshot retention. It stores `2026-10-10T112001Z`, with `buckets`, `kv`, and `sql` parts.
The Bolt file has 86,016 bytes and 26,567 nonzero bytes. Job UID:
`48c16d22-5561-4481-a43f-6be926960dbc`. Pod UID: `a95d8ff0-1b77-4e5b-b085-a5222350e7c9`. The
Job completes at 11:20:08 UTC with exit zero.

## Independent checks

The first content-check Job completes at 11:21:39 UTC. It reads the fresh snapshot and reports
one pass with zero problems. Job UID: `12f0a604-0271-434e-89c9-85029596ee55`. Its token-free
clone cannot emit the program's normal Kubernetes Event. That warning remains in the evidence.
The corrected clone uses the original `influx-watchdog` service account and unchanged content
check. It passes at 11:23:18 UTC and emits `InfluxWatchdogPassed`. Its UID is
`9cef0675-7281-4d16-b590-ab4ed8dcfc6f`. No RBAC permission or runtime behavior changes.

The metadata restore mounts the same claim read-only and uses the existing pinned restore
image. It starts a disposable local database from the fresh Bolt and SQLite payloads. The
maintained CLI checks report the recovered object counts. The script removes its local scratch
data and database process. Job UID: `9b866ee3-cb12-4a63-b45d-f029e668e93b`. Pod UID:
`e30a9982-8757-4975-bd09-e046390c7764`. It completes at 11:21:49 UTC with exit zero. No
production route or restored credential is activated.

An independent read-only Job recomputes every preserved file record and the canonical inventory
hash. All 768 records match. It also reads the exact new snapshot, verifies gzip streams, Bolt
bytes, and the SQLite header, and hashes all three metadata parts. The raw Bolt hash is
`a8efce59e034cf5161e4465900a974098f01d0754b664d35a44c4c9e828dd500`. The readback receipt
remains separate from the writer receipt and restore counts. The readback Job completes at
11:27:25 UTC. Its UID is `20a0df74-42c2-4c6d-9482-fc7edf376b8d`.

## Separate full-backup work

Job `influx-central-full-backup-20261010` starts at 11:22:16 UTC. Its UID is
`6676ef1c-5416-42e2-8aed-3f346c010882`. It uses the original full-backup command, image,
resource requests, credential references, node pin, and five-hour deadline. It has zero
retries. Its only backup destination is `/backup/qualification-full-20261010/full` on the
Central claim. Existing full backups remain outside that subtree and its retention policy.

The initial active state is followed by terminal completion at 11:24:52 UTC. Its Pod exits zero
and publishes `2026-10-10T112248Z` in the qualification subtree. The saved log retains 15
removed-shard warnings. All 15 map to manifest groups with empty shard lists. The manifest
references 89 shard archives. These warnings do not identify a missing referenced shard file.
Completion alone does not establish independent readback or full-data parity. No full restore,
recurring full backup, or unavailable-writer fencing closes from this result.

A separate read-only full-backup Job uses the exact published directory. It hashes each file
and reads each gzip stream to completion. It has a 900-second deadline, zero retries, no
credentials, no API token, and the original node pin. It completes at 11:43:50 UTC with exit
zero and no restarts. Job UID: `c327bb32-b0e2-45d2-a6d6-ea676a642d95`. Pod UID:
`fcbb746e-2296-45ae-bf6d-a47c480ffbb1`. All 92 files total 238,056,300 compressed bytes. The
gzip streams contain 543,392,768 raw bytes. All 89 referenced shard files and both metadata
files are present. Their compressed lengths match the manifest. Every gzip stream completes.
Compressed and raw hashes remain in the independent receipt. One local size control initially
compares manifest sizes with raw lengths. The corrected control checks compressed lengths. No
archive content changes. Full-data restore and query parity remain open.

## Delayed-start windows

The 15-minute snapshot and 30-minute check have no delayed-start deadline in their retained
specifications. Their last scheduled starts are September 16. The long suspension exceeds 100
missed starts. Kubernetes limits missed-start counting when `startingDeadlineSeconds` is set.
The snapshot now allows a 900-second delayed start. The check allows 1,800 seconds. Each window
covers one schedule interval and avoids replaying the long maintenance gap. Existing active
execution deadlines, schedules, alerts, and retention stay unchanged. The weekly restore
retains its existing start policy because its missed-start count is below the limit. See the
[official CronJob rules](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/#job-creation).

## Native schedule receipts

```json
{
  "snapshot": "2026-10-10T115102Z",
  "scheduledSnapshot": "stored three parts, Bolt verified, two normal snapshots retained",
  "scheduledCheck": {
    "passes": 1,
    "problems": 0,
    "event": "InfluxWatchdogPassed",
    "snapshot": "2026-10-10T115102Z"
  },
  "scheduledRestore": {
    "snapshot": "2026-10-10T115102Z",
    "organizations": 1,
    "users": 3,
    "tokens": 6,
    "buckets": 4
  },
  "originalBoundClaimUnchanged": true,
  "scheduledJobs": [
    {
      "job": "influxdb-metadata-snapshot-central-29860545",
      "jobUID": "411cfb5e-5127-41f7-b269-a76df4ad60b5",
      "completed": "2026-10-10T11:51:08Z",
      "pod": "influxdb-metadata-snapshot-central-29860545-hqz6s",
      "podUID": "487582fb-8be5-4482-8cef-da76fe3e990b",
      "node": "nrp-c16.nysernet.org",
      "image": "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-influx-runtime@sha256:854f3fd570e479363d1eb9102e857650b0269ab755e4a64f26517ce1a95c94d4",
      "exitCode": 0,
      "restarts": 0,
      "scheduled": "2026-10-10T11:45:00Z"
    },
    {
      "job": "influxdb-restore-drill-central-29851523",
      "jobUID": "2c4c85f7-1f0c-4a79-b727-2ddf98d7a961",
      "completed": "2026-10-10T11:51:13Z",
      "pod": "influxdb-restore-drill-central-29851523-24vtg",
      "podUID": "32e835a3-68aa-4569-9dd0-c82ec65daa8b",
      "node": "nrp-c16.nysernet.org",
      "image": "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-influx-restore@sha256:f16755c5d3234da235e727aff8286d4d64fa5e628628b320614265d10e1d8952",
      "exitCode": 0,
      "restarts": 0,
      "scheduled": "2026-10-04T05:23:00Z"
    },
    {
      "job": "influxdb-snapshot-check-central-29860537",
      "jobUID": "ed8ba2df-5d02-4a57-b5d0-7e7c7b9f76b8",
      "completed": "2026-10-10T11:51:11Z",
      "pod": "influxdb-snapshot-check-central-29860537-pnvcs",
      "podUID": "055180f2-5fe7-4130-a319-269e3d3813db",
      "node": "nrp-c16.nysernet.org",
      "image": "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-influx-runtime@sha256:7c6f3ff194b134396ffce4a7c1ad7dba741ce418c83b7f723f903bc245d3c340",
      "exitCode": 0,
      "restarts": 0,
      "scheduled": "2026-10-10T11:37:00Z"
    }
  ]
}
```

## Validation, review, and remaining work

The owned files are the three Central metadata manifests, two existing isolation tests, runtime
guide, TODO, changelog, and this record. The manifests change three suspension states and two
delayed-start windows. All application sources and the full-backup manifest stay unchanged.
Immutable baselines preserve prior dirty and staged work. All 28 focused isolation, restore,
and image-contract tests pass. The first full repository gate passes 4,882 main tests and 148
Dagster tests, with eight documented skips. A later gate catches one long comment in the new
resumption assertions. The comment is shortened. The corrected full gate passes the same test
totals and documented skips. Both reviews pass after two stale status sentences are corrected.
All three native patches pass UID, resource-version, and whole-spec guards. Independent API
readback confirms the original CronJob identities and exactly the reviewed suspension and
delayed-start changes. The daily full-backup CronJob remains suspended. All six temporary
metadata Jobs and Pods are absent after UID/resourceVersion-guarded foreground cleanup. Their
states, logs, and receipts remain. The completed full-backup and full-readback Jobs and Pods
stay intact for the separate full-data qualification. One local differential check initially
uses system Python without PyYAML. The repository interpreter then verifies the three
suspension changes and unchanged runtime sources. The final differential also checks the two
delayed-start windows. The warning from the first token-free content check remains preserved.
Its corrected check retains the existing event-emission contract. One cleanup control reads its
inventory before the API command finishes and fails on empty JSON. No deletion occurs from that
failed control. The same command handles then complete with exit zero before verification and
cleanup.

Scratch evidence: `/tmp/ihv-influx-central-20261010/`. Retained evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-influx-central-metadata/`.
