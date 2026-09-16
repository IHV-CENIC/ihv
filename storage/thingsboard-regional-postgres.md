# ThingsBoard regional PostgreSQL replicas

Deployed and initial replication verified on September 14, 2026. A short mirror-outage drill
passed. Full failover tests remain pending.

The existing `thingsboard-native-postgres` cluster remains the primary. Its three instances
select Nautilus `us-west` compute and keep their existing West RBD volumes. Local synchronous
replication becomes preferred: PostgreSQL waits for one local replica when available, while the
operator can relax that requirement if replicas become unavailable. Remote replicas are
asynchronous and never enter the local write quorum.

Two separate CloudNativePG clusters copy the primary through authenticated streaming
replication. Both remain in recovery and cannot accept writes.

| Cluster                           | Data and WAL storage class   | Compute region and site                       |
| --------------------------------- | ---------------------------- | --------------------------------------------- |
| `thingsboard-native-postgres`     | `rook-ceph-block`            | `us-west`                                     |
| `thingsboard-postgres-east`       | `rook-ceph-block-east`       | `us-east`, `mghpcc`, service-01 or service-02 |
| `thingsboard-postgres-south-east` | `rook-ceph-block-south-east` | `us-east`, `gatech`                           |

These are [Nautilus storage regions](https://nrp.ai/documentation/userdocs/storage/ceph/).
South East has no separate compute-region label. The site constraints keep the remote copies on
separate observed sites. Existing tenant permissions allow the Cluster, PVC, Service,
ServiceMonitor, and PrometheusRule resources used here. No administrator setup is required.

Each remote cluster starts with one instance, 40 GiB of data storage, and 10 GiB of WAL
storage. It uses the primary's PostgreSQL image, CPU, memory, and database settings. Bootstrap
uses the existing replication certificate with server identity verification. The existing
application credential Secret preserves the database owner and password for a later controlled
promotion. See the installed
[CloudNativePG 1.29 bootstrap contract](https://cloudnative-pg.io/docs/1.29/bootstrap/).

## Deployment evidence

The primary rollout completed with three ready instances on West nodes. The operator moved
instance 3 to `ucm-fiona01.ucmerced.edu` and instance 2 to `rci-nrp-dtn-03.sdsu.edu`. Instance
1 on `storage-03.ts.fresnostate.edu` became primary. Existing data and WAL PVCs remain
unchanged. Sensor timestamps continued to advance during the rollout.

Both remote clusters were created. Their separate data and WAL PVCs bound to the regional
classes listed above. Bootstrap runs on `service-02.nrp.mghpcc.org` for East and
`bcdc-gw-40g-ps.gatech.edu` for South East. The source reports TLS 1.3 connections with the
`streaming_replica` client certificate and asynchronous replication. Both base backups
completed. Each replica is healthy, read-only, and actively streaming.

Both replicas replayed beyond the captured primary position `1F/D002E188`. All three report
system identifier `7676251926143000596`, enabled data checksums, and the 4 GB slot history
limit. The 35 device records match by count and hash of IDs and names. Both replicas contain
sensor timestamps at least as recent as the captured primary sample. These checks prove initial
replication, not a full restore or failover drill.

The metrics Services, ServiceMonitor, and alert rules are deployed. Prometheus reports all five
instance targets up. Evidence is under `/tmp/ihv-postgres-regional/`, including
`replication-verification.json` and `metrics-up.json`.

## Short mirror-outage drill

On September 14 Pacific time (September 15, 04:19–04:21 UTC), a temporary NetworkPolicy blocked
outgoing TCP port 5432 from both regional replicas. It did not select West instances or
application Pods. Connection probes from both replicas returned no response. Only the remote
WAL sender connections were terminated to close existing sessions. Both replicas stayed
read-only and reported no WAL receiver.

Two observations 17.5 seconds apart showed the following while both links were unavailable:

| Check                                      | First observation | Second observation |
| ------------------------------------------ | ----------------- | ------------------ |
| West latest sensor timestamp, milliseconds | `1789445996891`   | `1789446007808`    |
| West WAL position                          | `1F/EA0A0638`     | `1F/EA0B9DD0`      |
| East replay position                       | `1F/EA091BF0`     | `1F/EA091BF0`      |
| South East replay position                 | `1F/EA0049E0`     | `1F/EA0049E0`      |

The script removed its policy with a UID precondition and verified API absence. The first
recovery probe ran before both receivers resumed and failed its streaming assertion. Subsequent
live connection records confirmed streaming from both replicas. The unchanged parity verifier
then passed: both copies replayed beyond `1F/EA0F9E40`, matched all 35 device IDs and names by
count and hash, and contained the captured sensor timestamp `1789446067808`.

This proves that West accepted fresh sensor data while both remote links were unavailable, and
that both replicas caught up from retained WAL without a restart. It does not prove an extended
outage, expired-history recovery, promotion, or application failover. The short drill did not
test alert firing delays. Logs and captured observations are in
`/tmp/ihv-postgres-mirror-drill/`, including `outage-verified.json` and `recovery.json`.

## Regional streaming timeouts

During the expired-history preflight, South East failed a shared-position parity check. West
logged four replication timeouts for that mirror between 04:17 and 04:34 UTC on September 15.
South East repeatedly reconnected and later reached the current position. No drill isolation
policy was present. A ready Pod therefore did not prove continuous replication.

Before mitigation, the sender timeout was five seconds. The receiver uses five seconds, with a
ten-second status interval. PostgreSQL can request earlier replies, so those settings alone do
not explain why a reply arrived late. A sample found the checkpointer waiting on a data-file
flush while the receiver was active. Storage latency and network interruption remain possible
causes.

The deployed mitigation sets `options: "-c wal_sender_timeout=60s"` only on regional source
connections. It preserves the local sender timeout, receiver settings, and primary write
quorum. All three remote receivers were replaced after configuration reload. Probes using their
actual connection settings returned `1min`; West retained its five-second local timeout. All
remote copies then passed shared-position and data checks. South East took about 104 seconds to
replace its old receiver.

The subsequent guarded drill reproduced a sender timeout at 04:49:37 UTC despite this change.
South East reported both its receiver and checkpointer waiting in `WALInitSync`, with receive
and replay positions stopped at `1F/F4000000`. This supports WAL storage latency as a
contributor. It does not distinguish the node path from the regional storage service. The
longer timeout did not establish a repair. See PostgreSQL's
[regional timeout guidance](https://www.postgresql.org/docs/16/runtime-config-replication.html).

## Expired-history drill in progress

An additional read-only copy, `thingsboard-postgres-east-expiry-drill`, completed its base
backup on `service-01.nrp.mghpcc.org`. It has new East volumes: 40 GiB for data and 10 GiB for
WAL. The database started in recovery. The copy passed identity, read-only streaming,
shared-position, and device-record checks. Expired-history recovery remains unproven. Evidence
and its exact creation manifest are in `/tmp/ihv-postgres-reseed-drill/`.

The next phase must first verify the copy, then isolate only that copy. The primary currently
retains 2 GiB of WAL and uses 16 MiB segments. A bounded test can advance WAL with small tagged
messages and segment switches, while requiring both healthy mirrors to replay each advance.
Check WAL use and free space on all five production instances before each advance and after
checkpoints. Stop if a healthy mirror falls behind, source identity changes, or any WAL volume
reaches its limit. Do not reduce production retention settings or remove WAL files directly.

After a checkpoint removes the required segment, restore the drill connection and require an
actual missing-WAL error. Rebuild through a separate fresh base backup. Preserve the stale copy
until the replacement passes identity, read-only streaming, shared-position, and data checks.
Only then retire the drill resources. Promotion and application routing remain separate tests.

The PostgreSQL
[administration functions](https://www.postgresql.org/docs/16/functions-admin.html) document
segment switching and tagged WAL messages. The reviewed script stopped after four switches when
the South East production mirror disconnected. Its guard stopped further generation and removed
the isolation policy with verified API absence. The required WAL file remained present;
expiration and reseeding are unproven. All five production WAL volumes had at least 77 percent
free space in the last completed step. Evidence is in `expiration-progress.jsonl` and
`expiration-run.log` under the drill directory. Test placement on the other eligible Gatech
node next, retaining the same South East volumes to distinguish the node path from the regional
storage service.

After cleanup, all three remote copies resumed streaming and passed the same shared-position
and data checks. This proves recovery from the aborted drill, not a repair of the storage
delay. The post-cleanup evidence is `cleanup-parity.json` in the drill directory.

## Alternate Gatech node test

At 05:02 UTC on September 15, the diagnostic changed only the South East hostname selector to
`rich-gw-40g-ps.gatech.edu`. CNPG replaced the Pod and handed off both existing volumes without
forced deletion or detachment. Both PVC UIDs and backing volume names remained unchanged. The
replacement became Ready, but the shared-position check failed twice. At 05:05:21 UTC, its WAL
receiver was waiting in `IO/WALInitSync`, with receive and replay fixed at `1F/F7000000`.

The West log also recorded a South East sender timeout at 05:05:13 UTC, after the receiver
connected from the replacement Pod. The second node therefore reproduced both the WAL wait and
the disconnect. This rules out the original node as the sole cause, but does not identify the
regional storage fault. See `source-after.jsonl` for the sender event.

All three remote copies later passed the shared-position and data checks. Evidence is in
`recovery-parity.json`. At 05:08 UTC, the same guarded expiration test started with a fresh
evidence directory, `/tmp/ihv-postgres-reseed-gatech/`. Only the output directory changed in
the reviewed script. It completed four switches before the production-streaming guard failed.
The West log confirms another South East sender timeout at 05:15:04 UTC. The script removed its
isolation policy and verified API absence, then exited with failure. An independent API check
also confirmed absence. No expiration test remains running.

The last completed step showed at least 77 percent free space on every production WAL volume.
The required segment, `000000070000001F000000F8`, remained present. Expiration and reseeding
remain unproven. After cleanup, all three remote copies passed the shared-position and data
checks again. See `cleanup-parity.json`, `expiration-run.log`, and `source-after.jsonl` in the
new drill directory. Do not repeat WAL generation on this topology merely to seek a passing
run. Continue independent recovery work while this storage delay remains unresolved.

The temporary hostname selector remains live for diagnosis. The maintained regional manifest
still permits eligible Gatech nodes. Reconcile that selector when the diagnostic ends. Evidence
is in `/tmp/ihv-postgres-gatech-placement/`, including the unchanged volume identities and WAL
wait sample. Preserve the original drill evidence in `/tmp/ihv-postgres-reseed-drill/`.

## Retention and monitoring

All three clusters set `max_slot_wal_keep_size=4GB`. This limits history retained for slots at
checkpoints. It is not a hard limit on total WAL usage. Normal checkpoints and active writes
also need space. Remote streaming does not require a permanent source slot. Its catch-up window
therefore depends on WAL still retained by the primary.

The monitor checks missing replica targets, stopped WAL receivers, lag above five minutes, WAL
usage above seven GiB, and volume free space below twenty percent. Metrics select all instances
by cluster name, so primary changes do not invalidate the scrape configuration.

A replica that needs expired WAL must be reseeded from a fresh consistent base backup. Do not
retain unlimited WAL to keep that replica alive. Prepare a replacement replica with new PVCs,
verify its shared replication position and data, then retire the stale replica. The automated
reseed workflow and extended-outage tests remain pending. Do not delete primary PVCs or merge
divergent write histories.

## Completion requirements

Verify actual regional PVC binding, compute placement, TLS streaming, and read-only recovery.
Capture a primary WAL position and require both replicas to replay through it. Compare retained
application records after reaching that position. Confirm primary writes continue during a
replica outage and that replicas recover both with retained history and after a full reseed.

A warm database promotion target is fifteen minutes after exclusive writer ownership is proven.
This is a design target, not a measured recovery result. Application recovery also depends on
Kafka, application routing, and the other database. Implement and rehearse fencing, promotion,
credential rotation, and return to West before declaring failover complete. The current rollout
does not promote either replica or change application routing.

## Pacific copy deployment

A fresh September 16 check found another South East replication timeout at 00:07:04 UTC. Its
receiver reported a closed SSL connection at 00:07:45 and resumed streaming at 00:07:46. All
remote copies had caught up at 00:32:45. These observations prove recurrence and recovery, not
a repair of the WAL storage delay. No new WAL expiration test was started.

The additional Pacific copy now uses separate 40 GiB data and 10 GiB WAL claims on
`rook-ceph-block-pacific`. The
[NRP storage table](https://nrp.ai/documentation/userdocs/storage/ceph/) places this storage
class in Hawaii and Guam. Its compute selector uses the NRP `pacific` label and the existing
eligible Hawaii node. Tenant access permits Cluster and PVC creation. Direct node inspection is
forbidden, so deployment verification must use admitted Pod placement and PVC binding evidence.
Source and existing replica resources remain unchanged.

The regional manifests now share a generator that reads the maintained primary settings:

```bash
direnv exec . python -m sensors.thingsboard.regional_postgres > sensors/thingsboard/k8s/regional/postgres-replicas.yaml
```

The generator uses the primary manifest namespace for both replica placement and the source
service hostname. A different namespace therefore uses its own source service.

The generated East and South East specifications are unchanged. Pacific keeps the source image,
database owner, TLS replication credentials, bounded WAL policy, and asynchronous remote
writes. Monitoring definitions include Pacific target absence, stopped receivers, lag, WAL use,
and free space. Admission, focused tests, and the preparation full gate passed.

The September 16 deployment created Cluster UID `c1a0e5fc-47fb-4e51-9bf0-4ba2efbbaae6`. Its
base backup completed at 02:09:20 UTC. The ready instance runs on `fiona.its.hawaii.edu`. Both
claims are bound to distinct Pacific volumes. Source and existing replica specifications and
identities are unchanged.

The Pacific receiver streams asynchronously over TLS 1.3 with `sslmode=verify-full` and the
expected client certificate. It rejects writes with SQLSTATE `25006`. It replayed beyond the
captured source position `20/F8012D40`. Device count and device hash match West, and its latest
sensor timestamp reached the captured source timestamp. Data checksums remain enabled. West
retains its local synchronous quorum, while remote copies remain asynchronous.

Prometheus discovered six fresh metric families. All five deployed regional rules match the
reviewed expressions after Prometheus formatting. Each rule has a healthy, inactive evaluation.
The first read preceded rule adoption. A later comparison required canonical label ordering.
These were verification timing and formatting issues, not replica failures. The final verifier
passed. Evidence: `/tmp/ihv-thingsboard-pacific-20260915/`.

This completes initial Pacific replica deployment and monitoring verification. It does not
prove extended-outage recovery, expired-history reseeding, fencing, promotion, or failback.
Keep those rehearsals open. Do not repeat WAL-heavy tests on the failing South East storage
topology.

## September 16 West recovery copy

At 20:52 UTC, `thingsboard-postgres-west-recovery` passed verification as an additional West
replica. Its Pod runs on `rci-nrp-dtn-02.sdsu.edu`, separate from the native database nodes.
Required Pod anti-affinity keeps future placement separate from the native cluster. Separate 40
GiB data and 10 GiB WAL claims use `rook-ceph-block`. The maintained
[manifest](../sensors/thingsboard/k8s/regional/postgres-west-recovery.yaml) records this copy.

The replica streams asynchronously with TLS 1.3 and `sslmode=verify-full`. It replayed through
source position `21/D9017828`, matched all 35 device identifiers and names, and reached the
captured latest sensor timestamp. It rejected writes. Source sensor data was 15 seconds old.
Existing database resources and claims retained their identities and specifications. Evidence:
`/tmp/ihv-thingsboard-west-recovery-20260916/verified.json`.

This added a third healthy West data copy while the native cluster still had two ready members.
The later replacement below restored native readiness. The additional recovery copy remains
available. Production routing is unchanged, and the stranded claims remain preserved.

## Native replica retirement and replacement

At 21:19 UTC on September 16, the native operator started instance 4 after a tenant-only
retirement of instance 3. The guarded operation requested a fence for instance 3, removed
cluster ownership from its two PVCs, then removed ownership from its already-terminating Pod.
All three objects, their specifications, and both bound volumes were preserved. No object was
deleted, no volume was forcibly detached, and reconciliation remained enabled. The primary,
healthy native replica, and independent West copy passed role and replay checks before each
ownership change.

CloudNativePG 1.29.2 selects managed Pods and PVCs by their cluster owner. It generates the
next instance number from `latestGeneratedNode`. The live controller created instance 4 on
`nrp-01.laccd.edu`, with separate 40 GiB and 10 GiB West claims. See the
[resource selection](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.29.2/internal/controller/cluster_status.go)
and
[instance creation](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.29.2/internal/controller/cluster_create.go)
source.

At 21:28 UTC, the native cluster reports three of three ready and a healthy state. Both native
replicas stream in quorum mode over TLS 1.3. The replacement uses the existing native
`sslmode=verify-ca` policy. Remote replica clusters continue to use `verify-full`. Instance 4
replayed through `21/E1013678`, matched all 35 device identifiers and names, reached the
captured sensor timestamp, and rejected writes. Source sensor data was 1.3 seconds old. The
primary, healthy native replica, independent West copy, and their original claims retained
their identities and specifications. Verification passed in `verified.json` within the evidence
directory below.

The native manifest retains the fence request for `thingsboard-native-postgres-3`. Its physical
process state is unconfirmed because the node and metrics endpoint are unreachable. Do not
reuse its retained claims or clear the fence until its process stop is verified. This operation
does not prove general failover or repair the failed node. Evidence:
`/tmp/ihv-native-replica-retirement-20260916/`.
