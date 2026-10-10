# Qdrant durable East staging, October 9

A fresh East snapshot restores to a new durable East claim. The bootstrap passes complete
point, vector, payload, alias, configuration, and payload-index parity with West. A normal Pod
replacement passes a bounded readback from the same claim without a snapshot mount or restore.
Complete parity after replacement remains open because its scan exceeded the 90-second client
limit. Production routing and exclusive-writer handoff remain open.

## Snapshot and complete bootstrap parity

The exact current snapshot CronJob template ran once as
`qdrant-snapshot-east-handoff-20261009`. Job UID `745c1a23-e50e-477c-94ea-de5ebe37c34e`
completed at `2026-10-10T00:09:52Z`. Its receipt names
`full-snapshot-2026-10-10-00-09-37.snapshot`, with 188,212,224 bytes and 18,587 recorded
points. The complete snapshot SHA-256 is
`fbebf7531b7c89dbe1e6cca27be4ed7e61dc01f15e1a299e38bec2c9c047c373`. The East snapshot claim
keeps UID `3b98f303-dd2d-49eb-9f63-7fc6bb48c2df`.

The new claim `qdrant-recovery-east-v1` uses 10 GiB of `rook-ceph-block-east` storage. Its UID
is `1828baf7-d748-426c-b326-4291b63369fc`. The bootstrap requires an empty target and checks
the complete snapshot before startup. It mounts the snapshot claim read-only. The immutable
Qdrant image is the source image:
`docker.io/qdrant/qdrant@sha256:057ee3a8da769fe7310dd3537b4dc7583bf87a95ce8ac43c0af5a46bc580d1fc`.

Bootstrap Pod UID `5da68c58-82d8-4f86-befc-29d7a6971750` ran on `nautilus1.sox.net` under a
required `us-east` selector. It became Ready at `00:17:34Z`, 164 seconds after scheduling. The
first 60-second readiness check expired during startup. The same Pod completed startup without
a duplicate or node change.

Complete scrolls on West and East include every point's ID, vector, and payload. Sorted
per-point hashes match for all 18,587 points. Their combined canonical SHA-256 is
`f549b9eeb27c6fedd59fa9c958b348d1d5ff6c9539b5db35c44fb5e5dd6874c1`. Both collections are green.
Aliases, configuration, payload indexes, and the saved five-result vector query match. A later
complete West scroll still matches the initial source content. The count differs from the
October 4 historical count of 18,602. This slice does not infer a cause for that historical
difference.

## Replacement and bounded readback

Normal deletion used the bootstrap Pod UID and resource version. The retained watch records its
container exit code 0 at `00:21:29Z`, followed by object deletion. The log records SIGTERM and
graceful shutdown. The replacement starts only after that process-stop evidence.

Replacement Pod `qdrant-recovery-east-v1-resume`, UID `f25b8e4e-dc5d-4fd3-88ec-6e48110afc77`,
uses the same claim and image on the same East host. It has no snapshot, backup, or
init-container mount. Its command starts Qdrant normally from existing storage. The log records
the retained collection loading and HTTP/gRPC listeners. Its first 60-second readiness check
expires during startup. A later identity-checked read finds it Ready.

The complete restart scan exceeds its 90-second client limit and produces no complete result.
The exact owned remote scanner remains alive after that client timeout. Cleanup sends SIGTERM
only to PID 90, after its `python -` command and exact East `QDRANT_URL` environment match. No
cause is assigned to the slow scan. No repeated complete scan or node investigation runs.

A separate bounded readback verifies the same 18,587-point count, aliases, configuration,
payload indexes, 100 complete point hashes, and saved vector query. These checks prove retained
sampled data after replacement. They do not prove complete restart parity.

Both East Pods and the completed snapshot Job receive normal UID/resource-version guarded
cleanup. The new durable claim and snapshot remain. No application or synthetic index write
runs on East. No source controller, Service, or schedule changes.

## Preserved state and remaining gates

All 51 claims present in the initial `ihv-cenic` inventory retain their UIDs and full specs.
Qdrant StatefulSet, MCP Deployment, and production Qdrant Service retain their UIDs and full
specs. West remains the application endpoint. Both original source claims remain in place.
Fresh authenticated direct, public, native, and connected MCP search/fetch checks pass. See the
[search closeout](../mcp/search-latency-closeout-2026-10-09.md).

Before production handoff, obtain bounded complete restart parity. Then stop and verify the
current West process, route production through East, verify writes, reconcile them, and return
West. Preserve the independent unresolved October 4 unreachable-writer gate. A controlled stop
of a current healthy process does not prove that the older unreachable writer stopped.

The retained East claim represents this snapshot and has no ongoing replication. Account for
later West writes before any handoff. Preserve the claim if a startup or parity check fails.
Never restore another snapshot over its existing data.

Evidence is retained outside the repository at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-09-qdrant-east-durable-and-mcp`. It
includes exact operation requests, dry runs, receipts, full point hashes, the bounded readback,
client timeout, process-stop watches, cleanup, and unchanged-source checks.
