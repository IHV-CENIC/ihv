# ThingsBoard regional PostgreSQL replicas

The Map/ThingsBoard regional recovery task closes under our October 12 acceptance scope.
Regional replication and the October 7 isolated recovery results qualify. Production promotion,
outage, and application routing drills are omitted requirements, not passed tests. No
replacement drill or natural-proof task is required. See the
[acceptance closeout](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/native-regional-and-notebook-closeout-2026-10-12.md).

A real promotion must verify exclusive writer ownership, current data, credentials, replay, and
bounded retention before routing clients. Keep a copy read-only. Verify old-writer shutdown or
storage isolation before promotion. Keep SouthEast expiration drills paused. Preserve its
production claims and `thingsboard-postgres-east-expiry-drill`. Do not generate production WAL
to retest the failed paths.

This closeout does not claim a repaired SouthEast path. Use qualified healthy copies for
recovery. Reopen the held path only for a concrete storage change or required use. The dated
sections below retain historical attempts. See the
[isolated record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/thingsboard-isolated-recovery-2026-10-07.md).

The existing `thingsboard-native-postgres` cluster remains the primary. Its three instances
select Nautilus `us-west` compute and keep their existing West RBD volumes. Local synchronous
replication becomes preferred: PostgreSQL waits for one local replica when available, while the
operator can relax that requirement if replicas become unavailable. Remote replicas are
asynchronous and never enter the local write quorum.

Two separate CloudNativePG clusters copy the primary through authenticated streaming
replication. Both remain in recovery and cannot accept writes.

| Cluster                           | Data and WAL storage class   | Compute region and site                                         |
| --------------------------------- | ---------------------------- | --------------------------------------------------------------- |
| `thingsboard-native-postgres`     | `rook-ceph-block`            | `us-west`                                                       |
| `thingsboard-postgres-east`       | `rook-ceph-block-east`       | `us-east`, outside the `monitoring` profile, `mghpcc` preferred |
| `thingsboard-postgres-south-east` | `rook-ceph-block-south-east` | `us-east`, `gatech`                                             |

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
above 70 percent of its WAL volume, and volume free space below twenty percent. The WAL rule
reads the volume size from the exporter, so it holds 7 GiB on the 10 GiB copies and 14 GiB on
the primary, which keeps 8GB for the hibernated mirrors. Metrics select all instances by
cluster name, so primary changes do not invalidate the scrape configuration.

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

## December 13 South-East and Pacific data mirrors

South-East and Pacific need data mirrors for failover and backup, not running copies. East
keeps its running copy. On December 13 the generator gave `thingsboard-postgres-pacific` and
`thingsboard-postgres-south-east` the annotation `cnpg.io/hibernation: "on"`. CloudNativePG
removed the Pacific Pod at 17:12 UTC and the South-East Pod at 17:34 UTC. Each copy keeps its
40 GiB data and 10 GiB WAL claims on its regional storage class. The Pacific data stops at
position `84/70008980` and the South-East data at `84/7400CDD0`, or a little later. Each
Cluster owns its claims, so deleting a Cluster deletes them. Each deletion needs our approval.

The fresh mirror is the WAL-G archive of the West primary, with its WAL and weekly base
backups. See the [WAL archive](../sensors/thingsboard/k8s/native/README.md#wal-archive) and the
[WAL-G runbook](recovery/walg/README.md). The regional alerts no longer watch the two mirrors.
Their metrics Services stay, and they have no target while the copies are hibernated.

The mirrors stream only. A copy cannot hold a slot on its source. Since December 28, 2026 the
primary keeps 8 GB of WAL (`wal_keep_size: 8GB`) on its 20 GiB WAL volumes. At the December
2026 rate of about 288 segments (4.6 GB) a day, that is about 42 hours. The refresh runs twice
a day, so it streams about 12 hours of WAL. A mirror that falls behind by more than the primary
keeps needs a new base backup from the primary.

Until December 22, 2026 the source cluster of each mirror also named the barman archive of the
West primary. On December 13 Pacific woke for one minute, restored nine segments from that
archive, and streamed again with 0 lag. On December 22 we removed that barman source from
[`regional_postgres.py`](../sensors/thingsboard/regional_postgres.py) and the generated
[`postgres-replicas.yaml`](../sensors/thingsboard/k8s/regional/postgres-replicas.yaml).

The readiness probe of each mirror uses the CloudNativePG `streaming` strategy with a
`maximumLag` of 16Mi. A woken mirror is Ready only when it streams within 16 MiB of the
primary. The CronJob `thingsboard-mirror-refresh` in
[thingsboard-mirror-refresh.yaml](../sensors/thingsboard/k8s/thingsboard-mirror-refresh.yaml)
wakes each mirror twice a day, at 04:40 and 16:40 UTC, waits until it is Ready, and hibernates
it again. It leaves a mirror alone that someone else woke. We apply it with the next failure
runtime move.

From December 28 the refresh wakes only South-East, the regions of `REFRESHED_REGIONS` in
`regional_postgres.py`. The Pacific copy needs WAL segment `0000000B00000090000000CD`, which
the primary removed on December 25, so it cannot catch up. It stays out of the refresh until a
new base backup replaces it, after the NRP repair of `rook-pacific`. That replacement deletes
its claim and needs our approval.

To fail over in South-East or Pacific:

1. To use the mirror itself, set `cnpg.io/hibernation: "off"` on it. It streams from the
   primary if the primary is up and still keeps the WAL that the mirror needs. Before a
   promotion, check that its replay position has reached the position of the primary. If the
   primary is down, the mirror has the data up to its last refresh.
2. To recover data after the last refresh, restore the WAL-G archive of the West primary. See
   [Restore](recovery/walg/README.md#restore) in the WAL-G runbook.
3. To recover a point before December 22, 2026 from the old barman archive, create a new
   cluster in the region. An example name is `thingsboard-postgres-pacific-recovery`. Give it
   the placement, storage class, and database settings of the regional copy. Replace its
   `bootstrap` and `externalClusters` with the barman source below. The East drill cluster
   `thingsboard-wal-drill-east` recovered with the same source on December 7.
4. Before clients use a promoted copy, do the steps in
   [WAL archive after a promotion](../sensors/thingsboard/k8s/native/README.md#wal-archive-after-a-promotion).

The barman source below reads only the old barman objects. They hold no WAL after December 22,
2026, so a recovery from them stops before that date. The source uses the in-tree barman
settings, which CloudNativePG 1.31.0 removes.

```yaml
bootstrap:
  recovery:
    source: thingsboard-archive
    database: thingsboard
    owner: thingsboard
    secret:
      name: thingsboard-native-postgres-app
externalClusters:
  - name: thingsboard-archive
    barmanObjectStore:
      destinationPath: s3://ihv-cenic/IHV/BACKUPS/cnpg-wal/thingsboard-native-postgres
      endpointURL: https://s3-east.nrp-nautilus.io
      serverName: thingsboard-native-postgres
      s3Credentials:
        accessKeyId:
          name: thingsboard-wal-archive-s3
          key: AWS_ACCESS_KEY_ID
        secretAccessKey:
          name: thingsboard-wal-archive-s3
          key: AWS_SECRET_ACCESS_KEY
      wal:
        maxParallel: 2
```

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

## September 17 South East storage diagnosis

The retained source logs from a 24-hour request contain 62 sender timeouts for South East. The
isolated native-instance timeout in that capture is not included in this count. A short
read-only sample passed, but a longer capture reproduced the storage wait. South East spent 35
of 60 receiver samples in `WALSync`. Its last-message age reached 135.9 seconds. East and
Pacific continued receiving. The captured-trace checker returned failure for `WALSync` samples
whose message age exceeded the regional sender's 60-second timeout.

Three disposable Jobs used the production PostgreSQL image, one CPU, and 2 GiB RAM each. Each
mounted a fresh 2 GiB regional RBD claim and a local scratch directory. The probe wrote and
synced three new 16 MiB files per location. It then tested sparse file initialization. No
production WAL files, retention settings, or durability settings changed.

| Placement and storage       | Full-file fsync times, seconds | Sparse-file fsync range, seconds |
| --------------------------- | ------------------------------ | -------------------------------- |
| Rich Gatech, South East RBD | 156.088, 0.585, 108.963        | 0.058–0.065                      |
| BCDC Gatech, South East RBD | 0.439, 148.445, 0.550          | 0.068–0.222                      |
| MGHPCC, East RBD            | 1.810, 1.498, 1.026            | 0.069–0.071                      |

All local scratch full-file syncs finished within 0.035 seconds. During the long regional
syncs, both Gatech probe files had reached 16 MiB. Their processes waited on kernel page or
folio completion. The probe contains no PostgreSQL process or connection to the West writer.

These results demonstrate intermittent file synchronization stalls through South East RBD on
both tested Gatech nodes and fresh volumes. A single old PVC, one node, or the PostgreSQL
replication connection cannot explain all observations. The results do not distinguish Ceph
backend behavior from shared network or block-client behavior. They establish a storage-path
contributor, not a repair or the cause of every historical timeout.

PostgreSQL documents
[sparse WAL initialization](https://www.postgresql.org/docs/16/runtime-config-wal.html#GUC-WAL-INIT-ZERO),
but this small file probe does not qualify that setting for the replica. Keep `fsync`,
full-page writes, WAL initialization, and existing timeout settings unchanged. Validate any
proposed mitigation in an isolated PostgreSQL replica before production use. Continue recovery
testing with healthy independent copies; South East remains unqualified for WAL expiration
drills.

The temporary Rich-only selector was removed with UID and resource-version checks. The
maintained `us-east` and `gatech` constraints remain. Both nodes reproduced the storage stall,
so retaining that diagnostic hostname restriction has no demonstrated benefit. This placement
cleanup is not a storage repair. Preserve all production copies and the existing expiry-drill
copy.

After the selector change, the replacement Pod became ready on Rich. All five remote copies
replayed through source position `22/EA018930`, matched 35 device records and their sampled
hash, and reached the captured sensor timestamp. They remained in recovery. Both South East PVC
UIDs and bound volumes are unchanged. The three disposable Jobs, their claims, and the probe
ConfigMap were removed. This parity pass proves recovery at that observation, not repair of the
intermittent sync stalls.

Evidence is in `/tmp/ihv-southeast-wal-20260917/`: `watch.json`, `watch-verdict.json`, the
three `wal-storage-probe-0917-*.jsonl` files, resource captures, and parity results. The
initial watch script only rejected missing receivers and `WALInitSync`; its zero exit status
did not cover `WALSync`. The corrected trace predicate captures the observed failure
explicitly.

Repository lint and both semantic reviews passed for this diagnosis and placement cleanup. The
storage mitigation and expired-history recovery tests remain open.

## September 17 sparse WAL qualification

An isolated PostgreSQL replica failed the sparse-initialization qualification. With
`wal_init_zero=off`, its receiver still waited in `WALSync` at 123.7 seconds elapsed. It had
neither flushed nor replayed the captured target position, `0/40060C8`. The retained trace
contains 22 samples beyond 60 seconds in that state. Sparse initialization alone does not
remove the observed synchronization failure. Do not deploy this candidate as the South East
mitigation.

Two disposable Jobs used the production PostgreSQL 16.9 image. Each received one CPU, 2 GiB
RAM, and a fresh 2 GiB South East RBD claim. Both ran on BCDC. Database files used local
scratch storage. WAL files used the new regional claims. Neither Job had production credentials
or a connection to the production writer.

The first Job began a standalone comparison with full WAL initialization. Its first two
transaction and WAL-switch cycles took 75.7 and 187.6 seconds. Samples captured both
`WALInitSync` and `WALSync`. The comparison stopped during its third baseline cycle after the
separate replica test failed. The standalone sparse arm and crash-recovery checks did not run.
These partial results are a failure reproduction, not a completed performance comparison.

The second Job connected a local scratch-backed primary to a replica through a Unix socket. The
replica used sparse WAL initialization from startup. Runtime checks confirmed recovery mode,
`fsync=on`, `full_page_writes=on`, and checksums enabled. Both fixture servers retained
synchronous commits. WAL recycling was disabled in the fixtures to exercise new segments. That
fixture setting was not applied to production. The first switch and subsequent insert produced
the retained receiver failure. The test stopped before later switches or the planned
crash-recovery check with the source stopped. No recovery qualification is claimed.

The two tests overlapped on BCDC. This limits performance comparisons between their timings.
The sparse receiver's observed failure still rules out qualification under the tested load. The
earlier independent file probes remain separate evidence for storage-path stalls.

Production manifests, database settings, and claims were not changed. The disposable Jobs,
claims, and ConfigMaps were removed after their logs were captured. Keep all production copies
and the existing expiry-drill copy. Qualify another storage path or replacement with isolated
replication and recovery tests before repeating an expiration drill on South East.

Evidence is in `/tmp/ihv-wal-mitigation-20260917/`. The directory contains both fixture
scripts, resource specifications, Pod placement, PostgreSQL logs, receiver samples, and
`verdict.json`. The verdict records a failed qualification and explicitly marks crash recovery
incomplete.

After cleanup, all five remote copies replayed through source position `22/F901DE08`. They
matched all 35 device records and the sampled hash, and reached the captured sensor timestamp.
They remained in recovery with streaming receivers and checksums enabled. The South East
Cluster retained its UID and complete specification. This parity pass is a current recovery
observation, not a repair of the storage stall. The first cleanup wait timed out while a
fixture Pod terminated. A subsequent API inventory confirmed that all fixture resources were
absent. No forced deletion was used.

## September 17 alternative storage qualification

Neither tested South East alternative qualified. A new CephFS claim failed during bootstrap.
The existing RBD storage class also failed the replay deadline when its client ran at MGHPCC.
Keep production storage and placement unchanged. Do not resume South East expiration drills.

The live storage-class inventory exposes `rook-cephfs-south-east`. It uses the same
`rook-south-east` Ceph cluster as South East RBD, but a different pool and filesystem client.
Thus it is an alternative access path, not an independent regional backend. The
[NRP storage inventory](https://nrp.ai/documentation/userdocs/storage/ceph/) lists both classes
in South East. No shared storage settings were changed.

Three sequentially started fixtures used the production PostgreSQL 16.9 image, one CPU, 2 GiB
RAM, and fresh 2 GiB claims. Each primary used local scratch storage. Each replica placed both
data and WAL on its claim. Primary-to-replica connections used a local Unix socket. No fixture
had production credentials or a connection to the production writer.

The script kept WAL initialization, fsync, full-page writes, synchronous commits, and checksums
enabled. It disabled WAL recycling to exercise new segments. It required durable replay within
60 seconds per cycle. Replacement qualification also required all eight cycles below 10 seconds
and crash recovery with the source stopped. These are separate checks. A completed Job does not
imply that the replacement timing target passed.

| Storage and compute                 | Observed result                                                                                    | Qualification                                             |
| ----------------------------------- | -------------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| South East CephFS on BCDC           | Base backup failed after its local WAL sender timed out                                            | Failed before replay or crash recovery                    |
| East CephFS on BCDC                 | Eight replay cycles completed, maximum 39.4 seconds; crash recovery passed with the source stopped | Functional control passed; 10-second timing target failed |
| South East RBD on MGHPCC service-01 | Six cycles completed; cycle seven remained in `WALInitSync` at 60.84 seconds elapsed               | Replay deadline failed; crash recovery not reached        |

The first CephFS launch could not create its replica directory because the fresh mount had root
ownership and mode 0755. An initialization container set ownership to UID and GID 26 and mode
0770 on that disposable mount only. Both CephFS fixtures then used that preparation step. The
RBD fixture used the existing volume-group configuration without that step.

After the ownership fix, the South East CephFS backup processes waited in
`ceph_mdsc_wait_request`. The source logged a replication timeout at 21:22:03 UTC. The backup
then reported that the WAL-stream connection had closed. This was a storage-path qualification
failure during bootstrap, not a completed WAL-replay test.

The East control restored all eight rows and their combined hash after an immediate replica
shutdown. Its source remained stopped during restart and verification. This proves the tested
process-crash recovery, not power-loss recovery or regional failover. Its slower replay times
also prevent a claim that CephFS met the replacement timing target.

The RBD failure at MGHPCC shows that a Gatech client host is not required to reproduce the
South East stall. It does not isolate the Ceph backend from shared network or client behavior.
The two final fixtures overlapped on different compute nodes. They used different storage
regions and drivers, so their timings are not a controlled performance comparison.

All three Jobs, claims, and ConfigMaps were removed after evidence capture. No Kubernetes
resource was force-deleted. The original Cluster and PVC specifications and UIDs matched for
all 62 existing objects checked. All five remote copies passed a fresh parity check through
source position `23/1085E70`. They matched the device sample and reached the captured sensor
timestamp. This confirms recovery at that observation, not repair of the intermittent failure.

Evidence is in `/tmp/ihv-wal-cephfs-20260917/`: fixture scripts and manifests, storage-class
records, process waits, PostgreSQL logs, `verdict.json`, cleanup, and parity checks. Continue
independent recovery qualification on healthy East and Pacific storage with an isolated writer.
A South East mitigation or replacement remains open.

## October 7 isolated qualification

All five retained copies pass fresh read-only streaming and sampled device identity checks. The
SouthEast expiration hold remains in force. New West, East, and Pacific fixtures use separate
database identities, credentials, and claims. Their smaller history limits apply only to
fixture databases. Production promotion and application routing remain unchanged. See the
[isolated recovery record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/thingsboard-isolated-recovery-2026-10-07.md)
for the qualification state and retained evidence. Retained-history recovery, expired-history
reseeding, credential rotation, and controlled promotion and return pass on the isolated native
fixtures. These results do not qualify production promotion or resolve the SouthEast storage
hold.
