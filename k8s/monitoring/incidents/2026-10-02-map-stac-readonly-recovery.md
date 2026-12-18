# STAC read recovery: October 2, 2026

The public map reported `Map layer warning: STAC search returned HTTP 500`. The exact
`POST /stac/search` request with `{"limit":100}` reproduced HTTP 500. The STAC logs ended with
`ConnectionRefusedError: [Errno 111] Connection refused`. The landing page still returned
HTTP 200. Its process-only probe did not detect the database failure.

On October 4, the independent West replacement became writable on timeline 4. The retained Map
packet backlog has drained. All three active copies match 16,252 audited outage packets and 152
post-resumption packets. Original-writer shutdown remains a separate unresolved task.

## Confirmed failure

The canonical `map-postgis` Service still selected the West primary. Its EndpointSlice named
`map-postgis-west-1` but marked the endpoint unavailable. The database Pod's node,
`cph-blade12.humboldt.edu`, stopped reporting status at 17:50:09 UTC, or 10:50:09 Pacific. The
Pod became unready four seconds later. The canonical database connection failed immediately. A
direct connection to the primary Pod IP timed out. The kubelet log request also timed out.

This proves that the STAC failure reached an unavailable database endpoint. It does not prove
the cause of the node outage or that the West writer stopped. The node is in West at Humboldt.
The database outage cannot be attributed to UNL maintenance from this evidence.

## Read-only qualification

East and Pacific accepted the existing STAC read identity. Both reported recovery mode and
replay position `21/3B02BC70`. Their latest replayed transaction was at
`2026-10-02 17:49:13.97805+00`, or 10:49:13 Pacific. No later catalog data is proven available.

Plain PgSTAC search failed on both standbys because it attempted an INSERT in a read-only
transaction. A second query changed only the connection settings. It set `pgstac.readonly=true`
and `default_transaction_read_only=on`. Both searches then returned 100 items. Each connection
verified the server hostname and certificate against the existing CA. The installed
stac-fastapi 6.3.1 settings parser accepted these values through `SERVER_SETTINGS`.

The [PgSTAC read-only mode documentation](https://stac-utils.github.io/pgstac/pgstac/)
describes cache-free standby search. Context counts can cost more without caches. Creating new
geometry-search hashes is unavailable in this mode.

## Recovery change

Only the STAC Deployment changes. It reads `map-postgis-east-rw.ihv-cenic.svc` with verified
TLS and read-only server settings. Its readiness probe queries `/collections`. Its liveness
probe still checks `/`. The certificate volume exposes only `tls.crt` from the CA Secret.

The first replacement was assigned to UNL and was still pulling its image. The final template
uses East compute to avoid Central maintenance and serve near the mirror. Normal deployment
rollout removes the superseded replacement.

Writer routing stays on West. Both mirrors remain standbys. No database promotion, writer
restart, claim replacement, forced detach, role change, or migration is part of this recovery.
The original native database remains scaled to zero with its fenced claim retained.

## Verification and follow-up

The focused configuration test first failed on the canonical STAC host. After the change, 17
focused TLS, security, and configuration tests passed. The safety test covers read-only
settings, CA projection, database readiness, and unchanged writer routing.

The Deployment completed its rollout. The serving Pod, `map-stac-api-58c66499b7-dc8cv`, became
Ready on `k8s-gen4-02.ampath.net` in East. Its database-backed readiness request returned
HTTP 200. The exact public search returned three HTTP 200 pages with 100, 100, and 12 items.
All 212 item IDs were unique.

Two browser reloads loaded 90 imagery layers, 44 boundaries, and 41 sensors. The STAC warning
was absent. A saved screenshot showed rendered imagery. The remaining browser error was HTTP
500 on `/field-capture-api/v1/public/scout/events`. The root TODO records that endpoint with
West recovery. This check does not prove Scout or private database workflows recovered.

`direnv exec . make all` passed formatting, lint, Mypy, the frontend build, and all test
phases. Both independent semantic review axes found no blockers. The Standards reviewer
suggested a helper for three manifest lookups. Retain the explicit resource predicates because
each guards a distinct part of the recovery contract. No runtime change followed review.

The pinned upstream API logs an `ORJSONResponse` deprecation warning. The root TODO records an
image update with standby search verification. The warning did not cause the reproduced
connection refusal.

Restore West availability and prove replica catch-up before returning STAC. Do not promote a
standby without proof of exclusive writer ownership.

Evidence: `/tmp/ihv-stac-recovery-20261002/` contains the immutable baseline, public failure,
connection trace, endpoint state, replica queries, deployment patch, and rollback template.

## Writer recovery checkpoint, October 2 at 16:47 Pacific

At 23:34 UTC, both mirrors still reported recovery mode on timeline 3. They had the same system
identifier, `7636818931317841955`, and replay position, `21/3B02BC70`. Their last replayed
transaction remained at 17:49:13 UTC. The public ingestion endpoint returned HTTP 503. STAC
search returned HTTP 200 through the East read fallback.

The West node remained unreachable. A bounded request from East to its instance manager timed
out. The Cluster's Ready condition was stale. Neither Pod status nor a missing heartbeat proved
that PostgreSQL had stopped.

A guarded patch requested a cluster-wide CNPG fence on `map-postgis-west`. It tested the
Cluster UID and resource version first. Server dry-run and live readback passed. The annotation
is `cnpg.io/fencedInstances: '["*"]'`. The database specification, canonical Service, and
original claim identities stayed unchanged. Both review axes cleared this request.

This is an accepted stop request, not an acknowledged fence. The instance manager has not
confirmed shutdown. No replica was promoted. Keep the request while writer ownership remains
unproven. Reconcile it explicitly before restoring West. Do not remove it through an ordinary
manifest apply. The [CNPG fencing documentation](https://cloudnative-pg.io/docs/1.29/fencing/)
describes the annotation and the stopped-primary behavior.

A fresh incident-owned copy, `map-postgis-west-recovery-20261002`, now bootstraps from East.
The [recovery manifest](../../../map/k8s/postgis-west-recovery-20261002.yaml) creates a
separate server certificate and fresh 50 GiB data and 10 GiB WAL claims. Its distributed
primary remains `map-postgis-west`, so this new copy cannot become a writer from this
specification. No production routing changed. Original authoritative and retired native claims
remain intact.

The certificate became Ready. Both block volumes attached on `k8s-usra-01.calit2.optiputer.net`
in West. The bootstrap controller exited zero, and `pg_basebackup` began copying from East. Its
measured source size is 11,838,799,872 bytes. Database startup, SQL identity, recovery mode,
verified TLS, and readback are still pending. Provisioning and attachment alone do not prove a
usable recovered database.

The maintained copy uses separate managed monitoring and incident exclusion lists. Their AND
relationship matches the initial live combined list. Only this new copy excludes the two
unreachable Humboldt nodes. The registry sets an October 3 review date for those exclusions.

The East readback baseline contains 212 catalog items and seven collections. A checksum covers
100 recent uplinks. A full event-count query exceeded its 20-second limit, so no total event
parity is claimed. The indexed sample query completed. Verify that sample after startup.

At 23:47 UTC, Studio retained 1,915 pending Map deliveries. ThingsBoard and Influx had no
pending deliveries at that instant. This ledger check proves pending work is retained. It does
not replace the earlier exact packet readback audit.

Sixteen focused recovery and node-registry tests passed. The first full gate caught unmanaged
hostname exclusions in the new manifest. Registering the scoped profile corrected that failure.
The corrected `direnv exec . make all` passed lint, types, frontend build, and all test phases.
Both independent review axes cleared the corrected slice. The task remains open because
production writes and complete recovery are unproven.

Evidence: `/tmp/ihv-map-writer-recovery-20261002/` holds guarded requests, readbacks, claim
identities, bootstrap progress, review snapshots, and validation logs. Preserve the pending
bootstrap Job and its claims. Do not delete or restart the old writer to force recovery.

## Read recovery checkpoint, October 2 at 17:29 Pacific

The fresh West copy completed bootstrap at 00:18:09 UTC on October 3, or 17:18:09 Pacific on
October 2. The retained Job event names UID `7e970086-e6c5-46bd-8c20-2ce7d3b213de` and reports
`Completed: Job completed`. The operator removed the Job and bootstrap Pod before their
terminal JSON could be captured. The exact UID event, completed Pod observation, and subsequent
database readback establish completion. The copied source size was 11,838,799,872 bytes.

The database Pod became Ready on `exp-19-11.sdsc.optiputer.net` in West. Startup events show
successful attachment of both fresh block claims and container startup. The data PV is
`pvc-0192fbeb-642b-40c1-be88-c15fec857d00`. The WAL PV is
`pvc-0463bb1f-f05a-44e8-827e-92e702e371b1`. This proves fresh West block storage startup and
reads. It does not prove that the original volume or all Ceph services recovered.

At 00:20:50 UTC, SQL reported recovery mode, read-only transactions, system identifier
`7636818931317841955`, timeline 3, and replay position `21/3B02BC70`. The copy contains 212
PgSTAC items and seven collections. The indexed sample of 100 recent uplinks matches East's
checksum, `90df27cc2647ac85e45300fffff88957`. No total event parity is claimed. The WAL
receiver is streaming from East. The last replayed transaction remains at 17:49:13.97805 UTC,
or 10:49:13 Pacific. These reads do not prove later data is available.

The application identity also read the new copy through TLS with `sslmode=verify-full`. The
correct service hostname passed. A deliberate incorrect hostname failed certificate validation.
The connection remained in recovery mode with read-only transactions.

### Public Scout reads

The [public read recovery manifest](../../../map/k8s/field-capture-public-readonly.yaml)
creates a separate Deployment, Service, and narrow Ingress for public Scout reads. It uses the
existing immutable API image, East compute, and the East database standby. It omits the
migration init container. The connection requires verified TLS, the existing CA certificate,
and read-only transactions. Readiness queries the actual public events route. The canonical
private API and database writer routing retain their previous targets.

The first Ingress trial used an annotation from a different HAProxy implementation. The
controller ignored it. Logs showed the external path reached the API without the required
prefix rewrite and returned HTTP 404. The trial Ingress was removed with its UID as a deletion
precondition. The corrected regression assertion failed on that annotation, then passed with
`haproxy-ingress.github.io/rewrite-target: /v1/public/scout`. The live controller implements
this
[HAProxy Ingress rewrite contract](https://haproxy-ingress.github.io/docs/configuration/keys/#rewrite-target).

A private canary first proved schema compatibility and the public visibility rules. The
permanent Pod, `map-field-capture-public-readonly-6cb78bb4c4-n7bqz`, then passed the same
checks on `55m-ps.sox.net`. The temporary canary was removed with a UID precondition after
public verification. The permanent read Deployment remains available.

At 00:23:09 UTC, the public hostname returned HTTP 200 with exactly three expected public Scout
events. A query filter returned an empty list as expected. A public event's route suffix
returned HTTP 200. The existing private event was hidden and its public route returned
HTTP 404. The unauthenticated owner route returned HTTP 401. POST to the public list returned
HTTP 405. A zero-row DELETE was rejected with SQLSTATE `25006`, without changing data. The
actual database connection confirmed recovery mode, read-only transactions, and TLS.

A fresh Chrome load and reload displayed Scout 3, imagery 90/90, boundaries 44/44, and sensors
41/41. Neither the STAC warning nor a Scout warning appeared. The browser captured no error or
warning logs. At 00:29 UTC, public STAC still returned 100, 100, and 12 items, with 212 unique
IDs. The landing page returned HTTP 200. Map ingestion still returned HTTP 503. The private
owner route still required authentication.

Retire this temporary public read Ingress, Service, and Deployment after the canonical Scout
API passes public reads against the recovered writer. Retire it before any East promotion. Keep
the narrow public read scope and private visibility rules until then.

### Remaining writer recovery

At 00:29 UTC, the original node still reported Ready Unknown with its last heartbeat at
17:47:37 UTC. A six-second instance-manager probe from East timed out. The canonical writer
endpoint remained unavailable. The stop annotation remains installed, but the Cluster has no
fresh demotion token. Writer shutdown is still unconfirmed. No database was promoted.

Reconcile the stop request and prove exclusive writer ownership before restoring writes.
Preserve original claims and queued Map deliveries. The Dagster GraphQL and notification-audit
failures remain open for verification after writer recovery. The Map task remains in progress.

### Additional stop and isolation paths, October 3

The current tenant identity can request Pod termination, execute commands in namespace Pods,
proxy a Pod endpoint, and create NetworkPolicies. It cannot read or control nodes, node
proxies, persistent volumes, VolumeAttachments, or Ceph credentials. These limits do not give
this identity a power control or storage-fencing path.

Fresh probes from healthy West and East compute timed out on the original Pod's PostgreSQL,
manager, and metrics ports. The node's kubelet port also timed out. The same sources reached
the independent healthy audit database. Pod exec and the API-server Pod proxy also timed out.
No database stop command reached the original instance through these paths.

The additional client-connection quarantine selects only `cnpg.io/cluster=map-postgis-west`. It
permits TCP 8000 and 9187 for manager status and metrics. It blocks new PostgreSQL ingress when
enforced. It does not restrict outbound traffic, so the manager can still watch the API and
process the existing stop request. It leaves the East, Pacific, staged West recovery, and
independent audit databases outside its selector.

The live qualification passed on a fresh disposable Pod without credentials, claims, or an API
token. Its temporary policy used the same ingress rules with a separate canary selector. Both
West and East reached all three ports before the policy. With the policy, port 5432 timed out
while manager and metrics remained reachable. Removing the policy restored all three ports. The
canary Pod and policy were then removed with identity guards. This proves filtering on the
tested healthy node; it does not prove enforcement on the original node.

A normal termination request must retain the original 1,800-second grace period and use fresh
Pod UID and resource-version preconditions. The guarded request must preserve the wildcard
Cluster fence, canonical Service, and original claim identities. Remove the quarantine before
routing writer traffic back to this Cluster, after verified safe recovery. A deletion timestamp
alone does not confirm process death. Do not force-remove the Pod object or force-detach its
storage.

[Kubernetes documents](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
that policy enforcement has no API acknowledgment and existing-connection behavior depends on
the implementation. Local and node traffic also have exceptions. A client quarantine is not a
storage fence. The
[Pod deletion guidance](https://kubernetes.io/docs/tasks/run-application/force-delete-stateful-set-pod/)
also distinguishes a normal shutdown request from force removal without kubelet confirmation.

The intended delete dry run queued a real normal termination request at 15:30:20 UTC. This was
a sequencing error in the temporary request script. It put `dryRun=All` in the URL while
sending a DeleteOptions body without `dryRun`. The installed Kubernetes v1.34.11
[delete handler](https://github.com/kubernetes/kubernetes/blob/v1.34.11/staging/src/k8s.io/apiserver/pkg/endpoints/handlers/delete.go#L78-L115)
reads the body instead of the URL options when a body is present. The request kept fresh UID
and resource-version guards and the original 1,800-second grace period. The resulting
`deletionTimestamp` is 16:00:20 UTC, the grace deadline. Readback preserved every original
resource UID and spec, both claims, the canonical Service, and the wildcard Cluster fence.
There is still no shutdown acknowledgment. No second deletion or forced detach was issued. The
original mutation script is disabled and retained as evidence.

A separate disposable ConfigMap qualified the corrected request form with `dryRun: [All]` in
the body. The full object remained unchanged after the dry run; guarded cleanup removed only
that fixture. This check did not send another request to the original Pod.

Full aggregate validation passed: 4,466 main tests and 148 Dagster tests, with 38 skips.
Focused recovery checks passed eight tests. Final lint passed, including an explicit check of
this new incident file. Standards and Intent reviews each reported zero findings and zero
blockers against immutable snapshot
`98fb8dac05de01476c6ec6b3a676e803907fcc5825d0d084e8cb180a56d4af72`.

At 15:48 UTC, the production quarantine was created with UID
`7122f29d-cb2b-4450-a7e1-bb72ab60f687`. Exact rule readback passed. Fresh reads before and
after activation preserved the original Cluster, Pod, both claims, and canonical Service UIDs
and specs. The wildcard fence remains present. The selector matches only the original writer
Pod. Public STAC returned HTTP 200 with all seven collections before and after activation.
Original-node enforcement and process shutdown remain unconfirmed. No second Pod deletion,
forced detach, or writer promotion was issued.

Evidence: `/tmp/ihv-map-isolation-20261003-151719/`.

At 00:31 UTC, Studio retained 2,147 pending Map deliveries. Three newly received deliveries
were also pending in each healthy sink at that instant. This snapshot records queued work; it
does not replace the exact packet readback audit. The canonical Service specification and all
seven pre-existing Map claim identities still match the recovery baseline.

Seventeen focused configuration and API tests passed. Both independent review axes cleared the
corrected manifest. The final `direnv exec . make all` passed formatting, lint, types, the
production frontend build, 4,430 main tests, and 148 Dagster tests. The main suite retained 38
documented skips. These results apply to the frozen corrected source. The incident record also
passed explicit Markdown checks because it is not yet tracked.

Evidence: `/tmp/ihv-map-writer-recovery-20261002/` contains exact Job events, CSI startup
events, SQL and TLS readbacks, public API checks, the failed Ingress trial and guarded
rollback, corrected review snapshots, and validation logs.

## Writer shutdown recheck, October 3 at 22:22 UTC

The original Pod retains the same UID and remains Terminating more than six hours after the
normal termination request. Exec and log access still time out. The wildcard fence and client
quarantine remain present. The canonical EndpointSlice has no ready or serving writer. Its old
container readiness is a retained observation, not fresh process evidence. No database was
promoted, no second deletion was issued, and original claims remain intact. Independent audit
backup work can proceed without changing Map writer ownership.

## Recovery recheck, October 4 UTC

The original Map writer remains Terminating with its original UID. Instance exec still times
out at the node kubelet. Tenant permissions still exclude node controls, node proxies, and
VolumeAttachment changes. Writer shutdown and storage isolation remain unconfirmed. Public STAC
returned all 212 items with no duplicates at 03:00 UTC. Studio retained 10,697 pending Map
deliveries at 03:04 UTC. ThingsBoard and Influx each had one pending delivery at that instant.
Preserve the retry ledger while writer recovery remains blocked.

Evidence: `/tmp/ihv-recovery-20261004-024853`.

## Shutdown verification and replacement handoff, October 4 UTC

We requested an exact node-operator request, independent shutdown verification, and replacement
activation after that proof. The original Pod UID remains
`0cb47d48-2834-4dc8-b2f0-e7b0b66cee5e`. Its deletion timestamp is October 3 at 16:00:20 UTC.
The original database and WAL claims retain their identities. No promotion, second deletion,
forced detach, claim reuse, or writer-routing change occurred in this check.

### Node-operator request

> Please stop PostgreSQL for `ihv-cenic/map-postgis-west-1` on `cph-blade12.humboldt.edu`. Keep
> it stopped during recovery. Alternatively, positively fence the node from its database
> storage. Pod UID: `0cb47d48-2834-4dc8-b2f0-e7b0b66cee5e`.
>
> Return the method, UTC time, and verification evidence. Confirm either that no PostgreSQL
> process/container exists or that storage denies writes to both claims. Clear the stuck Pod
> only after that confirmation. Preserve PVCs `map-postgis-west-1` and
> `map-postgis-west-1-wal`. Keep the existing CloudNativePG fence annotation. Removing the
> Kubernetes Pod entry alone is insufficient.

### Fresh verification

West and East clients reached the healthy database control. Both clients timed out on the old
Pod database, manager, and metrics ports. Both also timed out on the node's kubelet and SSH
ports. The original writer fencing metric query returned no sample. These results give no
shutdown acknowledgment and no proof that the old process cannot write.

All three standbys passed direct read-only SQL checks. They report system identifier
`7636818931317841955`, timeline 3, and replay position `21/3B02BC70`. Each contains 212 catalog
items and seven collections. The same 100-uplink sample has fingerprint
`90df27cc2647ac85e45300fffff88957`. The last replayed transaction remains October 2 at
17:49:13.97805 UTC. This sample does not prove full history parity.

The separate West replacement runs on `exp-19-11.sdsc.optiputer.net`. It uses independent
claims and remains read-only. At 16:13 UTC, the existing verified-TLS read client reached this
replacement with the application identity. Its correct hostname passed verification. A wrong
hostname failed verification. No new replacement was needed for this qualification.

The first TLS probe used the canonical field-capture API. Its connection was encrypted, but it
did not verify the server hostname. The deployed API has neither `PGSSLMODE` nor
`PGSSLROOTCERT`. The maintained API and migration init container lack those settings.

A separate top-level TODO records the required trust configuration and rollout verification.
The successful replacement TLS check does not close this client configuration issue.

### Remaining activation sequence

1. Establish sustained shutdown or positive storage fencing for the original writer. A port
   timeout, Pod deletion, stale status, or unchanged standby position cannot establish this
   proof.
2. Recheck the replacement identity, replay position, application credentials, and verified
   TLS. Preserve the old claims and prevent the original writer from restarting as a primary.
3. Promote the verified replacement with guarded identity and specification checks. Use a fresh
   demotion token if available. Never reuse the old promotion token as shutdown evidence. Treat
   promotion without a fresh token as disaster failover, with an explicit WAL/history gap.
4. Reconfigure followers and writer monitoring. Verify an owned canonical write and its replay
   before restoring production write traffic. Verify client reconnection and writable
   readiness.
5. Restore ingestion and replay retained Studio deliveries. Measure the remaining queue and
   verify destination rows against archived packets. Record any gap that cannot be recovered.

Shutdown proof, promotion, writable application checks, and gap replay remain pending. The
operator request is prepared for our review. No message was sent to a platform operator.

Evidence: `/tmp/ihv-map-recovery-20261004-operator/`.

## Earlier activation checkpoint, October 4 UTC

We authorized activation of the independent replacement while the original writer remains
unresolved. The replacement is now writable on timeline 4 with system identifier
`7636818931317841955`. Application credentials committed test rows over verified TLS through
both the replacement and canonical hostnames. East and Pacific replayed both rows from the
replacement. Test cleanup reached both standbys. The canonical Service kept its UID, address,
and port. Its ready endpoint now selects the replacement. Both sensor-ingestion Pods became
ready after routing changed. Studio replay resumed with HTTP 204 responses. At this checkpoint,
four temporary Map-only workers used existing delivery leases and retry records to drain the
retained backlog. Complete packet reconciliation was still in progress. HTTP acceptance alone
does not prove complete recovery.

The original Cluster, claims, pending stop request, and client quarantine remain preserved. Its
physical shutdown remains unknown. This operation creates a new database timeline from the
retained replica checkpoint. Never return applications to the stale original writer. Resolve
its shutdown and history reconciliation as separate work.

Maintained files now select the independent writer and preserve the original Cluster fence.
Regional bootstrap and streaming sources select the replacement. Disk alerts include its data
and WAL claims. STAC retains verified TLS and read-only credentials on East. The temporary
public Scout route also reads East. Retire the temporary Scout route only after the canonical
public route passes its live checks. The canonical field-capture TLS configuration and
migration-startup follow-up remain open.

Evidence: `/tmp/ihv-map-activate-20261004/`. The guarded requests passed server dry runs and
both operational reviews before activation.

## Verified packet replay and closeout

All 16,252 archived packets in the audited outage window match on West, East, and Pacific. The
window covers October 2 at 17:45 UTC through October 4 at 20:12 UTC. All raw packet hashes and
decoded raw envelopes passed the Studio source audit. Every destination matched the expected
event identity, source nanoseconds, sanitized envelope, and decoded readings. Checks also
covered device metadata, frame counters, raw data bytes, tags, and radio metadata. No packet
was missing or mismatched. The final source export contained the same packet set, with every
Map delivery marked delivered.

A second audit matched 152 packets received after writes resumed, on all three copies. That
window covers October 4 at 20:12 through 20:41 UTC. All temporary workers exited. The final
ledger had one recent packet pending, received seven seconds before the check. No historical
Map backlog remained. Packet retries and immutable attempt records remain intact.

The workers stopped after 25 HTTP read timeouts during 20:32–20:33 UTC. All affected packets
later delivered successfully. Resumed workers completed without further failures. The timeout
cause remains unproven and has a separate task. Replay summaries also overwrite batch counters
with cumulative ledger counts. A separate task tracks that reporting defect. Closeout uses
ledger states and destination comparisons instead of those cumulative worker totals.

Public STAC returned all 212 items across three successful pages. Public Scout returned
HTTP 200. The canonical Scout response matched the temporary public read route. Both ingestion
Pods stayed ready. All three active database targets had fresh metrics, correct roles, and zero
replay lag. All ten Map database alert rules were healthy and inactive. The active disk rule
includes replacement data and WAL claims. These checks establish Map recovery. They do not
establish overall system health or shutdown of the original writer.

The corrected `make all` passed lint, types, frontend build, JavaScript, shell, and Python
checks. It passed 4,502 general tests and 148 Dagster tests. The 38 documented skips remain.
The first run found an old metrics-selector assertion. The corrected focused gate passed 80
tests. Both operational review axes cleared activation and reconciliation with no blockers.

## October 7 canonical Field Capture TLS

The canonical API and explicit schema Job now require `PGSSLMODE=verify-full` with the
certificate-only `map-postgis-native-ca` projection at `/db-ca/tls.crt`. Both clients retain
`map-postgis` as their database hostname. The unchanged immutable API image accepts that
hostname and rejects a deliberate wrong hostname. The direct SQL read reports encrypted
transport and the writable recovered database.

Schema migration now runs as an explicit single-attempt Job before deployment. It preserves the
existing migration command, image, credentials, and schema code. The Job limits lock waits to
five seconds. Each statement has a sixty-second limit. The Job has an eleven-minute startup and
execution deadline.

`map-field-capture-schema-tls-20261007` completed successfully, and its retained Pod exited
zero. The release helper verifies the completed Job against the rendered migration settings
before changing any stack resources. It rejects changed images, trust settings, arguments,
working directories, and unexpected init containers.

The guarded production patch tests the Deployment UID, resource version, and complete prior
specification. It adds the TLS settings and CA mount and removes migration from API startup.
The rollout completed at 13:17 Pacific on October 7. The new Pod is
`map-field-capture-api-85c8c9b477-h9xh4`. Its actual environment verifies the correct hostname
and rejects the wrong hostname. Three database-backed public event reads and process health
return HTTP 200.

The image, replica count, strategy, selectors, credentials, and database routing remain
unchanged. The guarded cleanup removed the temporary read-only probe with its recorded UID. The
completed migration Job retains its normal one-day lifetime.

Both review axes pass with the added invocation checks and regressions. All 29 focused tests
and the new helper's type check pass. The full repository gate passes 4,571 general tests and
148 Dagster tests. Eight tests retain their configured skips. Two need an isolated PostGIS
database. One needs Dagster in the main environment, and five need TiTiler dependencies. The
gate emits no warnings. The directory retains the gate results and other private evidence:

`/Users/josephording/Downloads/ihv/tmp/ihv-health-evidence/2026-10-07-field-capture-tls-20261007T200128Z`.

## October 9 fallback retirement verification

The temporary public Scout Deployment, Service, Ingress, and Pods are absent. Three canonical
public reads matched the saved fallback response. The canonical deployments and Ingress retain
their original UIDs and complete specifications. The first canonical proxy read failed with a
closed database connection. Later checks passed. Its cause remains unknown.

The fallback resources were already absent when the guarded cutover began. No DELETE was issued
by this operation. Their deletion actor and time remain unverified. Broader Dagster GraphQL and
notification-audit checks remain open. See the
[retirement verification](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/scout-fallback-retirement-2026-10-09.md).
