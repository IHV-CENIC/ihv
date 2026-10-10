# Timescale controller identity reconciliation

Date: 2026-10-10

## Result and disposition

The six saved Timescale StatefulSets changed UID during the earlier CVAT drill. A bounded
read-only inventory at 09:42 UTC shows another replacement generation. These current objects
were created from 09:18:13 through 09:21:46 UTC. Their complete specifications match both the
saved pre-drill and post-drill specifications. The original broad comparison still fails on
identity. Its historical evidence remains unchanged.

The three production controllers each report one desired and one ready replica. Their three
Pods predate October 10 and reference the current controller UIDs. The three handoff fixtures
remain at zero replicas, with no matching Pod. All 61 saved namespace claims keep their UIDs
and complete specifications. This slice makes no controller, Pod, claim, route, or database
change. Ready counts do not qualify database contents, replication, fencing, or failover.

Managed fields name `postgres-operator` for each current object's non-status update.
`kube-controller-manager` owns status updates. These fields identify recorded field managers.
They do not identify the initiating actor or explain the replacements. No retained namespace
event identifies these six objects. Actor attribution remains unknown. The investigation is
closed by disposition under the user's instruction to avoid exhaustive outage diagnosis.

The new dated inventory reconciles current references without replacing historical identities.
No stale runtime Pod reference requires a repair. Repository searches found no maintained
runtime code that pins the replaced controller UIDs. Historical incident snapshots remain
historical. Any later mutation needs a fresh object read and its current identity guard.

## Reopen criteria

Reopen if a controller specification changes, a Pod names an old controller UID, or a claim UID
changes. Reopen if a stopped fixture starts, or current application or recovery work fails. Use
a new audit record to identify the actor if one becomes available. Preserve current Pods and
claims. Keep production recovery and writer fencing open. A UID change or Ready status alone
permits no writer release.

## Verification and evidence

The focused evidence check verifies six equal specification comparisons across all three
inventories, twelve detected UID differences, three current Pod owner references, three zero
fixture controllers, and 61 retained claims. A synthetic stale Pod reference fails the identity
comparison. Native read-only requests use a 20-second request deadline. Managed-field reads
retain the same six UIDs as the initial inventory. No status polling loop ran.

Repository lint passes. Both review axes are clear and accept the bounded actor disposition.
The record passes the flavored prose limit. The first strict criteria draft scored 1.59. Its
revised instructions score 0.00. Markdown and local record links pass. No runtime source or
executable changed, so build and test suites were not repeated. The owned slice contains this
record, TODO, and changelog. Earlier CVAT source, records, and all other dirty work remain
outside the slice.

Scratch evidence: `/tmp/ihv-timescale-identities-20261010/`. Retained evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-timescale-identities/`. The
bundle keeps the original inventory copies, current raw reads, the dated UID mapping, claim
comparisons, focused falsifier, immutable slice baseline, and validation receipts.
