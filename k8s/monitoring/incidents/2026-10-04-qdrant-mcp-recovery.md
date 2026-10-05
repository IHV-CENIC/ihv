# Qdrant and MCP West recovery: October 4, 2026

Qdrant and MCP are Ready on `pas.reno.net.internet2.edu` in `us-west`, using their original
claims. Authenticated public HTTP and native MCP search/fetch passed. A fresh East snapshot
completed and verified its checksum and 18,602-point inventory. The Pacific CephFS pause
remains in place.

## Recovery basis and actions

The user explicitly directed recovery under the assumption that stuck terminating Pods were
dead. This assumption authorized removal of the old Qdrant and MCP Pod objects; the recovery
did not independently prove shutdown of the processes on the unavailable Sacramento node.
Production East failover and unreachable-writer fencing proof remain separate open tasks.

The restart CronJobs were temporarily suspended, and both service controllers were scaled to
zero. UID and resource-version guards protected removal of old `qdrant-0` and
`ihv-mcp-77b5fb64b4-lbwxj` with zero grace. The controller also removed the unscheduled MCP
replacement. Qdrant was restored first, then MCP after collection reads passed. Both
controllers and both restart schedules were returned to their exact original specifications.

The new Qdrant Pod first reported Multi-Attach at `2026-10-05T01:36:06Z`. Its original block
volume attached at `2026-10-05T01:42:05Z`, about six minutes later. MCP's original mounts
attached at `2026-10-05T01:43:49Z`. No VolumeAttachment, CSI, or administrator resource was
modified. These events show successful attachment recovery, without establishing why the
original node failed. UTC timestamps fall on October 4 in Pacific time.

## Storage and application proof

| Claim                     | Storage class      | Result                                         |
| ------------------------- | ------------------ | ---------------------------------------------- |
| `qdrant-storage-qdrant-0` | `rook-ceph-block`  | Original West database mounted and read        |
| `ihv-mcp-data`            | `rook-ceph-block`  | Original West data mounted and read            |
| `ihv-papers`              | `rook-cephfs`      | Original West papers mounted and read          |
| `qdrant-snapshot-east`    | `rook-cephfs-east` | Existing backup read and fresh backup verified |

A secretless read-only probe read both MCP mounts before admission. A separate probe verified
the October 2 East fallback snapshot checksum and collection inventory. No snapshot restore,
replacement claim, or data migration was needed. All 47 namespace PVC names and UIDs match the
initial inventory.

Qdrant reports `ihv_chunks` green with 18,602 points and 16,800 indexed vectors. Both Services
have one Ready endpoint. Initial recovery Pod identities on `rci-tide-cpu-04.sdsu.edu` were:

- Qdrant: `qdrant-0`, UID `b6052d74-ee09-4d6f-8a53-35a78243081a`.
- MCP: `ihv-mcp-77b5fb64b4-bfsv5`, UID `3361d4e3-b2e0-4329-bbcf-e9798cd25c49`.

At `https://mcp-ihv-cenic.nrp-nautilus.io`, authenticated health, search, and fetch returned
HTTP 200. Search returned three results; fetch returned 7,596 bytes of document text.
Unauthenticated health returned HTTP 401. Native MCP over SSE listed `search` and `fetch`,
returned eight search results, and fetched the same document text. The probe used the existing
runtime API key without printing it or reading a Secret resource.

## Natural restart verification

The existing restart schedules fired at `2026-10-05T02:00:00Z`, 7:00 p.m. Pacific on October 4.
The MCP restart Job completed at `02:00:50Z`. The Qdrant restart Job normally stopped both
services, waited its configured 300-second detach interval, and started Qdrant before MCP. It
completed at `02:08:58Z` with both services Ready together on the West Reno node.

After this scheduled restart, authenticated public HTTP and native MCP search/fetch passed
again. Qdrant remained green with 18,602 points and 16,800 indexed vectors. All 47 claim
identities remained unchanged. Controller specifications match the initial inventory except for
the expected MCP `kubectl.kubernetes.io/restartedAt` annotation from the scheduled Job. The
Qdrant restart ownership marker is cleared. Final Pod identities are:

- Qdrant: `qdrant-0`, UID `50520b69-2206-405e-9a2b-6432a61fd578`.
- MCP: `ihv-mcp-85458f7586-45q2p`, UID `2b4d7e26-da88-4e8b-8146-d1ae682fbfd6`.

## Fresh East backup and cleanup

Job `qdrant-snapshot-east-recovery-20261004` used the current snapshot CronJob template and
completed at `2026-10-05T01:53:59Z`. Its receipt reports:

- Snapshot: `full-snapshot-2026-10-05-01-53-48.snapshot`.
- Size: 204,856,320 bytes.
- SHA-256: `be78568b17b7c99243116e0e709df5ab0dbfbcac3f029e55ee9e2e59412a478d`.
- Collection inventory: `ihv_chunks`, 18,602 points.

After archiving definitions and available logs, normal guarded deletion cleared the old failed
`qdrant-snapshot-east-29851423`, the completed fresh backup Job, and both completed read-only
probes with their Pods. The failed reference-ingest record remains until fresh ingestion
passes. This recovery supersedes the unavailable Qdrant dependency and snapshot retention
decisions in the [earlier failed workload review](2026-10-04-completed-failed-followup.md).

Private before/after definitions, logs, action journal, receipt, and application checks are in
`/tmp/ihv-qdrant-mcp-recovery-20261004/`. The final readback verifies controller settings,
unchanged claim identities, Ready endpoints, removed probes, and preserved Pacific file
controller pauses. No runtime source or maintained manifest changed.
