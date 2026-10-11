# InfluxDB production upgrade

Date: 2026-10-11. Parent: prevent recurrence of the InfluxDB idle-shard queue gauge defect.

## Scope

Upgrade the standby and primary to the qualified `2.9.1-ihv.1` image. Preserve claims,
placement, resource budgets, environment, credentials, probes, and alert thresholds. The engine
patch owns the image, existing pull reference, and graceful shutdown hook. Resource patches
preserve the running image. The resource reconciler reports the actual server version.

## Current recovery

Each native Job mounts its source claim read-only on the source node. It uses temporary local
storage, no service-account token, a 1,200-second deadline, and zero retries. Before
maintenance, it captures sanitized metadata and stored-token response codes. The operator sends
`SIGINT` and fences the original StatefulSet at zero replicas. A Pod watch retains the actual
zero-exit stop. An exclusive Bolt lock prevents an old-server restart from writing during
capture.

Every source and pristine-copy file matches by size and SHA-256. The Job encrypts the complete
archive with the retained namespace password. It decrypts the archive and checks every file
again. Separate stock 2.7.12 servers read the stopped source copy and the decrypted recovery
copy. Both preserve metadata, token responses, and fixed-window query digests across all four
buckets. Both verification servers exit zero. The pristine files retain their original hashes.

The query baseline comes from the exact stopped source copy. The earlier live digest remains
separate because ingestion can change that digest before the stop. Current comparisons contain
865 standby rows and 863 primary rows in `ihv`. The other three buckets contain no rows in
those recent windows. These checks qualify current recovery. The complete 87-window candidate
checks remain in the [candidate record](engine-candidate-2026-10-11.md).

| Recovery copy | Files | Source bytes | Encrypted bytes | Ciphertext SHA-256                                                 |
| ------------- | ----: | -----------: | --------------: | ------------------------------------------------------------------ |
| Standby       | 2,562 |  678,928,438 |     268,442,496 | `e54a6cc3f95765e70c1744893d92b275e0d39afc6dd3d9bedfb08ced4311a3e8` |
| Primary       | 2,621 |  680,134,121 |     267,739,872 | `5213944ec48ad90027078c3ca155fcb43e8644e031e32f7f8279e6bcb3b5787b` |

The host verifies the ciphertext length and hash before releasing each handoff. Both original
recovery Jobs reach `Complete` with all containers at exit zero. Their helper Pods are deleted
before the production Pods return. Source controllers and claims retain their original UIDs.

The immutable `nrp-thingsboard/influx-preupgrade-recovery-20261011` Secret retains the existing
password and operator token. No new credential or 1Password item is required. The archives use
AES-256-CBC with PBKDF2 and 200,000 iterations. Only ciphertext and sanitized receipts reach
the host. Retain the Secret and archives for rollback. Follow the
[engine guide](../../../../sensors/influxdb/engine/README.md) for later-write recovery. An
image downgrade alone cannot undo token hashing.

## Rollout

The standby passes authenticated metadata and query checks, public reads, UI checks, and
replication acceptance before the primary stops. Activation requires the original recovery Job
to be complete and the retained host archive to match its receipt. UID, resourceVersion, and
complete-spec guards protect each controller change. Readback allows only the image, existing
pull reference, shutdown hook, and temporary replica fence. Original replica counts return.

Both databases are Ready on the pinned engine digest
`dc16222980e28679c34fcf5f40ee18939bb884e96b392b1ae65817b5cc4b1051`. Both report
`InfluxDB 2.9.1-ihv.1` with the qualified server and CLI hashes. Each live acceptance Job
completes with exit zero. Metadata counts remain unchanged. Authenticated queries, public
measurement and reading endpoints, UI HTML, and replication checks pass. A primary point after
its new server starts proves fresh ingestion. A fixed post-upgrade window has 31 identical full
rows on both servers. Its latest point is `12:37:26.566124961 UTC`.

The natural `12:37 UTC` watchdog Job completes at `12:37:18 UTC`. Its original UID is
`57fcf405-2fb3-46d6-afb6-4b5b55083096`. All eight checks pass. All 105 active fields are
current. Both bridge watermarks are current. Both replication streams stay below the existing
queue limit. The active stream returns 204. The idle stream has no response code, as the
existing watchdog permits.

Fresh metrics show zero queued work across 455 series on 91 standby shards and 445 series on 89
primary shards. Shards 35 and 53 are zero. Both compaction alerts evaluate as healthy and
inactive. Their thresholds and hold times remain unchanged. The natural `12:07 UTC` watchdog
failure during standby maintenance remains a failed outcome.

## Bounded failures

The first standby run fails its query comparison against a mutable live baseline. It does not
qualify recovery. The old standby returns before the corrected stopped-copy comparison starts.
The first stop patch loses a resourceVersion race. A fresh guarded patch fences the same
controller. The corrected run retains the original zero-exit stop through a Pod watch.

The first archive transfer returns exit zero but truncates the bytes. The length and hash gate
rejects it. A loopback HTTP transfer exports the same original Job's verified ciphertext. No
recovery Job restarts to repeat that transfer.

The first acceptance script rejects an unset response code on an idle replication stream. The
corrected check uses the existing watchdog rule. A later Job emits passing checks but its
container ends `Unknown` with exit 255. That Job remains failed. One bounded run on the source
node completes. No investigation of that transient runtime state follows.

A primary helper is initially rendered on the standby node. It never starts its worker. The
stop guard prevents primary maintenance. Its captures are retained, the Job is cancelled, and
the corrected helper runs on the primary node.

## Validation and retained evidence

All six resource contract tests pass. `make all` passes 5,077 general tests and 148 Dagster
tests. Its 38 skips have documented exemptions. The prepared source passes both review axes.
Final formatting, prose, and both review axes are required before the commit.

Encrypted archives remain in
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-influx-production-recovery/`.
Sanitized controls, original Job outcomes, guards, receipt UIDs, and validation logs are
retained under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-influx-production-upgrade/`. The
earlier failed outcomes remain distinct from successful qualification.
