# Independent alert audit recovery: October 3, 2026

The email bridge failed before SMTP because its required audit endpoint used the unavailable
Map writer. The shared audit transport reproduced HTTP 503 after both attempts. The independent
audit endpoint now restores scheduled cluster notification delivery. The receiver image and
sender audit protocol did not need a code change.

## October 7 regional handoff qualification

The tenant drill qualified a partition, fenced West database withdrawal, East receiver
operation, and a controlled return. It used CloudNativePG 1.29.2, the existing immutable
images, the existing application role, verified TLS, and fresh demotion tokens. Both Cluster
manifests now declare both audit database names. Their normal state still has West as the only
writer. No Map data or original Map ownership changed. See the
[handoff procedure](../alert-audit-failover.md).

An East Job first connected to both databases with the existing application role and verified
TLS. Both had 282 events. West accepted writes and East remained read-only. The Job ran on
`nrp-c12.nysernet.org` and completed at 23:45:12 UTC.

A temporary policy selected only the West audit database. It retained controller and receiver
access while blocking the East WAL connection. The existing East sender connection stopped at
23:47:44 UTC. West accepted two writes of one prepared record. East had no receiver, remained
read-only, and lacked that exact record. The observed WAL gap was 13,288 bytes and one event.
No promotion occurred without shutdown acknowledgment. A UID-guarded request removed the policy
at 23:48:26 UTC. East resumed streaming at 23:48:52 UTC. The first catch-up assertion ran
before reconnection and failed. The later check confirmed 287 events in both databases at
`1/3401E270` and exact probe readback.

Before withdrawal, both databases held 288 events at `1/3401ED58`, including the next prepared
probe. West demotion produced a fresh token on timeline 1 with REDO position `1/35000028`. West
fence acknowledgment passed at 23:52:07 UTC. The recorded Pod had no PostgreSQL process. Its
control file showed shutdown in recovery, and `pg_ctl status` returned 3. East retained the
same system identity and had replayed through `1/350000A0`. The recovery timer started at
23:52:17 UTC after ownership and usable-copy checks passed.

East promotion set its primary name and the token together. West remained fenced, with its
database network path blocked. Both API replicas moved to East compute and the East writer.
Prometheus node labels confirmed East placement on `k8s-3090-02.clemson.edu` and
`usra-sti-02.uah.edu`. Both ready Service endpoints belonged to those Pods. The unchanged audit
route accepted both writes of one prepared record. Verified TLS readback found exactly one
matching payload. Recovery took 231.81 seconds, or 3.86 minutes, within the 15-minute target.
East had no unapplied token WAL or observed missing interval at promotion. This does not give
asynchronous replication a fixed data-loss limit.

The initial East role probe caught the reported in-place restart and correctly failed. The
later transition log showed an orderly shutdown, startup, and healthy operation. The successful
result requires actual SQL and API writes after that transition.

West then resumed as a read-only East mirror and replayed the East probe on timeline 2. East
demotion produced a fresh timeline-2 token at `1/37000028`. East shutdown acknowledgment
preceded West promotion. The API returned to its exact original specification. The first
50-second rollout observation timed out. One new Pod on `pas.sacr.net.internet2.edu` initially
had no IP address. Its events recorded canceled taint-manager deletion. It later completed
schema validation and became Ready without deletion or placement changes. Both West API Pods
became Ready with zero restarts. Startup recovery does not explain the initial node delay.

The normal state passed at 00:03:14 UTC on October 8, or 17:03:14 PDT on October 7. West is the
only writer. East streams timeline 3 and reports zero replay lag. Both database Pod UIDs and
all four data and WAL claim UIDs remain unchanged. All four prepared probe identities have
exactly one row in both regions. The full event tables have equal row counts and fingerprints
across all columns. Both uplink tables remain empty. The API specification and original Map
fence match their recorded baselines. Both temporary network policies are gone.

Every qualification record remains synthetic and `prepared`, with no SMTP acceptance time. No
test email was sent. The drill withdraws the audit dependencies in West. It does not power off
an entire region or qualify an unreachable writer without shutdown acknowledgment. That case
must keep the copy read-only. The conditional recovery target starts after ownership proof, not
at the first outage indication.

Evidence: `../../../tmp/ihv-health-evidence/2026-10-07-alert-audit-failover-20261007T233926Z/`.

## Independent receiver

`ihv-alert-audit-postgres` starts a new database on separate 10 GiB data and 5 GiB WAL claims.
It has one writer and uses the existing immutable PostgreSQL image. It has no Map replication
source, bootstrap copy, or old claims. Its generated application identity owns only the new
database. Superuser access is disabled.

`ihv-alert-audit` uses the existing immutable sensor-ingestion image and schema. Its two
internal API replicas use that new application identity, verified TLS, and bounded database
operations. The CA projection contains only the public certificate. No SMTP credentials,
service-account token, or original Map credentials are present. A separate exact-path Ingress
now exposes only the existing integration endpoint through the public audit URL.

The event receiver retains its existing authenticated routes. Field traffic still targets the
original receiver. The independent audit URL is:

```text
http://ihv-alert-audit.ihv-cenic.svc:8080/chirpstack-integration?event=alert_delivery
```

The schema uses the existing journaled bootstrap workflow:

```bash
direnv exec . .venv/bin/python -m k8s.migrations.sensor_migration_deploy \
  --manifest k8s/monitoring/alert-audit-schema.yaml \
  --journal /tmp/ihv-recovery-20261003-0701/schema-journal \
  --namespace ihv-cenic --bootstrap --api-name ihv-alert-audit
```

The helper requires the independent API to be absent before first bootstrap. It verifies a
committed write before API creation. It retains resource identities across observation retries.

## Regional copy and recovery limits

`ihv-alert-audit-postgres-east` uses PostgreSQL streaming replication with verified TLS from
the new audit primary. Its fresh 10 GiB data and 5 GiB WAL claims use `rook-ceph-block-east`.
Its native bootstrap Job completed at 08:20:16 UTC on `k8s-gen4-02.ampath.net`. CSI events
confirmed both attachments, the database became Ready, and its system identifier matches West.
Both exact synthetic records reached the checked West replay position. East rejected a zero-row
DELETE with SQLSTATE `25006`.

A guarded fence stopped only this new East mirror. PostgreSQL acknowledged shutdown at 08:23:49
UTC. While East refused connections, West accepted two writes of one new synthetic prepared
record at 08:24:36 UTC. Exactly one row persisted. Removing only that mirror's fence restored
replication. Both regions contained all three exact records at replay position `0/C000000`, and
East still rejected writes. The original Map fence remains unchanged. This test covers a
stopped mirror; it does not simulate loss of the whole region or a partition.

The accepted asynchronous storage policy permits West writes during a mirror outage. Possible
audit-history loss on primary failure equals unapplied changes and can grow for the entire
mirror outage. There is no fixed loss limit or zero-loss guarantee. SMTP acceptance still
requires the sender's committed local audit write first. The recovery target is 15 minutes
after exclusive writer ownership and a usable copy are proven. This is a target, not a measured
regional failover result. Without positive writer shutdown, recovery has no bounded time and
the copy must remain read-only.

West sets a 1 GiB minimum WAL retention target and caps slot retention at 2 GiB at checkpoints
on its 5 GiB WAL claim. These settings do not impose a hard filesystem usage ceiling. Monitor
WAL use and free space; add capacity before sustained use removes the reserve. A remote copy
uses the retained history available to its stream. If required WAL expires, seed a replacement
from a fresh consistent native backup on new claims. Preserve the old copy until system
identity, replay position, and exact rows pass. Never make an unavailable mirror a synchronous
commit dependency. See the
[native replication documentation](https://cloudnative-pg.io/docs/devel/replication/) and
[regional policy](../../../storage/regional-storage-policy.md).

`alert-audit-monitoring.yaml` adds two metrics Services and one ServiceMonitor for replica
state, lag, WAL receiver, WAL use, and database size. Both live scrape targets are healthy.
Dedicated alarms are now deployed and qualified below. Scheduled regional backups,
primary-region failover, and partition tests remain tracked before calling regional recovery
complete.

The SDSC API replica passed West and East SQL checks. The Fullerton API replica passed West but
its East probes timed out. This does not affect its current West audit route. Preserve the
failed receipts and qualify connectivity from the chosen recovery compute before any East
promotion or API cutover. Initial probes also ran before stable startup and against a Service
without endpoints. Current checks use the verified `-r` Service for the read-only mirror.

## Qualification and cutover

The database started on `exp-19-10.sdsc.optiputer.net`. Both API replicas became Ready on
separate West nodes. Missing and incorrect bearer tokens returned HTTP 401. Authenticated
preflight returned HTTP 204. The unchanged sender audit transport accepted the same prepared
record twice. Both API replicas read exactly one matching row through TLS using the new
non-superuser role. A deliberate incorrect hostname failed certificate validation.

A normal UID-guarded deletion restarted only the new audit primary. PostgreSQL acknowledged
shutdown at 07:34:01 UTC. The replacement has a new Pod UID and the same data and WAL claims.
The exact row survived. The existing API processes reconnected without restarting.

A separate Job copied the real bridge template into `nrp-thingsboard`. It omitted SMTP and
Slack settings, the state token, and CronJob ownership. Its first attempt stopped at a
canary-only guard that rejected the harmless SMTP timeout setting. Normal deletion removed that
Job. The corrected Job completed at 07:44:20 UTC and accepted both audit writes through the
actual internal Service. These qualification records are marked synthetic and remain
`prepared`. None claims SMTP acceptance.

One API init container recorded a restart. Its previous logs were unavailable and its retained
events contained no warning. Both current schema checks exited zero, and both replicas passed
SQL readback. These results qualify current operation, not the cause of that startup count.

All 46 focused tests passed after the regional-copy changes. The expanded `make all` gate
passed 4,438 main tests and 148 Dagster tests, with 38 skips. It also passed lint, type checks,
frontend validation, builds, and shell checks. The earlier checkpoint passed 45 focused tests
and 4,437 main tests before this expansion. Final manifest and record checks cover the added
scrape resources and final prose. Review receipts are retained with the evidence.

## Production bridge and public path

The reviewed bridge switch changed only `FAILURE_ALERT_AUDIT_URL`. Fresh UID, resource-version,
and full-spec guards preserved its CronJob identity, state annotations, audit requirement,
recipients, credentials, resources, schedule, and concurrency policy. The natural 08:46 UTC Job
completed at 08:47:46 UTC. It sent 13 failure notifications. Later natural runs completed and
reconciled 26 firing IHV alert series. Four recovery notifications also reached SMTP
acceptance. All 17 exact `smtp-accepted` payloads match West and East. Delivery identifiers are
unique, sender state matches the accepted transitions, and the audit outbox is empty. This
proves SMTP acceptance and durable audit records, not recipient inbox delivery.

`alert-audit-public.yaml` exposes the exact `/alert-delivery-audit` path on the existing HTTPS
host. HAProxy rewrites it to `/chirpstack-integration`. The caller supplies
`event=alert_delivery`. The receiver keeps its existing bearer and integration-event contract.
The original field-packet Ingress UID and specification are unchanged. Missing and wrong tokens
returned 401. Authenticated preflight and both duplicate writes returned 204. West and East
each contain exactly one matching synthetic `prepared` row. No message was sent for that probe.

The Studio installer now defaults to the public audit URL and the documented `ihv-mac-studio`
SSH alias. Explicit host, bind-address, and audit URL overrides remain available. It no longer
falls back to the stale DNS aliases. At the first cutover, macOS reported UniFi Teleport
disconnected and the former tunnel bind address was absent. Remote installation and natural
LaunchAgent verification were pending until the later checkpoint below. Cluster archive deadmen
still depend on the unavailable Map heartbeat API. Their current failures do not prove that the
local archive failed.

## Encrypted off-host snapshot

The application role exported a read-only repeatable-read snapshot through verified TLS. Native
PostgreSQL 18.6 `pg_dump` used that exact snapshot and streamed directly into `age`. The
existing public backup recipient matched its approved SHA-256 and the local recovery identity.
No plaintext dump was saved to disk.

The versioned ciphertext is `alert-audit-20261003T085618Z.dump.age`, with 11,759 bytes and
SHA-256 `42ca43aa4f2839da264efd16aea573cd555d3926da29e026ab8b532d48a3949e`. It and its
restricted receipt are retained under
`~/Library/Application Support/IHV/recovery-backups/alert-audit/` on the recovery workstation.

An isolated Docker database used the same immutable PostgreSQL image, no network, and memory
storage. Decryption streamed into native restore. Both source tables matched snapshot counts
and fingerprints: 21 `chirpstack.events` rows and zero `chirpstack.uplinks` rows. The temporary
container and volumes were removed. This verifies snapshot data. Production roles, grants,
routing, and any restore activation require separate validation. Scheduled regional backups,
retention, fresh-success alarms, and independent key escrow remain pending. Preserve and query
old Map audit history after safe writer recovery.

The current slice passed 52 focused tests. Its expanded `make all` gate passed 4,438 main tests
and 148 Dagster tests, with 38 skips. Standards and Intent reviews found no blockers.

The current cutover and backup evidence is `/tmp/ihv-alert-cutover-20261003-084352/`.

Evidence: `/tmp/ihv-recovery-20261003-0701/` contains the immutable baseline, original audit
failure, server admission checks, new resource identities, and the migration journal.

## Reliability alarm qualification

The next recovery slice adds four independent audit alarms. Target loss and stopped or missing
East receivers use a two-minute delay. Replay lag above 60 seconds, or missing lag data, uses
five minutes. WAL claims below 30 percent free, or without capacity statistics, use five
minutes. These warning thresholds do not impose a loss bound or block primary commits.

The installed exporter computes zero lag when received and replayed WAL positions match. This
keeps a caught-up idle database healthy. A stopped receiver remains a separate failure. WAL
space checks use kubelet PVC statistics, not a difference between segment size and nominal
volume capacity. The initial live checks found zero East lag, an active receiver, and more than
90 percent free space on both WAL claims.

The tenant identity cannot read cluster-scoped node objects. Existing Prometheus metrics still
report the original Humboldt node as `Ready=Unknown`. The Map Cluster retains its wildcard
fence request without shutdown acknowledgment. No Map promotion is part of this slice. The
initial check also found UniFi Teleport disconnected.

The existing macOS Teleport profile reconnected without changing its configuration. Its
verified bind address is `192.168.2.6`. The maintained installer deployed the Studio monitor
through that tunnel. Before and after environment checks proved that only the audit URL
changed. SMTP settings, recipients, credentials, audit requirement, thresholds, and
notification settings are retained. All five resource identities and notification states match
the previous local state. Only observation times and reasons changed. The audit outbox is
empty.

The LaunchAgent completed its initial run and a later natural minute-level run with exit zero.
All five external checks passed: Prometheus health, Alertmanager health, rule freshness, rule
evaluation failures, and bridge freshness. The actual Studio audit transport passed
authenticated HTTPS preflight and two writes of one synthetic prepared record. West and East
each contain exactly one matching row through verified TLS and the non-superuser application
role. The record has no SMTP acceptance time. No test email was sent. This qualifies Studio
runtime and audit connectivity without claiming a new Studio SMTP delivery or recipient inbox
receipt.

The new `ihv-alert-audit-reliability` PrometheusRule loaded all four rules with healthy,
inactive evaluations. Each live expression returned no failure series. Only this new rule
object was created. Existing metrics Service and ServiceMonitor identities and specifications
match the immutable baseline. No production failure was injected. The alarm suite passed 27
actual Prometheus replays for failures, missing data, delay and threshold boundaries, and
recovery. Across the affected audit, bridge, CronJob, and external-monitor suites, 76 focused
tests passed. The full `make all` gate passed 4,465 main tests and 148 Dagster tests, with 38
skips. The final record check follows these runtime checks.

A fresh log request to the original Map writer timed out. Its accepted stop request remains
unacknowledged. The public STAC fallback still returned HTTP 200 with 100 items, and a recent
natural bridge run succeeded. These checks do not prove Map writer recovery. Scheduled audit
backups, history maintenance, independent key escrow, and regional outage drills remain open.

Alarm evidence: `/tmp/ihv-audit-alarms-20261003-141154/`.

## Independent regional backup qualification, October 3

The new backup command holds a read-only repeatable-read snapshot through the application role
and verified TLS. It fingerprints both tables and passes that snapshot to native PostgreSQL 18
`pg_dump`. The dump streams directly into age with the existing approved public recipient. Only
ciphertext reaches scratch storage or object storage. The backup image contains no decryption
identity. Each region has a separate hourly CronJob and independent destination under
`_backups/ihv_alert_audit/v1/`, outside the public Map data prefixes.

Publication requires a complete ciphertext download with matching SHA-256 and size, anonymous
HTTP 403, and an exact receipt readback. Retention starts only after those checks. It keeps 720
complete archive/receipt pairs per region and protects the current pair. It removes old object
versions by explicit version ID. Unknown and incomplete files remain intact.

The image is built and published through the existing tenant-owned Kaniko and registry path.
The first disposable build remained Pending because its CPU-only affinity conflicted with the
selected node. It never started. A UID and resource-version guarded request removed that unused
Job. The corrected build uses healthy regional placement without requesting a GPU. A direct
type check also found a possible missing snapshot row; the command now rejects that case before
export. Focused checks cover export-process failures, corrupt readbacks, privacy failures,
incomplete receipts, version retention, and all three freshness alerts.

The initial West Job correctly rejected anonymous object access despite the private ACL. The
live West bucket policy permits anonymous reads under `IHV/*`; Central and East completed their
independent Jobs. This demonstrates that the failed destination did not block the others. A
harmless probe qualified the established private `_backups/` prefix with authenticated byte
readback and anonymous HTTP 403. The owned public ciphertext was retained privately off-host
and removed by its exact object version. Initial Central and East qualification objects were
also retained privately and removed by exact version after the corrected restore proof. The
bucket policy and unrelated objects were not changed.

The first aggregate also detected an unclosed HTTP error response. The command now closes that
response; its warning-sensitive focused checks passed. A later aggregate detected missing
managed node-exclusion markers. The new manifest now uses the existing profiles and is
registered without changing their node lists. The expanded focused suite passed 76 tests.

The corrected image is
`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-alert-audit-backup@sha256:e8342c326e63addfc387a4f704c6eb8540ca4d64880e36b84c244f55aafe325b`.
Its packaged executable code matches the maintained module. A later comment correction
clarifies that private ACLs alone cannot override public bucket policies; executable code is
unchanged. Fresh West, Central, and East qualification Jobs all completed. Their private
archives and receipts passed full readback and anonymous rejection. Each remote ciphertext then
restored into its own database in a network-isolated PostgreSQL 18 container with memory
storage. Both tables matched the source snapshot: 47 events and zero uplinks. Event fingerprint
`b82032c4e055d5862b0c826f9cb85cf1` and the empty uplink fingerprint matched in all three
restores. The isolated container and its volumes were removed. No production database was
restored. Roles, grants, and service activation are separate requirements.

Studio independently holds a mode-600 recovery identity. Its derived public recipient hash
matches the approved recipient. The Central restore used that identity over SSH without copying
the key or saving a plaintext dump. This verifies a usable independent key copy.

The full aggregate passed: 4,496 main tests and 148 Dagster tests, with 38 skips. The two-axis
review found no implementation or activation blocker. Its record accuracy finding and comment
follow-up were corrected. The Standards reviewer confirmed both corrections. Thirty focused
tests and source lint passed after the comment correction.

At 23:20 UTC, the real scheduler created one Job from each regional template. Fresh Pods
started on regional compute, completed with the immutable image, and verified private archive
and receipt readback. All three CronJobs recorded a successful run. Guarded patches restored
UTC hourly minutes 11, 21, and 31 without changing their templates. Central also completed its
first final hourly run at 23:21 UTC. The first metrics check preceded the next scrape and found
no success samples. The next check found all three fresh successes before alert activation.

A UID, resource-version, and complete-spec guarded patch appended only the freshness rule. The
four existing rules remained unchanged. At 23:22 UTC, all five live rules had healthy, inactive
evaluations. The freshness expression returned no stale or missing region. No test notification
was sent. Retention removed zero versions because no old complete pairs existed under the new
prefix. Version-specific pruning and its failure guards passed focused tests.

Final readback preserved the original Map and audit database specifications and resource
identities, both Map claims, the wildcard fence request, and the client-connection quarantine.
The canonical Map writer endpoint remained nonready and nonserving. The quarantine permits
manager and metrics access; it does not prove writer shutdown or storage fencing. Original
writer recovery, retained Map history access, and audit database outage drills remain open.

Evidence: `/tmp/ihv-audit-backups-20261003-222947/`.

## Native backup failure investigation, October 4 UTC

The October 4 East backup failed at 01:31 UTC before object publication. Its native pipeline
reported only a generic exception. The following scheduled run completed at 02:31 UTC. Ten
complete backups on the same East node then passed private publication and readback. A longer
probe completed 100 held-snapshot native exports on that node without failure. Those successes
prove recovery at the test times. They do not establish the cause of the earlier failure.

The backup command now includes both native process statuses and bounded error detail when
export fails. It removes configured database and object-store credentials before truncating
that detail. It still rejects process failures and warnings, removes partial ciphertext, and
stops publication before retention. The regression test first failed on the missing process
status, then passed with credential-redaction and message-length checks.

The aggregate found unpinned Alpine packages after the previous backup Dockerfile became
staged. The Dockerfile now pins the four direct packages to verified installed versions. The
corrected tenant build completed. Fresh runtime Jobs in all three regions verified rejection of
an intentionally invalid snapshot, removal of partial ciphertext, and a complete private
backup. The corrected image is
`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-alert-audit-backup@sha256:365bd42df3993370411aa8dc6cc5266f13274da9403a598f9f0e333a161a445e`.
The full aggregate passed: 4,496 main tests and 148 Dagster tests, with 38 skips. Both review
axes found zero blockers. Guarded patches deployed the image to all three backup CronJobs. At
03:33 UTC, the real scheduler created fresh Jobs in all three regions. Each Job completed with
the final image and verified private archive and receipt readback. Guarded patches then
restored the hourly UTC schedules at minutes 11, 21, and 31.

At 03:36 UTC, Prometheus recorded all three new successes. All five alert-audit rules had
healthy, inactive evaluations. The freshness expression found no stale or missing region.

Final readback preserved the original Map and audit resource identities and specifications. It
also preserved both Map claims, the wildcard fence request, and the client quarantine. The
canonical Map writer endpoint remained nonready and nonserving. The cause of the earlier East
failure remains open. These successful runs do not prove writer shutdown, storage fencing, or
complete Map history recovery.

Evidence: `/tmp/ihv-recovery-20261004-024853`.

## October 9 history query

The operator query now selects the independent archive by default and retained Map history
through `--source map-history`. The archive returned 377 rows. The retained Map query exceeded
its 20-second statement limit. One guarded concurrent received-time index build exceeded its
180-second SQL limit. It left an empty invalid index with no running migration session. The
parent history task remains open. No email, new synthetic row, or archive restore ran. See the
[history record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/alert-audit-history-2026-10-09.md)
and [query guide](../README.md#alert-delivery-audit).
