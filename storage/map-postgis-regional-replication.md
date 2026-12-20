# Map PostGIS regional replication

CNPG `map-postgis-west-recovery-20261002` is the active writer on timeline 10 after the
November 16 failover. The
[regional replacements](../map/k8s/postgis-regional-recovery-20261116.yaml) use independent
data and WAL volumes. Stable regional aliases retain their existing TLS identities. The
canonical `map-postgis` Service selects the West writer. On December 18 we archived the claims
of the October 12 copies and of the old West replica `map-postgis-west` to S3, and deleted
those Clusters. See the
[retirement record](../tmp/tasks/dev/pin-owners-1216/README.md#old-map-database-objects-retired-december-18).
We also archived the native claim and the original East and Pacific claims, and deleted them
after their archives passed both checks. See the
[claim record](../tmp/tasks/dev/pin-owners-1216/README.md#retained-claims-without-a-database-december-18).
The legacy client quarantine selects no Pod, and its delete waits for our OK. See the
[November 16 record](../tmp/tasks/k8s/map-replication-recovery-2026-11-16/README.md) for native
history, streaming and metric qualification. The
[October cutover](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-postgis-controlled-cutover.md)
and
[extension rehearsal](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-postgis-extension-rehearsal-2026-10-10.md)
retain their earlier scope.

The Map/ThingsBoard regional recovery task closes under our October 12 acceptance scope.
Qualified regional copies and isolated recovery remain the accepted result. Production
promotion and routing drills are omitted, not passed. A real promotion must verify exclusive
writer ownership, current data, credentials, replay, and retention before changing client
routes. If the old writer's stop or storage isolation is unknown, keep the recovery copy
read-only. Preserve the separate legacy quarantine and history requirements. See the
[acceptance closeout](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/native-regional-and-notebook-closeout-2026-10-12.md).

This database also contains Dagster state and archived ChirpStack records. Preserve every
schema and database in physical copies. The dated sections below retain implementation history.
Their deployment states describe those earlier stages.

## November 16 history and replica recovery

A stale West failover creates timeline 10 while the retained replicas keep timeline 9. The
recovery preserves the current writer and every original PostgreSQL claim. The
[November 16 regional copies](../map/k8s/postgis-regional-recovery-20261116.yaml) use fresh
claims. The October copies stayed fenced and paused until they retired on December 18. The
divergent West instance's claims retain their UIDs, full specs and volumes. Their controller
ownership and discovery labels are removed before native instance 3 creation. Never scale down
to preserve an instance's claims. This operator deletes its PVC group first.

Protected snapshot parts retain both histories. Full archive parsing and native restores
qualify the affected Dagster and ChirpStack schemas. This affected-scope proof does not replace
the earlier complete database recovery qualification. Independent physical copies remain
retained. Every durable heap table in the former primary matches the preserved Pacific source.
Four unlogged standby caches are outside that comparison.

Guarded SQL restores 614 terminal runs and 37,544 event rows. It preserves the newer shared
writer run and tags. Event IDs and data-version pointers are remapped. Independent readback
checks event content, multiplicity, tags, snapshots and terminal history. The existing daemon
purges 715 restored skipped sensor ticks that are already older than seven days. Their full
history remains in the protected exports. No retention settings or active sensor states change.

The archive repair restores 44,483 events and 32,897 uplinks through bounded atomic batches.
Each batch has an independent full-row readback. A direct native JSONB comparison also verifies
original numeric values without a Python number conversion. Source values, quality metadata,
provenance and timestamps are preserved.

The first alias transfer moves managed labels too early. Operator cleanup recreates the six
Service objects, changing their UIDs and ClusterIPs. That identity check remains failed. The
stable DNS names, ports and certificates remain valid. The
[standalone address bridges](../map/k8s/postgis-regional-retained-addresses-20261116.yaml)
restore all six original IPs against the current read-only replicas. Native TLS checks from
STAC verify both DNS and original-IP paths. Keep these bridges until a separate retirement task
confirms that direct-address clients no longer need them.

Use this order for a later alias transfer. A disposable live probe preserves its UID and IP.

1. Keep the source Cluster paused and capture each Service's UID, IP and role.
2. Declare the alias in the destination Cluster's managed service list.
3. Transfer only the controller owner and backend selector.
4. Keep the old cluster label until the destination operator applies its declared spec.
5. Verify UID, IP, ports, endpoint identity and TLS before closing the transfer.

Require native streaming and replay checks for all three replicas before closing recovery. Keep
the West writer and canonical writer Service unchanged. See the
[qualification record](../tmp/tasks/k8s/map-replication-recovery-2026-11-16/README.md).

## Image compatibility

On September 15, a temporary CNPG Cluster initialized an empty database using the exact running
image digest, PostgreSQL UID/GID 70, and the source locale `en_US.utf8`. SQL writes, spatial
reads, and all six requested extensions passed. The probe used fresh West volumes and no
production credentials. The Cluster and both owned PVCs were deleted with a Cluster UID guard;
API checks confirmed their absence. Evidence is in `/tmp/ihv-map-postgis-cnpg-probe/`.

The image is
`postgis/postgis:18-3.6-alpine@sha256:ffcf0c4b904e41b9779f8098007fb5a9484025319c18c70cf8e1bcebb742b9b7`.
It provides PostgreSQL 18.6 and PostGIS 3.6.4 libraries. On October 10, a separate explicit
migration updates core, topology, and Tiger SQL definitions to 3.6.4 in `ihv-cenic` and
`template_postgis`. Full affected-scope restore, rollback, commit, and regional replay pass.
All 80 source spatial and catalog tables retain their complete digests. Existing function
owners and grants, schema and table permissions, database settings, and locale remain
unchanged. Native STAC, spatial, Dagster, and archive reads pass. The encrypted backup uses the
existing recovery identity and versioned private East storage. The later complete logical
recovery also qualifies, as described below. See the
[upgrade record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-postgis-extension-rehearsal-2026-10-10.md).
Do not silently run `ALTER EXTENSION UPDATE` during replication bootstrap.

CNPG accepts compatible custom images with the required PostgreSQL binaries and locale
settings, as described in its
[image requirements](https://cloudnative-pg.io/docs/1.29/container_images/). Successful empty
bootstrap proves image compatibility only. Physical bootstrap and initial replica checks have
since passed, as described below.

From December 7, 2026, the West writer `map-postgis-west-recovery-20261002` runs
[`ihv-map-postgis:18.6-ihv.1`](../map/k8s/Dockerfile.postgis-archive). That image starts from
the same digest and adds the barman-cloud tools for WAL archiving. It keeps the Alpine base,
because musl sorts `en_US.utf8` by bytes and the existing text indexes use that order. The East
and Pacific replicas use the same archive image, Pacific from December 20. Public STAC reads
use the West standby.

## WAL archive

The West writer archives WAL and base backups to
`s3://ihv-cenic/IHV/BACKUPS/cnpg-wal/map-postgis-west-recovery-20261002` on the East S3
endpoint. A ready standby takes each base backup. If no standby is ready, the primary takes it.
The `backup` section has no `retentionPolicy`, because each deletion of an archived object
needs our approval.

The writer keeps only 2 GB of WAL for its copies. From December 16 the East copy also reads
this archive through the `barmanObjectStore` of its writer source, so it can catch up after a
longer outage. After a 26-hour outage it restored 308 segments from the archive. The archive
source only reads. A copy reads the archive Secret only after its instance restarts. The
Pacific copy runs the archive image from December 20. Its writer source in the repository has
the same `barmanObjectStore` from December 20, and we apply it at the copy's next coordinated
restart. Until then it catches up only through streaming.

On December 7 a drill cluster in East recovered from the first base backup, `20261207T185512`.
Its rows matched West in each compared table. The only difference was skipped Dagster sensor
ticks, which West deleted at their age limit of 7 days after the drill's recovery point.

The admission warning of CloudNativePG 1.29.2 says that version 1.31.0 removes in-tree
archiving. Qualify the namespace replacement before an upgrade to 1.31.0. Without a `backup`
section, the archive command succeeds and stores nothing. `IHVMapPostgresWALArchiveFailing`
cannot see that case, because each attempt succeeds. The CronJob
[`ihv-wal-archive-receipt-check`](k8s/wal-archive-receipt-check.yaml) sees it, because it
compares the newest object in the archive path with the last archive time of the primary. The
metric `cnpg_collector_pg_wal_archive_status` with `value="ready"` counts the WAL files that
wait for upload. A hung archive command fails nothing, so `IHVMapPostgresWALArchiveFailing`
also pages when a file waits for ten minutes and the writer archived nothing for 30 minutes.

### WAL archive after a promotion

A promoted regional recovery cluster archives no WAL until these steps are complete:

1. If the cluster runs the base image, change its `imageName` to the West writer image. The
   base image has no barman-cloud tools. This change restarts the instance.
2. Add the `backup` section of the West writer. End its `destinationPath` with the name of the
   promoted cluster, so that its WAL stays apart from the West WAL.
3. Change the `service` filter of `IHVMapPostgresWALArchiveFailing` to the metrics Service of
   the promoted cluster, for example `map-postgis-east-metrics`.
4. Change the entry of the cluster in `WAL_ARCHIVES` of `ihv-wal-archive-receipt-check` to the
   promoted cluster. Use its name, `destinationPath`, and metrics Service.
5. Find the first archived segment in the first `Archived WAL file` message of the primary log.
6. Run `CHECKPOINT` on each instance. Then make sure that `redo_wal_file` in
   `pg_control_checkpoint()` is the first archived segment or a later one.
7. Take the first base backup. A base backup that begins before the first archived segment
   cannot start a restore.

## Complete logical recovery

A complete shared-database logical backup must preserve Map, Dagster, authentication, and
archived ChirpStack data. Retain roles, owners, grants, settings, and large objects. Preserve
unfiltered extension-table rows in addition to the normal dump. Compare full source table
fingerprints from the exported snapshot with the restored data. An affected-scope PostGIS
restore does not qualify this gate.

The October 11
[complete recovery record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-sequence-complete-recovery-2026-10-11.md)
qualifies the retained encrypted backup and final native restore. Full private East readback
and decryption pass. All 107 stored tables, including 24 PgSTAC tables, retain their full
counts and digests. All 42 sequence states, catalogs, owners, grants, settings, role passwords,
and large objects match. Native Map, STAC, authentication, Dagster, and archived ChirpStack
checks pass. All four restore containers exit zero and stop cleanly. Temporary fixtures are
absent. This qualifies the retained snapshot, not all later writes.

The
[earlier capture](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-complete-logical-recovery-2026-10-10.md)
keeps its timeout outcome. No unchanged retry is required. Existing namespace Secrets and the
recovery identity remain in use. A real promotion still requires current-data and exclusive
writer checks before routing clients.

## TLS prerequisites

[Certificate resources](../map/k8s/postgis-regional-certificates.yaml) define a private CA and
a separate `streaming_replica` client certificate. All Issuers and Certificates belong to
`ihv-cenic`. They require no ClusterIssuer or administrator setup. The source server
certificate `map-postgis-native-server` served the StatefulSet `map-postgis`. We deleted both
on December 18, and each recovery Cluster has its own server certificate.

On September 15, the deployment created these resources after the full gate passed. The gate
included 3,727 main tests and 144 Dagster tests. All three Certificates became Ready.
Public-certificate checks verified the CA chain, validity, server DNS names, client identity,
and key usages.

The initial server and client certificates expire at `2026-12-14T07:20:28Z`. The initial CA
certificate expires at `2028-09-14T07:20:27Z`. The evidence file contains public certificate
metadata: `/tmp/ihv-map-postgis-tls/certificate-verification.json`. This deployment provides
TLS identities. Source TLS and reload monitoring are now deployed. Regional replicas and
failover remain pending.

The deleted server certificate covered the `map-postgis` Service names. The client certificate
permits client authentication only. Leaf certificates last ninety days and renew thirty days
before expiry with new keys. The CA lasts two years, renews six months before expiry, and keeps
its key during certificate renewal. This is not a CA key-rotation procedure.

These resources do not mount certificates, change PostgreSQL authentication, enable replicas,
or change routing. Source integration now uses certificate reload and expiry monitoring after
the isolated rotation rehearsal. Preserve existing application credentials and connection
behavior. The [cert-manager CA documentation](https://cert-manager.io/docs/configuration/ca/)
explains that CA rotation and trust distribution need separate operational work.

### Certificate health probe prototype

A scratch certificate health probe passed thirteen local TCP/TLS tests, strict Mypy, and Ruff.
It rejects expired, untrusted, wrong-host, and near-expiry certificates. It also rejects TLS
refusal and sends no database startup message or credentials.

A disposable cluster Pod then verified the existing ThingsBoard server certificate, including
trust, hostname, and more than twenty-one days of remaining validity. Cleanup used UID guards
and confirmed Pod and ConfigMap absence. Evidence and draft code are in
`/tmp/ihv-map-postgis-source-tls/`. The probe follows PostgreSQL's
[documented SSL negotiation](https://www.postgresql.org/docs/18/protocol-flow.html#PROTOCOL-FLOW-SSL).
The reload service uses local peer authentication and checks every thirty seconds. The probe
checks both reload health and the served certificate. Guarded role setup checks the source
identity and writer state. It rejects unowned or changed roles and rolls back partial setup.

The cluster image build passed. Both code reviews found no blocker for the isolated rehearsal.
The full gate passed 3,754 main tests and 144 Dagster tests. The rehearsal verified application
passwords, client-certificate replication, rejected access, and certificate reload. Six writes
succeeded during the rotation check. The server start time did not change, and no container
restarted. This isolated rehearsal did not create production replicas or prove failover.

The image is
`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-postgres-tls@sha256:b52356b4cf5f32bc65a218bd4d3f161ad07bcc3e337c7d2e3aa9564bdbdb7c4a`.
Evidence is in `/tmp/ihv-map-postgis-tls-rehearsal/verification.json` and the adjacent before,
rotation, and after reports. UID-guarded cleanup removed all rehearsal resources and verified
their absence.

The first combined authentication check had an unexpected connection failure. A focused check
and both complete checks then passed. The initial cause was not captured. Preserve this result
as a watch-only note and capture diagnostics if it recurs.

Source TLS and the reload service are live. The WAL limits and new roles are in place. The full
gate passed 3,756 main tests and 144 Dagster tests. Live checks verified the same database
identity, encrypted application access, writes, PostGIS, and reload health. The manual monitor
job passed. The first scheduled check also passed at the 08:45 UTC slot on September 15. Its
controller-created Job completed and verified the certificate and reload health. Evidence is in
`/tmp/ihv-map-postgis-integration-review/scheduled-monitor-job.json`. Regional replicas and
failover remain pending.

The deployed source uses `wal_keep_size=2GB` and `max_slot_wal_keep_size=4GB`. It has no
replication slots yet. The monitor checks every fifteen minutes and alerts after thirty minutes
without success. It checks a twenty-one-day certificate lifetime and reload health without
private keys or database credentials. Evidence is in
`/tmp/ihv-map-postgis-integration-review/deployment-proof.json` and the adjacent source and
monitor reports. The source retained system identifier `7636818931317841955`.

The existing `gp-engine.usd.edu` exclusion is now tracked in the node registry. Its original
incident evidence still needs review. This preserves the prior scheduling policy.

## Regional storage I/O

On September 15 UTC, two empty CNPG probes used the same pinned image and separate regional
data and WAL claims. Both passed spatial writes, a checkpoint, and readback through a new
connection with `fsync` and synchronous commit enabled.

| Storage class             | Ceph backend   | Compute node                | NRP compute region |
| ------------------------- | -------------- | --------------------------- | ------------------ |
| `rook-ceph-block-east`    | `rook-east`    | `service-01.nrp.mghpcc.org` | `us-east`          |
| `rook-ceph-block-pacific` | `rook-pacific` | `fiona.its.hawaii.edu`      | `pacific`          |

Each probe used two fresh 2 GiB claims and referenced no production data or credentials. Checks
verified the running image, node, claim ownership, and a database identity different from
production. Cleanup used Cluster UID preconditions and foreground deletion. API checks
confirmed that both Clusters and all four owned claims were absent.

Evidence is in `/tmp/ihv-map-postgis-regional-io/`. These results prove basic database I/O at
the tested locations. They do not prove production-scale performance, replication, outage
tolerance, or failover.

## Replica definitions

East and Pacific replica definitions now use the source database and owner, `ihv-cenic`. They
require a shared application Secret that matches the existing source credentials. Create this
Secret from the source Secret without logging or storing its private values in files. Verify
credential equality before bootstrap and every promotion. Keep both Secrets synchronized during
credential rotation. CNPG preserves roles during recovery. After promotion, its
application-secret handler sets the existing owner's password without changing role privileges.
This follows the CNPG 1.29.2 implementation. Promotion still requires a live rehearsal. The
deployment created both Clusters. Physical bootstrap and initial parity checks passed. Failover
remains pending.

See the [current replica definitions](../map/k8s/postgis-regional-recovery-20261116.yaml) and
the [CNPG replica guidance](https://cloudnative-pg.io/docs/1.29/replica_cluster/). The
versioned
[credential handler](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.29.2/internal/management/controller/instance_controller.go)
provides the password behavior above.

## Initial deployment

The deployment created East and Pacific replica Clusters. Kubernetes bound their data and WAL
claims to separate regional storage classes. Physical bootstrap and initial parity checks have
since passed. Failover remains unverified. The full gate passed 3,757 main tests and 144
Dagster tests before deployment. Both reviews passed after the script gained command deadlines
and PVC collision checks. East Pod admission then rejected a storage-node toleration. Removing
that setting passed Pod admission and allowed scheduling on the East node. The corrected
manifest has a regression check. The source remains the West writer with its existing endpoint
and data claim.

Evidence is in `/tmp/ihv-map-postgis-replicas/`. East scheduled on `service-02.nrp.mghpcc.org`,
and Pacific scheduled on `fiona.its.hawaii.edu`. The rejected East Job never created a Pod.
Cleanup removed only that Job with a UID guard after updating the Cluster. The operator then
created the replacement Job. All data claims remain in place.

## Replica monitoring

Map replica monitoring checks each regional target, replay lag, WAL receivers, WAL size, and
volume space. It also checks for missing database metrics and an unexpected writer in either
replica region. The volume check covers the West source data claim and both regional data and
WAL claims. The native West source has no CNPG metrics endpoint. Its certificate monitor does
not measure replication or WAL size. The metrics Services and ServiceMonitor now exist. Alert
rules are deployed. Live checks passed for five metric families and all seven expressions.
Prometheus loaded all seven rules with healthy, inactive evaluations.

The resources are in `map/k8s/postgis-regional-monitoring.yaml` and
`map/k8s/postgis-regional-alerts.yaml`. Fifteen focused checks passed, including Prometheus
rule tests for failure, recovery, missing metrics, and unrelated volumes. Server admission
accepted all four resources. The full gate passed 3,772 main tests and 144 Dagster tests after
the missing WAL-size metric fix. Both reviews passed. Prometheus discovered both targets. After
the metrics role reached both replicas, live database metrics and alert expressions passed. The
seven alert rules are deployed. Evidence is in `/tmp/ihv-map-postgis-monitoring/`.

## Initial replica verification

Both physical backups completed on September 15 at 09:33:32 UTC. Both standbys passed initial
verification. Checks matched database identity, binaries, both database catalogs, all 44
boundaries, and two samples of 100 archived sensor records. Both standbys replayed beyond the
captured West position and rejected writes. Existing application credentials worked over
encrypted loopback connections, and wrong passwords failed. This does not verify the canonical
application endpoint's certificate trust after failover.

Live monitoring found a missing CNPG metrics role in the native source. The guarded SQL script
now installed the restricted role with pg_monitor membership and no password. Both replicas
received the role and expose database metrics. Focused tests verify monitor access and reject
writes, role escalation, extra grants, and unsafe targets. Both reviews passed. The full gate
passed 3,773 main tests and 144 Dagster tests. Deployment and live metric evidence is in
`/tmp/ihv-map-postgis-metrics-role/` and `/tmp/ihv-map-postgis-monitoring/`.

Evidence is in `/tmp/ihv-map-postgis-replicas/initial-parity.json` and
`application-auth-proof.json` in the same directory. The guarded role script is
`map/k8s/postgis-metrics-role.sql`. It follows the
[CNPG 1.29.2 role setup](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.29.2/pkg/management/postgres/metrics_exporter_role.go).
The role must originate on the writable source and reach standbys through replication.

## Short replica disconnection test

On September 15, a tenant NetworkPolicy blocked both replicas from the West source. Fresh
connection attempts failed, and both replay positions stayed fixed. West committed three test
records during 21.85 seconds of verified disconnection. After policy removal, both replicas
resumed streaming and received all three records. Their database identities and read-only roles
remained correct. All three Pod UIDs stayed unchanged.

Cleanup verified removal of the temporary policy and test table from all three databases. The
loopback kubectl proxy was stopped. The Python client initially rejected a certificate
extension before any cluster mutation. The proxy retained kubectl's upstream TLS verification.
Both independent reviews passed before the test ran. Evidence is in
`/tmp/ihv-map-postgis-outage/completed.json` and `cleanup-status.json` in the same directory.

This proves short mirror disconnection and catch-up. Extended outages, expired-history
reseeding, writer fencing, promotion, and failback remain unverified.

## Native source metrics

The native source metrics retired with the native `map-postgis` StatefulSet. On December 18,
2026, we removed `map/postgres/postgres_source_metrics.py`, the metrics route of the TLS
sidecar, and `map/k8s/postgis-source-monitoring.yaml`. The `IHVMapPostgresMultipleWriters`
alert now reads only the regional Clusters. The text below is the history of the native source.

The West sidecar included a cached `/metrics` route for WAL bytes, recovery state, and both
expected replication senders. It reports sender connectivity and known replay lag in bytes. A
separate worker collects read-only observations through the existing local peer identity.
Database statements have a five-second limit. Failed or stale observations return HTTP 503
without exposing connection details. Certificate checks use a separate worker.

The source collector and discovery are deployed. The integration gate passed 3,793 main tests
and 144 Dagster tests. Both reviews and the cluster image build passed. The controlled rollout
preserved database identity and the existing storage claim. A write transaction, TLS health,
replica catch-up, and the certificate monitor Job passed. Live checks verified five fresh
metric families and six healthy alert expressions. All six source alert rules are deployed.
Prometheus loaded all six source rules with healthy, inactive evaluations.

The first parity query after restart exceeded its fifteen-second statement limit. The recheck
passed. This is recovery evidence, not proof of the timeout's cause. Keep it as a watch-only
note and capture query timing and wait events if it recurs. Evidence is in
`/tmp/ihv-map-source-monitoring/`. Source discovery and alert definitions were in
`map/k8s/postgis-source-monitoring.yaml`.

## Isolated recovery rehearsal

A disposable West/East pair now exists under the `map-postgis-recovery` prefix. It uses
dedicated twelve-GiB regional claims, credentials, and Services. It mounts no production data
claims. Both server certificates cover the fixture writer Service, so later routing checks can
verify the same TLS name before and after promotion. The fixture uses the production PostgreSQL
image and two-GiB WAL retention with a four-GiB slot limit.

Server admission and both setup reviews passed. West must pass certificate-authenticated
replication access and prove a fresh, non-production database identity before East is created.
Creation requests and resource UIDs are journaled in `/tmp/ihv-map-recovery-rehearsal/`. Both
claims are bound. West passed TLS replication access and exposed a fresh database identity.
East bootstrap and initial parity passed. Three writes through the canonical fixture TLS
Service reached East beyond the captured source position. East rejected writes with
SQLSTATE 25006. Both databases have the same fresh identity, distinct from production. The
first West Service check failed, then a repeated check passed. Preserve that trace as
watch-only evidence. Review each recovery step and ownership-guarded cleanup before execution.

The isolated expiration drill passed after 136 committed writes and WAL switches. It kept the
two-GiB WAL retention setting and four-GiB slot limit. After connection settings were restored,
PostgreSQL reported that segment `000000010000000000000003` had been removed. The stale East
copy remained read-only with its original three records.

Both reviews passed for expiration and conditional replacement creation. The replacement used a
new East claim and physical bootstrap from West. All 139 records matched by count and digest,
and replay passed the captured West position. The replacement initially streamed in recovery
mode. Three separate volume identities were verified. The stale copy remains preserved.

Evidence is in `expiry-completed.json` and `reseed-parity.json` under
`/tmp/ihv-map-recovery-rehearsal/`. These results prove the disposable fixture's expiration and
fresh-copy recovery.

Controlled fixture promotion also passed. The guard refused promotion while West was active and
when an injected observation timeout made its state unknown. The timeout injection does not
prove behavior during an actual network partition. West then stopped cleanly with exit code
zero. Its bare Pod cannot restart the database container. East replayed the shutdown checkpoint
before promotion. The fixture writer Service switched to East, and a write through the
canonical TLS endpoint passed. All 141 records matched. The controlled switch took 30.43
seconds. Evidence is in `promotion-completed.json` in the same directory.

A fresh West copy then bootstrapped from the active East writer on a new West RBD claim. All
141 records matched, and West replayed through East position `0/8F000060`. West remains
read-only and streaming. East still owns the fixture writer Service. Both bootstrap reviews and
server admission passed. Evidence is in `return-parity.json` in the same directory.

Controlled return to West passed in 27.40 seconds. East stopped cleanly with exit code zero,
and West replayed shutdown checkpoint `0/8F002A20` before promotion. The canonical writer
Service switched to West. A TLS write passed, and all 143 records matched. The former East
writer remains stopped. Evidence is in `failback-completed.json` in the same directory.

The first return attempt timed out at its first read-only Pod lookup, before any mutation. A
bounded TCP comparison found that the default route through `utun420` timed out, while a
connection bound to the local network address succeeded. A temporary loopback relay restored
API access without terminating TLS or changing credentials. The task kubeconfig preserves
certificate verification against the original API identity. Preserve
`failback-api-timeout.log`.

A fresh East standby then bootstrapped from West on a new East RBD claim. All 143 records
matched, and East replayed through West position `0/91000060`. East is read-only and streaming.
The fixture writer Service still selects West. Both bootstrap reviews and server admission
passed. Evidence is in `east-return-parity.json`. All previous fixture claims remain preserved.

The actual replication-link partition test passed. The temporary policy selected only the owned
East-return Pod and blocked fresh connections to West. West committed three writes while East
replay stayed fixed for 19.40 seconds. The promotion guard refused the observed live writer.
East remained read-only. After policy removal, East caught up, and the test table was removed
from both copies. All 143 retained records still matched at West position `0/91036AF8`. Both
Pod identities stayed unchanged. Evidence is in `partition/completed.json` and
`partition/final-parity.log` in the same directory.

This test retained control-plane access. It does not prove fencing when writer observations are
unavailable. Production fencing and outage recovery remain separate requirements.

Ownership-guarded cleanup passed after final parity. All 21 owned resources and generated
certificate requests are gone. Each deletion used a UID precondition. Pods stopped before claim
removal, and the borrowed production CA and Issuer were preserved. Both temporary API relays
stopped, and the private task kubeconfig was removed. Evidence is in `cleanup-completed.json`,
`post-cleanup-resource-names.txt`, and `local-cleanup.json`.

The disposable rehearsal is complete. The checkpoint states described above are historical.
Production reseeding, writer fencing, promotion, and failback remain open.

## Regional serving certificates

The deployed regional certificate configuration covers the existing writer hostname and each
CNPG regional Service name. It uses new Secret names to preserve CNPG-generated credentials.
Both replicas reference server identities signed by the existing namespace-owned Map CA. Their
client trust and replication identity use the existing `streaming_replica` certificate. Reload
labels cover renewed Secrets.

Apply the [regional server certificates](../map/k8s/postgis-regional-server-certificates.yaml)
and wait for readiness before changing Cluster certificate references. The
[CNPG 1.29 certificate guide](https://cloudnative-pg.io/docs/1.29/certificates/) permits
cert-manager Secrets for both server certificate and CA references. The CA key is `ca.crt`. The
existing replication Secret contains this key.

East was activated and verified before Pacific. Both targets passed TLS verification for
`map-postgis.ihv-cenic.svc` with explicit target addresses and the source's trusted CA. Wrong
hostnames and passwords were rejected. Read-write transaction requests were rejected during
recovery. Certificate-authenticated replication connections passed `IDENTIFY_SYSTEM` over TCP.
Those probes connected each target to itself, so they prove authentication rather than
cross-region reparenting. Both targets remained read-only and streaming with unchanged Pod
UIDs. Catalogs, boundaries, sensor samples, storage identities, and shared-position parity
passed. Five metric families and seven healthy alert expressions passed after rollout.

The full gate passed 3,795 main tests and 144 Dagster tests. Both reviews passed. The initial
East local inspection used the wrong peer role and stopped before activation. The corrected
inspection used `postgres` locally while application checks retained password authentication.
The verifier also corrected the expected read-write transaction rejection to SQLSTATE `0A000`.
Evidence is in `/tmp/ihv-map-regional-serving-tls/`, including each regional live proof and
`final-data-parity.json`. No application routing or promotion changed. Certificate renewal,
promotion and failback still require tests. Controlled production fencing and Pacific
reparenting rehearsal is recorded below. The reverse East-from-Pacific rehearsal is also
recorded below.

## Persistent native writer guard

The native `map-postgis` StatefulSet retired on December 18, 2026. On the same day we removed
the guard scripts from `map/postgres/writer_guard/` and from the operations image. Git history
keeps them. The rest of this section describes the guard as it ran.

The writer guard `map/postgres/writer_guard/start.sh` wrapped the existing PostgreSQL image
entrypoint. The StatefulSet copies the guard from the pinned operations image. The fence path
is `/var/lib/postgresql/.ihv-writer-fenced`, on the data claim but outside `PGDATA`. This keeps
the marker with the former writer without copying it through physical database replication. Any
marker object blocks startup, including a dangling symlink. A held process stays held if the
marker disappears. A deliberate restart is required to resume. Readiness stays false while
fenced. Liveness stays healthy to avoid restart loops.

The guard has no remote dependency. It does not stop a running database and does not prove that
an unreachable writer is fenced. Promotion still requires a durable marker, verified clean
shutdown, matching database and resource identities, and checkpoint replay on the target. Do
not clear a former writer's marker before reconciliation. Twelve focused checks passed for the
guard and native TLS integration. The full gate passed 3,805 main tests and 144 Dagster tests.

The disposable West rehearsal passed on September 15. The fence survived a container restart
and a Pod replacement. PostgreSQL stayed cleanly stopped at checkpoint `0/4409828`, with the
same system identifier. Removing the marker did not start PostgreSQL. An explicit Pod restart
restored all three synthetic records and accepted a fourth record. No production data was used.
Evidence is in `/tmp/ihv-map-writer-guard/rehearsal-completed.json`. Cleanup verified removal
of all four owned resources by UID and checked for other PVC consumers. The temporary API proxy
stopped. Production remained healthy with its original Pod UID.

The first attempt stopped during preflight because shortened fixture liveness timings restarted
PostgreSQL during initialization. Kubernetes events confirmed the probe-triggered restart. No
fence or synthetic records existed yet. The fixture template now preserves native probe
timings. The later Pod replacements used those timings, but fresh-volume initialization was not
repeated. The production rollout passed on September 15. The replacement West Pod is
`20e32e20-92ea-4576-8f80-5d539e0d2b0d` on `exp-19-09.sdsc.optiputer.net`. Database identity,
the existing data claim, and Service routing stayed unchanged. Both guard probes passed with
PostgreSQL running and no fence marker. Both regional replicas passed retained-data parity,
canonical TLS, rejected-credential, read-only streaming, and catch-up checks. Source TLS health
passed. Regional monitoring passed five metric families and seven alert expressions after
reconnection. The first monitoring check observed a disconnected sample during the restart.

The rollout verifier initially stopped because Kubernetes supplied ConfigMap
`defaultMode: 420`. Read-only verification resumed with that default included. The rollout was
not reapplied. Evidence is in `/tmp/ihv-map-writer-guard/rollout-completed.json` and the
post-rollout logs. This proves normal startup with the guard. Production fencing, promotion,
and failback remain pending.

## Regional replication source changes

Both maintained Cluster manifests now include the other region as an alternate external source.
Peer connections use the region's `-rw` Service and full TLS hostname verification. Normal
replication still follows native West. Adding an alternate source does not promote any database
or change application routing.

CloudNativePG 1.29 supports
[cascading replica clusters](https://cloudnative-pg.io/docs/1.29/replica_cluster/). Both
alternate definitions were deployed on September 15. Pacific followed East in 12.31 seconds and
returned to West in 10.97 seconds. These times include verification, not application failover.
The receiver reported each expected upstream, and the matching sender connection was streaming.
East's connection to Pacific was asynchronous. Both replicas stayed read-only, and Pacific
retained its Pod and both PVC identities. Pacific replayed a captured West position in each
phase. Retained-data parity passed in both phases.

The rehearsal guards require East to remain configured for West and actively stream from West.
This prevents an existing reverse connection from creating a replication cycle. Four focused
checks, both reviews, and the full gate passed: 3,806 main tests and 144 Dagster tests.
Evidence is in `/tmp/ihv-map-reparent/`. Final regional monitoring passed five metric families
and seven alert expressions. Source monitoring passed five fresh metric families and six alert
expressions. Its first check still showed Pacific disconnected before the next metrics refresh.
Production promotion and failback remain pending.

The reverse rehearsal also passed on September 15. East followed Pacific in 11.97 seconds and
returned to West in 11.68 seconds. The actual receiver and sender matched each expected path,
and East replayed a captured West position. Both replicas stayed read-only. East retained its
Pod and both PVC identities. Pacific's sender connection to East was asynchronous. Parity
passed in both phases. Final source and regional monitoring checks passed. Both reviews cleared
the generalized rehearsal script. Evidence is in `/tmp/ihv-map-reparent-reverse/`. These tests
prove source changes in both directions, not database promotion or failback after new writes on
a promoted database.

## Controlled production writer fencing

The reachable West writer passed a controlled fence and release on September 15. An owned
persistent marker held PostgreSQL after a clean fast shutdown. Both regional replicas replayed
beyond shutdown checkpoint `D/F5038A38` on timeline `1`. While held, readiness failed and
liveness succeeded. The clean checkpoint remained unchanged.

Release verified the source identity, original timeline, unchanged routing, and both read-only
replicas before removing the owned marker. An explicit container restart resumed West. Database
identity, Pod, PVC, and Service routing stayed unchanged. A read-write transaction opened
successfully after release. Both replicas passed retained-data parity before and after the
test. Source TLS health passed. Final source and regional monitoring checks passed after
metrics refreshed. Initial checks still reported disconnected replicas during the refresh.
Evidence is in `/tmp/ihv-map-production-fence/`.

Both reviews passed after adding a guarded abort-release path for incomplete checkpoint checks.
That path still requires reachable replicas to prove read-only state. It was not needed in this
successful test. This test proves fencing with the writer and control plane reachable. It does
not prove fencing of an unreachable writer, promotion, or failback after divergent writes. Keep
recovery read-only when exclusive writer ownership cannot be proved.

## Fresh West return copy

This section is the history of the old West replica `map-postgis-west`. On December 18 we
archived its two claims to S3 and deleted it. See the
[retirement record](../tmp/tasks/dev/pin-owners-1216/README.md#old-map-database-objects-retired-december-18).

The verified West replica provided a separate return copy for controlled failback. It used new
50-GiB data and 10-GiB WAL claims on West RBD storage. It started read-only from the native
writer of that time. The original `map-postgis-data` claim and writer stayed unchanged. Peer
source definitions allowed later replay from East or Pacific.

The bundle held a namespace-owned Certificate, Cluster, and metrics Service. We created the
Certificate and waited for Ready before we created the Cluster. We waited for verified
bootstrap before we extended the live alert rules to require the West metrics target. The
maintained rules now cover West, East, and Pacific. Initial copies and metrics do not prove
readiness for promotion. Verify database identity, schema and data parity, TLS, replay, and
monitoring first. Preserve the old West copy until promotion and failback have passed.

The Certificate became Ready and the Cluster was created on September 15. Both new claims are
bound on `rook-ceph-block`. The bootstrap Job completed on `cph-blade16.humboldt.edu`. The
ready database Pod runs on `cph-blade12.humboldt.edu`. The native writer, its claim, and
Service routing stayed unchanged. Fifty-six focused checks and both reviews passed. The full
gate passed 3,835 main tests and 144 Dagster tests. Evidence is in
`/tmp/ihv-map-west-replica/`.

The reviewed post-copy verifier passed owned-claim, image, database identity, replay, and
catalog/sample-data parity checks. TLS succeeded with the canonical hostname. Incorrect
hostnames, incorrect passwords, and read-write transactions were rejected. The first sample
query hit its 15-second statement timeout. The unchanged query and full verifier then passed.
This proves recovery, not the cause of the initial delay. Retain the timeout log for a natural
recurrence before changing query limits or database settings.

Guarded monitoring activation created the West metrics Service and installed the three-region
alert rules after fresh identity and read-only checks. Five metric families passed freshness
and value checks for all three regions. Prometheus loaded the exact seven maintained alert
expressions, and every rule evaluated successfully with no active alert. Initial checks ran
before target discovery and the first rule evaluation completed. The final verifier passed.

East and Pacific now have deployed external-source definitions for the new West cluster's
`map-postgis-west-rw` endpoint. The definitions retain full TLS hostname verification and the
existing replication identity. The guarded deployment preserved both active sources and the
canonical writer Service. Live SQL checks confirm both replicas remain read-only and stream
from the native writer. Verify actual reparenting separately after the new West copy is ready.

### Verified paths through the new West copy

All four additional source-change pairs passed on September 15. Each follower returned to the
native writer before the next pair started. All eight phases verified actual sender/receiver
connections, replay, read-only state, unchanged follower Pod/PVCs, and canonical Service
identity and routing. Catalog and sampled-data parity passed after every phase. Final source
and regional monitoring passed. Both script reviews passed. Evidence is in
`/tmp/ihv-map-west-reparent/`.

| Follower      | Temporary source | Switch time   | Return to native |
| ------------- | ---------------- | ------------- | ---------------- |
| East          | New West copy    | 13.68 seconds | 12.39 seconds    |
| Pacific       | New West copy    | 12.54 seconds | 12.47 seconds    |
| New West copy | East             | 13.28 seconds | 11.94 seconds    |
| New West copy | Pacific          | 13.09 seconds | 12.26 seconds    |

These checks prove replication paths and sampled parity. They do not prove production promotion
or application failover.

### Monitoring before production promotion

The maintained metrics Services now declare `ihv_expected_role: standby`. The ServiceMonitor
copies that label to samples with `spec.targetLabels`. During a guarded promotion, set the
selected Service role to `writer` only after exclusive writer ownership is proven. A label does
not change the database role, fence a writer, or change routing.

The rules detect a writable standby, a missing or invalid expected role, and an expected writer
that remains read-only. A separate rule detects multiple writable databases, including the
native writer, regardless of expected-role labels. Missing targets and database metrics, replay
lag, stopped receivers, and low storage remain covered. The native writer is the expected
writer while all three regional Service roles are `standby`.

Sixty-five focused checks passed, including approved promotion and concurrent writers. The full
gate passed 3,856 main tests and 144 Dagster tests. Both reviews passed after removing a stray
selector field and adding an exact discovery-selector regression. The guarded rollout installed
Service labels and ServiceMonitor propagation first. Fresh role samples passed for all three
regions before the new rules were installed. Final verification passed five metric families
across all three replicas, fresh native-writer metrics, and all ten loaded alert expressions.
No database roles or writer routing changed. Evidence is in `/tmp/ihv-map-role-monitoring/`.

The native writer retired on December 18, with its writer guard, its restart and reload-health
CronJobs, and its native source metrics. Keep monitoring for the active writer, remaining
standbys, replay lag, and storage capacity throughout promotion and return to West.

### Certificate monitoring across writer changes

The maintained health bundle separates two checks. `map-postgis-tls-health` verifies the
certificate served by `map-postgis.ihv-cenic.svc`, including trust, hostname, and
twenty-one-day remaining validity. It no longer calls the native-only reload endpoint.
`map-postgis-native-reload-health` checks reload freshness through the native metrics Service.
Both run every fifteen minutes with a three-minute Job deadline. The native check mounts no
credentials. Both have failed-run and thirty-minute last-success alert coverage. On December
18, 2026 we removed the suspended `map-postgis-native-reload-health` CronJob and its alert
coverage, because the native StatefulSet retired. `map-postgis-tls-health` stays.

The split is deployed. The owned native verification Job passed before the combined check was
changed. The canonical certificate verification Job then passed. Both CronJobs recorded fresh
last-success times. Loaded failed-run and last-success rules match the maintained expressions,
and neither check has an active failure or stale-success alert. Database identities, roles, and
canonical routing stayed unchanged. Forty-six focused checks, both reviews, and the full gate
passed: 3,857 main tests and 144 Dagster tests. Evidence is in `/tmp/ihv-map-health-split/`.
Both controller-created Jobs for the September 15, 13:45 UTC slot passed and refreshed
last-success times.

An older 13:15 UTC Job exceeded its one-minute deadline while waiting for its image. Pod events
show the pull took 61 seconds including queueing, with the container starting after the
deadline. The maintained Job limit is now three minutes to allow startup time. Socket timeouts
remain five seconds. The increased limit is deployed, and both new owned verification Jobs
passed with a 180-second total deadline. Both controller-created Jobs at 14:00 UTC also passed
with that limit and refreshed their scheduled success times. Twenty-seven focused checks, both
reviews, and the full gate passed: 3,857 main tests and 144 Dagster tests. Database roles and
routing stayed unchanged. Evidence is in
`/tmp/ihv-map-health-split/old-deadline-pod-events.json`.

Keep the native check active while the native writer remains in use. Suspend it only after that
writer is durably fenced and deliberately retired. Canonical certificate checks must remain
active throughout writer changes. Native source metric retirement remains a separate step. The
canonical TLS health Job now prefers West compute but can run in another region. Its hostname
exclusions remain required. The suspended native reload check stays pinned to West because it
targets only the retired native source. A regional promotion still needs a live certificate
check against the routed writer.

### Routing and checkpoint requirements for promotion

Live Pod inspection found different named database ports: `postgres` on the native Pod and
`postgresql` on CNPG Pods. Change the canonical Service selector and database target port
together during cutover. Numeric target port `5432` works with both layouts. Verify the
resolved endpoint and an authenticated write through the canonical hostname before accepting
application routing.

For a controlled CNPG-to-CNPG return, set the new primary and promotion token together, using
the former primary's demotion token. The operator checks database identity, timeline, and
checkpoint replay before promotion. See the
[CNPG 1.29 promotion procedure](https://cloudnative-pg.io/docs/1.29/replica_cluster/#promoting-a-replica-to-a-primary-cluster).
The initial native-to-CNPG transition has no operator-generated demotion token. It requires its
own verified persistent fence, clean shutdown, and checkpoint replay evidence. Never release
the native fence after another database has accepted writes on a new timeline.

The
[controlled cutover procedure](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-postgis-controlled-cutover.md)
now records the exact phase order and recovery boundaries. Read-only preflight passed all three
replicas and the live STAC collection/search and sensor readiness checks. The procedure and
adapted fence helper are prepared. Production role and routing changes have not started.

### Application identity before promotion

Inspection of CloudNativePG tag `v1.29.2`, commit `94ee3117858765c77d0dbfde381a037944a48a64`,
found password-only application-user reconciliation. The inspected
[credential path](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.29.2/internal/management/controller/instance_controller.go#L1308)
updates the password from the application Secret. The
[initialization path](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.29.2/pkg/management/postgres/initdb.go#L316)
skips role creation when the role already exists. This source inspection does not prove runtime
behavior after promotion. Verify the existing owner's login, superuser, replication flags, and
password after promotion before routing application writes. Keep the shared application Secret.

## Remaining implementation

Source TLS, guarded roles, and bounded WAL retention are deployed. Preserve the existing
application owner and all current schemas.

Set bounded WAL retention before adding slots. Use asynchronous regional copies so an
unavailable mirror cannot block healthy source writes. Keep the existing West data claim.
Verify independent storage, matching binaries, source identity, replay position, and retained
data on each replica. East and Pacific passed isolated database I/O checks. Both physical
copies passed initial bootstrap, parity, and short disconnection checks. Sustained recovery
tests remain pending.

Canonical endpoint TLS now passes on both regional targets. Keep routing on West until writer
fencing and the production promotion path pass verification.

Test mirror outages, expired-history reseeding, credential rotation, exclusive writer
ownership, promotion, and return to West. Preserve source data and routing until their
replacement paths pass verification. Keep the parent regional recovery task open until these
tests and the other workload requirements pass.

### Self references required for promotion

CNPG checks the distributed primary name against `externalClusters`, including the cluster's
own name. All three regional copies now have inactive self references to their own `-rw`
Services. They use the existing replication TLS identity. Live deployment kept all three
read-only and preserved canonical routing. Self-promotion server dry-runs pass for each region.
Production promotion remains pending. See the
[controlled cutover](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-postgis-controlled-cutover.md)
for verification and recovery steps.

## Complete logical recovery verification

The [streaming verifier](recovery/mirror/postgres_table_fingerprint.py) fingerprints every row
in a stored table. It keeps the existing `sortedRowMD5StreamSHA256` format and duplicate
multiplicity. The caller supplies a read-only snapshot, verified connection, statement timeout,
and private scratch directory. The query uses `ONLY` and has no database-side ordering.

Local ordering uses eight-MiB chunks and at most one GiB of temporary row hashes per table. The
merge opens at most 128 chunk files. A byte-limit, timeout, malformed stream, or query failure
stops verification. Temporary files are removed on success and failure. The digest retains the
earlier MD5 row format. It does not establish MD5 collision resistance.

Include every stored user table. Exclude schemas matching the exact `^pg_` prefix and
`information_schema`. Do not use `LIKE 'pg_%'`: its wildcard also excludes `pgstac`. The
current shared database has 107 stored tables, including 24 PgSTAC tables. Source capture and
restored comparison must use the same verifier and session formats.

A streaming preflight does not qualify a backup. Full encrypted retention, exact private
regional readback, complete restore, catalog and permission parity, and consumer checks remain
required. Keep production routing, writer fencing, and regional promotion in their existing
recovery task. See the
[October 11 verification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/map-complete-streaming-verification-2026-10-11.md).

## Retired legacy West controller

The legacy West controller `map-postgis-west` kept its wildcard fence from the October 2
recovery, and its reconciliation loop was off from October 11. Commit `00c2f42ef` holds the
October 11 retirement record. On December 18 we archived its claims to S3 and deleted the
Cluster. Its client quarantine NetworkPolicy remains, selects no Pod, and waits for our OK to
delete. The `externalClusters` of the writer and of the November 16 copies still name
`map-postgis-west`, whose Service is gone. Their removal waits for a coordinated restart. See
the
[December 18 record](../tmp/tasks/dev/pin-owners-1216/README.md#old-map-database-objects-retired-december-18).
