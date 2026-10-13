# Flux saved-workload recovery and qualification

Date: 2026-10-13. Parent: prevent native Flux duplicate rows during bulk history writes.

## Result

The saved workload is readable through a verified West backup placement. A native reader
recovers the original probe definitions. A separate loopback exporter checks the retained
checksum receipt and copies all evidence to local storage. The copy contains 25 evidence files,
one checksum receipt, and two replay inputs. All 28 files pass complete size and SHA-256
checks. The copy contains 15,846,177 bytes. The applied line protocol has 19,615 rows.

The deployed candidate and original engine each pass three isolated bulk replays. Every
full-week query overlaps a native cache snapshot start. Each query returns 1,904,409 valid
records and excludes the same 9,730 sentinel records. Every full-row hash matches the saved
source reference. Both native engines stop cleanly with exit zero.

A sharper original-engine control reproduces the exact captured identity twice. Both runs
return two native rows on the first stressed query after bulk replay. The confirmation run
returns one row before replay. Its duplicate identity matches the historical capture.

The deployed candidate passes ten bulk-replay stress cycles with four concurrent readers. All
20,724 exact-identity queries return one record with the expected native type and value. Forty
query intervals overlap ten native cache snapshot starts. Final full-week parity matches all
1,904,409 valid records, 9,730 excluded sentinels, and the complete source hash.

This qualifies the deployed candidate against the saved bulk-replay defect. The prevention task
closes with the failing original-engine controls and passing candidate evidence. Keep the
cache-drain check for operational acceptance. This result does not identify the internal engine
cause or attribute prevention to the separate queue-gauge patch.

## Native controls

The fresh metadata backup Pod succeeds on `bw6600-02.ts.fresnostate.edu`. It mounts the
original West backup claim and exits zero. This current native result qualifies a changed
reader placement. The two failed October 12 placements are not repeated. No node or storage
repair occurs.

The first reader mounts only `influx-backup`, read-only. It uses no database credentials or
service-account token. A fixture-only NetworkPolicy denies ingress and egress. The reader
starts and exits zero within its 180-second deadline. The exporter exposes the retained files
only on Pod loopback. Native port forwarding retrieves the files. Local readback checks every
file against its size and SHA-256. All 25 evidence hashes also match the original receipt.

The native duplicate capture still reports the same identity from cached and full-row
calculations. Its identity hash is
`53eeb50f70c651e20fdabae79558de81e68ade9b8b13047b56fd30a01ac9432c`. The retained settled export
and native snapshot log remain intact.

## Replay boundary

Each isolated Job mounts the original backup read-only and restores into disposable storage.
Both database listeners bind to Pod loopback. The Jobs have no Service or service-account
token. They use the existing operator Secret reference and a fixture-only NetworkPolicy. No
Secret value enters the controls or exported evidence.

The candidate reports `InfluxDB 2.9.1-ihv.1`. Its image digest is
`sha256:dc16222980e28679c34fcf5f40ee18939bb884e96b392b1ae65817b5cc4b1051`. The original control
reports `InfluxDB v2.7.12`. Its image digest is
`sha256:b8d940ca9376f85118260f5b6bd236b8a00b1749c3350c5578d4cde8e27f31f2`.

Both fixtures verify the saved replay-input hashes before writes. Their restored baseline
matches all 1,884,794 valid records and the saved standby hash. They replay the same 19,615
rows in batches of 1,000. The isolated cache snapshot interval is ten seconds. Production
configuration remains unchanged.

The three candidate queries and three original-engine queries each match source hash
`4b5a5b456dddbbe9cefd9129564edc37ba1b209126817a86ee0ca9c79ee73ac3`. Those initial green
controls do not qualify prevention by themselves. The exact-identity stress check supplies the
failing control. Both failing controls capture the duplicate before the next cache snapshot
starts. The earlier snapshot overlap is not a necessary condition for this reproduction. No
claim ties the native fault to a particular snapshot operation.

The harness retains a `duplicate-captured` verdict for the original-engine controls. Their Jobs
complete successfully because capture and evidence export succeed. Job completion is not a
prevention pass. The candidate stress verdict is `no-duplicate-in-ten-point-stress-replays`.
Its final full-week comparison passes too.

## Cleanup and preservation

All five qualification Jobs complete under their original identities. Every audit and engine
container exits zero. Every native database stops cleanly before fixture removal. Exported
results pass complete size and SHA-256 checks before the evidence handoff ends.

UID and resource-version guards protect each normal deletion. Job deletion warns that child
Pods remain by default. Separate guarded deletions remove all five stopped Pods. Final readback
proves every fixture Job, Pod, ConfigMap, and NetworkPolicy absent. No forced deletion occurs.

Both production InfluxDB controllers and Pods retain their identities and complete
specifications. Both Pods remain Ready. Their restart counts remain four and two. All 61
original claim identities and specifications match. All original Service identities and
specifications match. No production write, restart, rollout, credential change, claim reuse, or
platform repair occurs.

The broad namespace comparison rejects an unchanged-controller claim. Six unrelated TimescaleDB
controller UIDs change during the slice. Their specifications remain unchanged. The slice
submits no TimescaleDB action and excludes those controllers from its preservation claim. The
retained receipt lists those changes separately.

See the [sanitized receipt](evidence/flux-qualification-2026-10-13.json) for native results.

## Verification and scope

The owned slice contains TODO, changelog, engine guidance, this record, and a sanitized native
receipt. It changes no executable source or production configuration. The working tree is clean
at slice start. The immutable baseline records Git revision
`4a785bcb88a357d42b4ba056bce22400da81e78f`.

The native checks verify saved input hashes, restored baseline parity, exact duplicate
identities, snapshot timing, final full-week parity, clean shutdown, terminal Job success,
complete evidence export, guarded cleanup, and scoped source preservation.

Repository validation uses Markdown format, Markdown lint, local links, prose, and `make lint`.
Both review axes inspect the immutable owned diff. The sanitized receipt retains the results.
No unrelated build or test result is included in this documentation slice. The native fixtures
exercise the affected engine surface directly.

Private controls, original captures, verified local files, native results, and cleanup receipts
remain under:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-13-flux-evidence-recovery/`.

Prior records:

- [Original duplicate](../../../../k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md).
- [Failed readers](flux-reproduction-retry-2026-10-12.md).
- [Candidate limits](engine-candidate-2026-10-11.md).
