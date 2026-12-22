# CVAT PostgreSQL regional replication

Production CVAT uses PostgreSQL 18.6. Qualified East and Pacific copies retain complete source
parity, authenticated TLS, read-only behavior, bounded retention, and monitoring. West remains
the sole writer. The regional-copy task is complete under our October 12 acceptance scope.
Outage, reseed, and recovery drills are omitted requirements, not passed tests. No replacement
drill or observation task is required. A real promotion must preserve exclusive writer
ownership and verify recovered data before routing clients. See the
[closeout](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/regional-acceptance-closeout-2026-10-12.md).
The sections below retain rollout history.

## Source preparation

The source is PostgreSQL 15.2 with only `plpgsql` installed. The initial database size was
about 13 MB. It has no replication connections or slots. Existing application connections use
password authentication.

The candidate overlay adds TLS and certificate authentication for `streaming_replica` only. It
preserves application password authentication and rejects replication without TLS. The native
image's standard CA option would require certificates from every application connection, so the
overlay uses explicit configuration instead.

The source retains 256 MB of WAL without slots and limits slot retention to 1 GB. A checkpoint
can permit WAL removal after that limit. A stale replica then needs reseeding. See the
[PostgreSQL retention rules](https://www.postgresql.org/docs/15/runtime-config-replication.html).
These settings do not make remote replicas synchronous and do not stop primary writes when a
mirror fails.

Projected certificates remain read-only. The existing certificate reloader uses its TLS-only
mode. It verifies the served identity after reload and does not emit Map-specific source
metrics. Its failure does not gate PostgreSQL readiness. A separate health check must report
reload failures. The reloader uses the existing local database credential and has no
data-volume mount.

## Deployment gates

1. Issue the namespace-owned source and replication certificates.
2. Test startup, existing password access, replication authentication, rejection cases, and
   certificate rotation on an empty database in the cluster.
3. Verify the exact source identity before creating the dedicated replication role.
4. Deploy the source changes with a guarded rollback and verify continued CVAT access.
5. Add compatible replicas on independent East and Pacific storage. Verify parity and
   coordinated recovery.

Preserve the current primary and all source claims until recovery tests pass. Do not enable the
candidate overlay with an unresolved image placeholder. The chart render, runtime evidence, and
scoped change records are under `/tmp/ihv-cvat-regional-source-20260915/`.

## September 15 isolated preflight

Both namespace Issuers and all three Certificates are Ready. Live checks confirmed their
identities and exact specifications. A command response parsing error required live identity
reconciliation before recording the creation journal. The planned replication PKI remains
available. At this preflight stage, production CVAT had no source changes.

The first isolated database exited during setup. A diagnostic run found the cause: the
candidate local password rule applies before a new database has its first password. PostgreSQL
reported that the `postgres` user had no password assigned. This overlay targets the existing
CVAT database. It does not support first-time setup by itself.

The next test used the pinned native image to prepare an empty disposable database with its
normal setup. That step exited successfully. The main container then started with the candidate
TLS configuration. These checks passed:

- Application password access with and without TLS.
- Certificate authentication for replication.
- Rejection of plaintext replication and a missing client certificate.
- Rejection of a wrong hostname and an untrusted CA.
- Healthy certificate reload checks with no Map metrics.

Both reviews cleared the test design, credential handling, and partial-creation cleanup fixes.
Focused failure-path checks passed in the repository Python environment. Generated passwords
stay in memory. Cleanup refuses live resources without recorded identities.

All three test Pods and their owned resources are absent. Cleanup verified removal of the
credentials, configuration, test Certificates, and issued Secrets. Each test used disposable
storage and separate credentials.

These startup checks do not prove preservation of production data, regional replica
compatibility, or failover. Those deployment gates remain open. Evidence:
`/tmp/ihv-cvat-persisted-probe-20260915/runtime-result.log` and the cleanup journals in each
test directory. Initial review evidence is under `/tmp/ihv-cvat-regional-source-20260915/`.

## Isolated certificate rotation

A fresh isolated test repeated the authentication checks, then changed only its owned server
Certificate. The change checked the exact UID, resource version, and prior specification. The
Certificate reached revision 2 with a new leaf identity.

All 41 sampled writes passed during rotation. Each write used a new connection with verified
TLS. The slowest write took 294 ms. The test confirmed all 43 rows, including its two initial
rows. PostgreSQL served the new certificate, which matched the mounted certificate and the
healthy reloader report. The database start time stayed fixed. The Pod UID stayed fixed, and
both containers had zero restarts.

This proves isolated rotation across the sampled write attempts. It does not prove an absence
of every possible brief interruption, production rotation, or regional failover. Evidence:
`/tmp/ihv-cvat-rotation-probe-20260915/rotation-verified.json`. The following sections record
the source monitor and guarded rollout.

## Source health monitor

The candidate source Service exposes the reloader on port 8081. The separate
`cvat-postgres-tls-health` CronJob checks the served certificate, its 21-day expiry window, and
fresh reloader health every 15 minutes. It mounts only the public CA certificate. It has no
database password, private key, data volume, or Kubernetes API token.

The CronJob stays suspended until the guarded source rollout passes. The generic rules include
its failed runs and a 30-minute last-success window. Confirmed suspension suppresses stale
success alerts during preparation. Enable the check after a successful one-off run against the
actual source, then verify the next scheduled run. A monitor failure does not change database
readiness or block primary writes.

Both reviews passed. The CronJob was installed suspended with its rule changes applied. The
production rollout section records its later activation. Prometheus loaded the exact
expressions with healthy evaluations. No alert fires for the monitor during preparation. The
full gate passed 3,863 main tests and 144 Dagster tests. Ten focused tests, chart rendering,
and Kubernetes dry runs also passed. The subsequent production rollout is recorded below.

## Production source TLS rollout

The guarded rollout completed on September 15. The source kept system identifier
`7657647166455345207`, timeline 1, and its original 20 GiB claim. The core table hashes matched
before and after the restart. CVAT reported two tasks, and its server API returned HTTP 200.
PostgreSQL confirmed TLS enabled, 256 MB of retained WAL, and a 1 GB slot-retention limit.

A separate Pod authenticated with the replication certificate and returned the expected source
identity and timeline. The same connection without its certificate failed. The test Pod is
absent. The production source serves the expected certificate and has healthy reload checks.
Evidence: `/tmp/ihv-cvat-source-monitor-20260915/source-verified.json` and
`source-auth-verified.json` in the same directory.

Both reviews passed after fixes for lost-response rollback and actual replication
authentication. Six rollback tests passed. Rollback can reconcile a replacement through its
owned controller revision, candidate configuration, and original claim before normal deletion.
A changed table hash requires review for concurrent application changes before claiming data
preservation.

Kubernetes moved the replacement Pod to `sphinx.sdstate.edu`. The chart then had no region
selector. The next section records the completed West move and maintained deployment changes.
The one-off monitor Job passed against production, and its schedule is enabled. The next
section records the scheduled success. Later sections record the regional copies.

## West placement and upgrade preservation

The first scheduled monitor Job completed at 18:30:22 UTC on September 15. Its controller
annotation identifies the 18:30 schedule, distinct from the earlier manual proof Job.

The chart values now select Nautilus `us-west` for PostgreSQL. This placement change is applied
and verified. The deployment script selects the TLS overlay only for the established source. It
refuses incomplete TLS state, retained resources without a native source, a scaled-down source,
and routing to another writer. These checks prevent ordinary upgrades from dropping TLS or
restarting a retired writer. Fresh installations use normal database setup before the guarded
TLS rollout.

The maintained health manifest is enabled. The deployment script applies it after the regional
PostgreSQL rollout is ready. The deployment helper selected regional values from current live
state. The full gate passed 3,874 main tests and 144 Dagster tests. Both reviews cleared the
rollout after an observer fix. Placement changes keep the same images, so the observer now
waits for the recorded old Pod to leave before validating its replacement. Eight observer and
rollback tests passed.

The source now runs on `k8s-chase-ci-07.calit2.optiputer.net` with the `us-west` selector. Its
original claim, database identity, timeline, and core table hashes stayed unchanged. CVAT
access, served TLS, certificate replication, and missing-certificate rejection passed. The
replacement has two ready containers and no restarts. The authentication test Pod is absent.
Evidence: `/tmp/ihv-cvat-west-deployment-20260915/west-placement-verified.json` and
`source-verified.json` in the same directory.

The relocation used a guarded template patch. A full Helm deployment was not run. The existing
ClickHouse rollout wait and legacy-resource deletion checks remain tracked follow-ups.
Independent regional copies and coordinated recovery remain required.

## Initial PostgreSQL 15.2 replica qualification

The source uses Debian 11, PostgreSQL 15.2, `en_US.UTF-8`, and glibc collation version 2.31. It
preloads `pgaudit`. Its image has the required PostgreSQL tools but no permanent account for
UID 1001. Bitnami startup supplies user mapping, while CloudNativePG replaces that startup.

The initial replica image derived from the exact source digest. It added a permanent `postgres`
account with UID and GID 1001. It retained the source binaries, locale libraries, and
extensions. The regional Cluster must use those numeric IDs. The isolated operator startup test
passed. Later sections record the completed initial physical replication checks.

The cluster build uses `FIELD_CAPTURE_COMPONENT=cvat-postgres` with
`k8s/images/build_runtime_image_in_k8s.sh`. The current candidate recipe builds PostgreSQL
18.6. Use an `18.6-` tag and preserve the existing 15.2 production pins until migration checks
pass. See the
[CloudNativePG 1.29 image requirements](https://cloudnative-pg.io/docs/1.29/container_images/).
East and Pacific now have physical 15.2 replicas. A new major version requires reseeding.

The cluster build published digest
`sha256:6929ae35659e82c015176ce3683e7e9e8a2953cad33cebc8e009f880ded3f635`. The isolated
operator test confirmed PostgreSQL 15.2, effective UID 1001, the source locale and collation
version, the audit library, and a write/read round trip. The first verifier stopped on an API
timeout before SQL execution. Verification then passed against the same Cluster. Cleanup
confirmed removal of the test Cluster and generated resources, including both claims.

Both reviews cleared the isolated test after the retained-claim check and resumable cleanup
were added. Seven ownership tests passed. The full repository gate passed 3,875 main tests and
144 Dagster tests. Twelve build-context tests also passed. Both image reviews passed after
stale tracker and changelog entries were corrected. Evidence:
`/tmp/ihv-cvat-replica-image-20260915/probe-verified.json` and `probe-cleanup-verified.json` in
the same directory. Draft East and Pacific replica manifests passed server validation. They
were not created at that stage. The deployment result follows below.

## Maintained regional replica manifests

`vision/cvat/k8s/cvat-postgres-regional-replicas.yaml` defines one East copy and one Pacific
copy. Each uses its own regional RBD storage class, with 20 GiB for data and 4 GiB for WAL. The
node selectors use Nautilus regions and the same regional placement constraints as the Map
copies. The shared exclusion registry maintains their excluded nodes.

Both copies follow `cvat-postgresql` asynchronously. Their recovery settings meet the current
source settings. Each retains bounded WAL for later recovery. No remote slot or synchronous
acknowledgment dependency is configured. A copy that loses required WAL must be reseeded.

The server certificate manifest covers each regional endpoint and the canonical CVAT endpoint.
Replication uses the existing namespace CA and client identity with hostname verification. The
bootstrap references `cvat-postgres-regional-app`. Create that Secret from the existing CVAT
application credential in memory. Do not generate a different application password or write
credentials to an evidence file.

Before creation, verify source identity, writer routing, certificates, and absence of retained
regional resources. Create East first and verify source identity, recovery mode, replay, and
application-table parity. Then repeat for Pacific. Do not change the canonical Service or stop
the West source during replica creation. The manifests passed server validation. The following
record describes their deployment state. Coordinated failover and reseeding remain separate
deployment gates.

The regional slice full gate caught a Dockerfile pipeline warning. The image Dockerfile now
sets Bash `pipefail` explicitly. Hadolint passed. A new cluster build used that shell and
published the same verified image digest. The full gate then passed 3,877 main tests and 144
Dagster tests. Both reviews cleared identity preparation and East creation. Regional
certificates are Ready, and the preserved application credential is created. East passed source
identity, recovery mode, replay, secure streaming, independent storage, and protected-table
parity checks. Pacific then passed the same checks. The final two-copy gate passed against both
live receivers.

The final two-copy gate must verify both current owned receivers, asynchronous TLS streaming,
and actual source retention and slot settings. Initial parity does not establish application
password access, regional served TLS identity, write rejection, or recovery readiness. Those
checks, ongoing monitoring, outage/reseed tests, and coordinated failover remain required.
Evidence: `/tmp/ihv-cvat-regional-replicas-20260915/` contains identity journals and deployment
logs. Credential values are not recorded in those journals.

Both reviews cleared the final two-copy verifier. Six focused tests reject a missing receiver,
synchronous writer dependency, unlimited slot retention, unexpected slots, and plaintext
replication. Run this gate after Pacific passes its individual checks. Ordinary replay lag
requires a fresh observation against the captured LSN before diagnosing a replication defect.

## Initial regional replication verified

East and Pacific each passed source system identity, recovery mode, replay progress, secure
streaming, and protected-table parity checks. East uses separate 20 GiB data and 4 GiB WAL
claims on `rook-ceph-block-east`. Pacific uses the same sizes on `rook-ceph-block-pacific`. The
combined check confirmed four distinct volumes and both live owned replicas replaying past a
captured source log position.

West remains the sole writer with unchanged canonical routing. Both receivers use asynchronous
TLS connections. The source retains 256 MB of WAL, limits slot retention to 1 GB, and has no
replication slots. These checks prove initial replication. They do not prove application login,
served regional certificates, write rejection, sustained outages, reseeding, or failover.
Evidence: `/tmp/ihv-cvat-regional-replicas-20260915/regional-pair-verified.json` and each
regional `-verified.json` journal in that directory.

## Regional application access verified

A separate client Pod used the existing application password to connect to both regional
endpoints. Full TLS verification checked their server names and trusted signing authority. Both
connections reported recovery mode and could read the task table. Both rejected a permanent
write with SQLSTATE `25006`. The test wrapped its DDL in a transaction with rollback. The
source table hashes stayed unchanged. Cleanup verified removal of the test Pod. Both reviews
passed. Evidence: `regional-access-verified.json` and `access-pod-removed.json` under
`/tmp/ihv-cvat-regional-replicas-20260915/`.

A direct metrics read found `cnpg_last_error=1`. The exporter reports that
`cnpg_metrics_exporter` does not exist in the copied database. Create the restricted monitoring
role on the verified West source so physical replication carries it to both copies. Adapt the
existing Map role contract for PostgreSQL 15. Its membership catalog lacks newer role-option
columns. Verify actual metrics before enabling regional alerts.

## Replica monitoring preparation

`vision/cvat/k8s/cvat-postgres-metrics-role.sql` adapts the existing guarded monitoring role
for PostgreSQL 15. It checks the database system identifier and writer state before creating a
passwordless login with only `pg_monitor` membership. It rejects an existing role that does not
match its ownership and privilege contract. Four isolated role tests passed on PostgreSQL 18,
including both maintained role scripts. The PostgreSQL 15 catalog shape was checked live. The
CVAT script was applied on October 10; see the deployed monitoring result below.

The monitoring manifest exposes each regional exporter through a Service and ServiceMonitor.
The alert rules cover unavailable replicas, lag, a stopped receiver, an unexpected writer,
missing database metrics, and exporter errors. Seven Prometheus replay scenarios passed. These
rules were enabled on October 10 after both replicas exposed healthy metrics. Verify actual
metrics after the role reaches both replicas, then deploy and confirm Prometheus adoption. The
source TLS monitor remains separate.

## Regional monitoring deployed: October 10

The guarded SQL applies to the same West source system identifier `7657647166455345207`. The
passwordless `cnpg_metrics_exporter` role has only the maintained `pg_monitor` contract. Both
original replicas replay the role change. West remains writable; East and Pacific remain in
recovery. All three original Pod identities match.

Both metrics Services and the ServiceMonitor are deployed. Fresh Prometheus reads show two
successful scrapes, zero exporter errors, active WAL receivers, zero lag, and WAL size metrics.
The alert manifest now carries the required `role: alert-rules` selector and `team: ihv`
notification label. All six expressions evaluate empty before activation. Prometheus then loads
all six alerts with healthy, inactive evaluations. No production failure is injected.

The
[monitoring closeout](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/cvat-monitoring-closeout-2026-10-10.md)
retains execution and validation evidence. Sustained outages, reseeding, unreachable-writer
fencing, application routing, and coordinated failover remain separate recovery gates.

## Stable database upgrade qualification

The source and both regional copies still use PostgreSQL 15.2. The current candidate targets
[PostgreSQL 18.6](https://www.postgresql.org/docs/release/18.6/) with compatible
[pgAudit 18.0](https://github.com/pgaudit/pgaudit/releases/tag/18.0). PostgreSQL 15.19 was an
undeployed patch candidate. It is not a downgrade of Map's separate PostgreSQL 18.6 database.

The recipe rebuilds PostgreSQL tools, contrib modules, and pgAudit from verified source
archives. It keeps the source runtime base, glibc, and locale data. The build stage uses signed
[Debian snapshots](https://snapshot.debian.org/) after Bullseye repository retirement. Snapshot
freshness checks are disabled only for those fixed snapshots. Signature and package-hash checks
remain enabled. Development packages stay outside the final image.

The image keeps native Bitnami startup and a permanent UID/GID 1001 account. CNPG supplies its
own command. Qualify native startup, audit loading, complete logical recovery, application
behavior, TLS, and regional reseeding before changing production pins. Keep existing namespace
credentials, retained claims, retention settings, and writer routing.

Do not run the PostgreSQL 18 image on a PostgreSQL 15 data directory. Restore the complete
logical backup into new storage. Preserve the old directory as a fenced rollback copy. Physical
replicas require the same new major version and a fresh base backup. See the
[upgrade record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/cvat-postgres-stable-upgrade-2026-10-11.md).

## PostgreSQL 18 production cutover: October 11, 2026

The active source runs `18.6-ihv.1` with pgAudit 18.0. Its system identifier is
`7695472543473676305`. It uses `/bitnami/postgresql/data18` on the original source claim. The
PostgreSQL 15 process stopped normally before activation. All 1,735 retained old-directory
files match their original bytes, metadata, and inodes after startup. Existing namespace
Secrets, application passwords, and the CA remain in use. After application writes resume,
recovery must proceed on PostgreSQL 18; the retained PostgreSQL 15 directory is historical.

The active clusters are `cvat-postgres18-east` and `cvat-postgres18-pacific`. They run on
`service-02.nrp.mghpcc.org` and `fiona.its.hawaii.edu`. Complete native fingerprints match all
69 tables, 64 sequences, catalog definitions, roles, owners, and grants. Both copies reach the
source replay barrier, accept the existing password over verified TLS, and reject an actual
INSERT. The source reports two mutually authenticated streaming receivers.

The original PostgreSQL 15 clusters are hibernated, with their claims retained. All 52 original
claim identities and specifications remain unchanged. Four new regional data and WAL claims are
Bound. Existing metrics Services now select the new clusters. Fresh Prometheus reads show
successful scrapes, zero exporter errors and lag, active receivers, and recovery mode in both
regions. The ServiceMonitor and six alert rules remain unchanged.

All original writer counts and five schedule flags are restored. The original daily capture now
references an immutable seven-module ConfigMap with the new source identity. Sequence
fingerprinting includes identity sequences through `pg_class`; the former discovery query
returned none. Native before/after evidence verifies all 64 sequence values. Older immutable
backup code remains available for retained recovery points. The first scheduled capture with
this code still needs qualification. Central cloud copy verification also remains open.

See the
[upgrade record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/cvat-postgres-stable-upgrade-2026-10-11.md).

## Retained cluster disruption budgets

The old `cvat-postgres-east` and `cvat-postgres-pacific` Clusters remain in hibernation. Their
unused disruption budgets are disabled after native review. Their original claims remain
intact. The active PostgreSQL 18 Clusters keep their enabled disruption budgets.

## WAL-G archive: December 22, 2026

The [WAL-G archiver](recovery/walg/README.md) in `vision/cvat/k8s/cvat-postgres-walg.yaml`
streams the source WAL from the physical slot `ihv_walg_archive` to East S3. It takes a daily
base backup and checks the archive every 15 minutes. `max_slot_wal_keep_size` (1 GB) limits the
WAL that the slot keeps during a receiver outage. `archive_timeout` (30 min) ends a quiet
segment, because the receiver writes only finished segments. We set it with `ALTER SYSTEM` and
a reload, with no restart. The source values carry the same setting to the next deploy.
`streaming_replica` has `pg_read_all_settings` for the remote base backup. The regional
replicas still use `wal_keep_size` and no slot.
