# October 2 Studio packet recovery

Recover the retained field readings through ThingsBoard, InfluxDB, and the public API. All
1,581 packets in the extended audit passed source and database readback. Map writer recovery
remains open because exclusive writer ownership is not proven.

## Source audit

Teleport restored SSH access to the Studio. Its archive and replay containers were healthy. A
read-only transaction audited 17:40 through 21:35 UTC, or 10:40 through 14:35 Pacific. It found
1,247 unique application packets from 25 devices. Every missing downstream 15-minute interval
contained archived packets.

The private export retained each packet's UUID, raw bytes, SHA-256 hash, and nanosecond
timestamp. All hashes matched. Each decoded raw envelope also matched the stored JSON envelope.
The initial export hash is:

```text
4e05e80bb2feeac0a57264be8a6999079a01137802e5cd934f101270912e161a
```

The extended audit covers 17:40 through 22:37 UTC, or 10:40 through 15:37 Pacific. It contains
1,581 packets across the same 25 devices. All raw hashes matched. The source exports remain
outside Git under `/tmp/ihv-recovery-20261002/`. The audit covers accepted application packets.
It does not establish RF reception before MQTT publication or create readings for absent
packets.

## Replay failure and repair

At 22:21 UTC, the initial window had these delivery states:

| Sink        | Delivered packets | Pending packets |
| ----------- | ----------------: | --------------: |
| ThingsBoard |               598 |             649 |
| InfluxDB    |               600 |             647 |
| Map HTTP    |                48 |           1,199 |

The normal worker used one global oldest-first queue across all three sinks. Older failed Map
deliveries repeatedly consumed the 100-claim batch. Recent batches reported 92 through 100
failures with little healthy-sink progress. The configured retry delay remained bounded at five
minutes.

Three temporary workers targeted ThingsBoard and InfluxDB through the existing delivery owner.
Their limits were 2,400, 800, and 800 claims. They finished after 2,562 actual claims. Their
586 failed attempts remain in the immutable attempt history. Successful delivery still required
the existing checks. All audited healthy deliveries passed those checks and later direct
readback. The ledger prevented concurrent workers from claiming the same active delivery. No
delivery rows were reset or marked complete through a blanket cutoff. Map deliveries retained
their pending state and retry history.

The permanent repair rotates sink preference after each committed claim. The existing delivery
owner retains that preference across batches. Its lease query skips sinks without due
deliveries and selects the oldest eligible event within the preferred sink. The existing claim
limit, retry delay, leases, payloads, and checks remain. Regression tests cover repeated
batches of sizes one, two, and nine with a failed Map sink. They also cover an empty sink and a
selected sink subset.

The first review found that a batch-local cursor could starve sinks with small batches. The
corrected cursor belongs to the delivery owner and advances after transaction commit. Both
independent reviewers cleared the corrected implementation with no blockers or follow-ups. The
frozen implementation diff hash is:

```text
e12eb307507a6474dff59dbec1c0f5243a37e6c8f0ba24a08829e3bdbc0951e5
```

## Database and public readback

ThingsBoard readback checks device identity, source milliseconds, frame counters, and every
expected telemetry key. The renamed Apogee device uses its configured stable device UUID.
Influx readback checks every generated field, full tag identity, and source nanoseconds on both
primary and standby. The public reading API uses that standby.

Influx line protocol stores control characters in opaque text as escaped text under the
existing formatter. Readback checks that wire representation separately from numeric sensor
values. The raw archive retains the exact original control characters.

| Window   | Target         | Verified packets | Verified fields | Missing or mismatched fields |
| -------- | -------------- | ---------------: | --------------: | ---------------------------: |
| Initial  | ThingsBoard    |            1,247 |          15,670 |                            0 |
| Initial  | Influx primary |            1,247 |          14,423 |                            0 |
| Initial  | Influx standby |            1,247 |          14,423 |                            0 |
| Extended | ThingsBoard    |            1,581 |          19,867 |                            0 |
| Extended | Influx primary |            1,581 |          18,286 |                            0 |
| Extended | Influx standby |            1,581 |          18,286 |                            0 |

Public API reads matched all 10,883 expected points in the initial window. The extended window
matched all 13,820 expected points. Both covered 41 approved measurements. Every point retained
its source timestamp and value. The public comparison uses timestamp/value counts because the
API masks device identities. Database readback independently verifies full private device and
tag identity.

## Deployment and fresh delivery

A disposable new-image worker ran six real PostgreSQL batches with one claim per batch. It
selected ThingsBoard, InfluxDB, and Map, then repeated that sequence. All four healthy
deliveries passed their existing checks. Both Map attempts failed and remained pending. This
verifies sink rotation through real PostgreSQL leases.

The Studio built `ihv/chirpstack-local-archive:sink-fairness-20261002` from its runtime bundle.
The final image ID is:

```text
sha256:a45ecb12a26bfd2815fc2edbfc0d040e1aaec3cd2a280970c6496a84a42a2fd8
```

Both archive and replay workers started at 22:51:09 UTC and passed their health checks. The
installed overlay update was guarded by the pre-edit hash. Only its two image references
changed. Credentials, brokers, databases, and data volumes retained their existing settings.
The old overlay and replay source remain in the Studio rollback folder:
`/Users/ihv/chirpstack-backups/replay-fairness-20261002/`.

All temporary workers had exited. The first natural batch claimed 100 deliveries and recorded
37 failures. Both healthy sinks progressed alongside the Map retries. The deployed
delivery-owner source hash matches the reviewed source:

```text
e45a687a2ed24f53cdb9a2298e2743429eb64db34dc5bd32799fdbd55b0760a0
```

The raw archive captured eight packets during 22:52 through 22:53 UTC after the rollout. All
eight raw hashes matched. With only the permanent worker active, readback matched all 100
ThingsBoard fields and all 92 Influx fields on primary and standby. Public reads matched all 56
expected points across 38 approved measurements. There were no missing or mismatched fields.
Every comparison used the source timestamp.

At 22:56:55 UTC, each healthy sink had one pending packet, received five seconds earlier. No
old healthy-sink backlog remained. The extended outage ledger showed 1,581 delivered packets at
each healthy sink and 1,533 Map deliveries still pending.

## Validation and remaining dependency

The corrected focused gate passed 26 tests. The corrected `direnv exec . make all` passed 4,426
general tests and 148 Dagster tests, plus lint, type, frontend, JavaScript, and shell checks.
The 38 skips retain their documented exemptions. Final record changes passed focused Markdown
and prose checks and the repository lint gate.

The canonical Map database endpoint remains unready. Both Humboldt nodes still have an unknown
Ready condition and their 17:47 and 17:48 UTC heartbeats. Tenant RBAC permits the node list but
rejects individual node reads. No power-state or storage-fencing proof is available. Preserve
Map retries until safe writer recovery. STAC catalog reads remain on the read-only East
standby. These recovered readings do not establish overall system health.

The private evidence folder retains source exports, readback results, public responses, worker
outcomes, image/source hashes, rollout logs, validation logs, and review snapshots. No raw
sensor envelopes or runtime credentials were added to Git.
