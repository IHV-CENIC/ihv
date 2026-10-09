# Dagster service startup isolation

Service startup and S3 log readback passed on September 14, 2026. The approval-file probe
correction is deployed and verified.

The webserver and daemon select Nautilus `us-west` compute. Their report path uses disposable
local storage and has no Ceph PVC mount. PostgreSQL still holds run history, event records,
sensor cursors, and queue state. This change does not create a new database or replace that
state.

New runs use the
[Dagster S3 log manager](https://docs.dagster.io/integrations/libraries/aws/dagster-aws). It
publishes raw stdout and stderr under
`IHV_UPLOAD/_dagster_artifacts/map-ingestion/compute-logs` in the existing `ihv-cenic` bucket.
`S3_ENDPOINT_URL` selects the endpoint from the existing Secret. The SDK region is a signing
setting, not a storage-location claim. Logs upload every 30 seconds and at capture completion.
The upload size limit is disabled to preserve complete logs. Temporary log files remain local.

`map-dagster-instance-object-v1` holds the new configuration. The old `map-dagster-instance`
ConfigMap must remain available to existing Jobs until they finish. Do not overwrite or delete
it during this rollout. Old pending Jobs keep their existing image and configuration. New run
Jobs use the new image and instance configuration.

## Approval-file access

The direct-ODM schedule must check the worker's approval file, not the service's empty scratch
path. The correction uses `MAP_DIRECT_ODM_APPROVAL_PROBE=webdav` in both services. It checks
the existing internal `ihv-dagster-webdav:8080` endpoint with the existing credential Secret.
The worker still reads and validates its local approval file before processing.

Only HTTP 404 means the approval is absent. Authentication errors, redirects, and unavailable
storage fail the schedule evaluation without authorizing work. Connection and read timeouts are
three and five seconds. The probe does not run during service startup. Local workflows retain a
local file check. Worker storage now uses West. The original approval has been recovered from
retained Pacific storage. The WebDAV path does not expose retained Central files during
maintenance.

## Verified service behavior

Both service Pods started in Nautilus `us-west` without PVC mounts. The webserver loaded the
repository and returned five existing run records. All seven daemon types reported fresh
heartbeats with no errors. Separate Pods uploaded and read back a 56-byte raw log through S3
without a shared volume. The old pending run kept its original serialized instance settings,
image, and volumes. The legacy instance ConfigMap data stayed unchanged.

Evidence is in `/tmp/ihv-dagster-startup/verification.json` and the adjacent instance,
workspace, and log-readback records. These checks do not prove worker recovery or regional
replication.

The corrected services use image digest
`sha256:935124e274f5640dfaeb08850e4e9ff109972a1e208affd19aacc7c62c3018b0`. Both Pods passed
readiness in West with no PVC mounts or restarts. The deployed probe source hash matches the
reviewed file. A live request reported unavailable approval storage after 5.136 seconds. It did
not report a missing approval. Schedule evaluation found an existing active batch and produced
no new run request. The old pending run stayed unchanged.

The full gate passed 3,722 main tests and 144 Dagster tests. Both independent reviews found no
blockers. Probe and service evidence is in `/tmp/ihv-dagster-approval-probe/verification.json`.
Remote shell checks produced no output and could not distinguish mount I/O from exec transport
failure. The bounded HTTP result is the direct evidence for unavailable approval access.

## Remaining durable files

Run and step Pods now mount `map-dagster-data-west-v1` for shared intermediate outputs and
current reports. The West working directory was restored and verified from accessible S3
copies. The retained Central claim still contains history that has not been reconciled. The
direct-ODM approval was recovered separately from retained Pacific storage. Its live PostGIS
catalog was intact. A normal West batch run succeeded, and its schedule is running.

Existing S3 report parts and caches remain at their current locations. Independent regional
object copies, historical log recovery, and failover verification remain pending. One S3 bucket
alone is not proof of independent regional replication.

### September 29 East CephFS artifact copy

The West `map-dagster-data-west-v1` claim holds 85,475 files and used 55,595,499,520 bytes in a
read-only source preflight. The WebDAV subpath covers only part of the claim. The maintained
[`East copy`](../../../storage/k8s/dagster-artifacts-east.yaml) therefore mounts the full West
claim read-only and copies its eligible files to a dedicated 100 GiB `rook-cephfs-east` claim.
It keeps changed destination files under `versions/`, verifies an MD5 receipt against the
source and copied files, and publishes `latest-success` only after verification. Files modified
within one hour are left for a later pass. The Job has no Kubernetes API token or S3
credential. Its daily CronJob was enabled after a full East-only hash audit and
published-receipt readback. The
[`East-only readback`](../../../storage/k8s/dagster-artifacts-east-readback.job.yaml) template
mounts only East read-only and verifies the published receipt.

A disposable mount probe copied and hashed a West file on the East claim, then removed the
probe. An isolated two-run fixture using the deployed rclone image copied five representative
paths, verified all five on both runs, and retained one overwritten version. The first full
copy Job, `map-dagster-artifacts-east-first-20260929`, began on West compute September 29. It
reached the six-hour deadline before it published a verified receipt. An East-only inspection
found 51.8 GiB in `current/` and an unpublished 85,472-file source checksum receipt. The copy
and readback Jobs now allow 18 hours for full verification. Neither the fixture nor a partial
copy proved the full East recovery set. The retained Central history, PostgreSQL run state, S3
logs, and West outage behavior require separate checks.

The September 30 retry copied 86,381 paths and wrote an unpublished source checksum receipt. It
failed before receipt publication. Its Pod logs were unavailable when the failure was
investigated. An East-only inventory found exactly 86,381 paths in both the receipt and
`current/`, with no missing or extra paths. Path parity does not prove file content. An
East-only full hash check against the unpublished receipt passed on October 1: all 86,381 files
matched with zero differences. The copy and readback manifests limit checksum checks to the
receipt's file list. This permits retained files outside a receipt without treating them as a
failed copy. A locked East-only Job checked the receipt's pinned SHA-256 digest and published
the exact audited file as `latest-success`. A fresh East-only Pod read the published marker and
receipt, then matched 16 sampled JSON hashes. The full audit occurred before publication; the
sample check after publication confirmed the published receipt and continued East access. The
daily CronJob is enabled. At that checkpoint, its first scheduled run and newer files still
needed checks.

Both the promotion and readback checked receipt SHA-256
`8fdd814fff241fde5c8b9352d2b50e658ebe9d831da207bb33de20aa33a567b7`.

The audit, locked promotion, and published-receipt readback Jobs were
`map-dagster-east-unpublished-verify-20260930`, `map-dagster-east-promote-verified-20261001`,
and `map-dagster-east-published-readback-20261001`. Their logs are in
`/tmp/ihv-dagster-east-retry-diagnosis-20260930/`.

### October 7 scheduled copy qualification

The retained scheduled Job `map-dagster-artifacts-east-29855773` completed on October 7 at
19:31:54 UTC. Its owner UID matches the daily CronJob. The copy verified 91,688 files before
publishing its receipt. A separate reader on confirmed East compute mounted only the East
claim, read-only. Its full byte-read checksum check matched all 91,688 files with zero
differences. It completed on October 8 at 01:30:18 UTC, or October 7 at 18:30:18 Pacific.

A second East-only probe confirmed the same published receipt identity, SHA-256, and file count
after the full check. The maintained reader uses 16 checksum workers for byte reads and retains
its existing resource limits and 18-hour deadline. The 30-hour last-success rule is deployed
and loaded healthy. This qualifies the retained scheduled copy. It does not establish the
earliest successful run in all history or qualify PostgreSQL recovery. See the
[monitoring qualification](../../../k8s/monitoring/incidents/2026-10-07-application-field-monitoring.md).

## Regional object access

The September 15 access check found only a West endpoint in the local storage configuration.
The namespace has no dedicated East or Central S3 credential Secret. That did not establish a
need for separate credentials. The existing `s3-credentials` Secret later authenticated to the
independent West, Central, and East endpoints through the S3 API. The
[NRP S3 guide](https://nrp.ai/documentation/userdocs/storage/ceph-s3/) lists those public
endpoints. The portal's East error did not prevent S3 API access. The tenant-owned regional
copies and readbacks use the same Secret. They do not depend on the administrator-only HA pool.

### September 17 access recheck

The authenticated portal still reports East unavailable after Refresh. Selecting Central also
reports that pool unavailable. The selector offers West, Central, and East. All three existing
S3 credential Secrets in `ihv-cenic` reference West endpoints. No S3-named credential Secret
exists in `nrp-thingsboard`. This is a check of known credential references, not a search of
unrelated secret contents.

Unauthenticated requests to the documented West, East, and Central HTTPS endpoints returned
HTTP 200. That proves endpoint response only. It does not prove tenant authentication, bucket
access, or usable storage. At that point, regional object-copy deployment was blocked on tenant
access. No credentials, buckets, workloads, or source files changed during this check.

The September 17 next step was to obtain a regional credential and verify authenticated bucket
access. The September 30 API probe below superseded that access assumption: the existing Secret
works in all three pools. Historical log completeness and independent object copies remain
open. Existing approval backups on S3 and Pacific CephFS provide separate coverage. The
September 17 evidence is in `/tmp/ihv-regional-artifacts-20260917/`.

### September 30 portal recheck

The authenticated portal now shows a Central S3 account with no buckets. East still reports
temporary unavailability after Refresh. A namespace Pod used the existing `s3-credentials`
Secret to list buckets through all three regional endpoints. West returned five buckets.
Central and East each returned zero. The existing credential authenticates in each pool despite
the East portal error. A tenant-owned Job created an `ihv-cenic` bucket in each destination and
read back `Enabled` versioning. Two approval archives passed full copy comparisons in both
regions. Separate Central and East Pods downloaded and hashed both archives through their
destination endpoints. The October 1 log copies and destination-only readbacks passed, and both
regional schedules were enabled. The remaining checks are in the
[regional S3 artifact record](../../../storage/regional-s3-artifacts.md).

## Deployment verification

Save the live Deployments and original instance ConfigMap. Create the new ConfigMap before
replacing the service Pod templates. Preserve the original ConfigMap and all worker PVCs.
Verify West placement, zero service PVC mounts, and unchanged PostgreSQL configuration.

Check webserver queries and daemon heartbeats against the existing database. Verify raw log
upload and readback from separate Pods with no shared volume. Check that the existing pending
run keeps its original serialized instance settings and volumes. Do not claim worker recovery
from healthy service Pods alone.

Use namespace-owned resources and existing tenant permissions for every step. Central
maintenance remains a known external condition, not an administrator dependency for service
startup.

## Scheduled restart recovery

The September 15 restart Job scaled both services to zero, then timed out waiting for an old
completed webserver Pod to disappear. It exited before restoring either replica count. The
services were restored with deployment identity and version checks.

The replacement validates both `Recreate` strategies and restarts the webserver before the
daemon. It waits for each rollout, skips stopped services, and never changes desired replica
counts. Its Role no longer grants scale access. A rollout timeout leaves Kubernetes responsible
for the requested replacement. Concurrent strategy changes require separate hardening in TODO.

The first verification Job failed before running the restart. The deployment patch had mixed
the newer wrapper path with the existing runtime image and installer. The corrected deployment
preserves that runtime's `/scripts/wrap_k8s_job_with_logging.sh` entrypoint. Its restart body
matches the reviewed manifest. The maintained manifest uses its newer image and layout
together.

Job `map-dagster-restart-verify-v2-20260915` completed at 23:18:58 UTC in 156 seconds. Both
services had one desired and one ready replica. The old daemon exited at 23:18:27 UTC, before
the replacement started at 23:18:54 UTC. GraphQL loaded the repository, and all seven required
daemon types reported healthy heartbeats newer than the replacement's start time.

The full gate passed 3,889 main tests and 144 Dagster tests. Both reviews found no blocking
restart issue. Earlier full runs stopped on a transient fencing-test timeout and a PyPI DNS
failure. Their focused reruns and the final full gate passed. These recoveries do not establish
a cause for the fencing-test delay. Evidence is in
`/tmp/ihv-dagster-restart-fix-20260915/verified.json` and its adjacent logs and pod watch.

Worker storage and regional artifact copies remain pending. A successful service restart does
not prove that Central-dependent schedules or workers can run during the storage outage.

## West worker recovery during Central maintenance

The September 16 recovery suspended Central-only Influx schedules and stopped the blocked
Dagster worker. Its run was canceled after Kubernetes confirmed that no worker remained. The
exact run-owned media lock was then released. The Studio upload completed successfully from
01:02:56 to 01:13:56 UTC, taking 11 minutes. Dagster scheduling was temporarily paused for the
storage cutover.

The new `map-dagster-data-west-v1` claim uses West `rook-cephfs` and has 100 GiB capacity. An
isolated restore verified 371 current report files, totaling 1,611,065,312 bytes, from West S3
into `map-ingestion-west`. Conditional downloads, source checksums, and local readback hashes
passed. A separate background restore preserves historical report parts and caches under
`map-ingestion`. Neither restore writes to S3 or to the retained Central volume.

The deployed instance configuration is `map-dagster-instance-west-v2`. New workers select West
compute and mount the restored working directory. WebDAV exposes the same directory at its
existing URL. Its rolling update permits a replacement while an old Central mount remains stuck
terminating. The old Pod had never started its container. No forced detach is required.

The direct-ODM approval was absent from the accessible S3 inventory. Recovery found its exact
copy on retained Pacific claim `map-dagster-data-v5`. The recovery copied 140 files and
verified 35,878,865 bytes. The original approval and 138 history files now exist on the West
working volume. The isolated recovery copy preserves the previous summary as well.

The live PostGIS catalog was intact. All 44 completed candidates have published catalog
records, STAC entries, and accessible COG files. The approval matches the latest successful
batch summary: 44 completed candidates and one failed H4 candidate. Recovery preserves that
failure without reapproval or processing retries. Run `abd62b39-31be-4485-ac53-5e0a8899d93e`
succeeded on West with all candidate records unchanged. Its admitted Pod used the West claim
and working-directory mount. Its serialized launcher selected the new instance configuration.
No additional processing Jobs remained in the inventory. The original schedule is running
again.

Historical Central completeness remains unproven. The recovered approval and history files now
have [verified S3 and Pacific backups](../../../storage/recovery/odm-state-backup.md). Recovery
evidence is in `/tmp/ihv-odm-state-recovery-20260915/`.

Recovery evidence is in `/tmp/ihv-central-to-west-20260915/`. The suspended Influx slice passed
17 focused tests and the full gate passed 3,937 main tests plus 144 Dagster tests. That gate
also found and corrected a type-only declaration in the sensor migration probe. These results
do not verify the subsequent Dagster storage cutover.

At 01:23 UTC, the webserver, daemon, and WebDAV each had one ready West replica. All seven
required daemon types had healthy heartbeats. A separate worker on Fullerton read all 371
report files, verified their hashes, loaded the new instance, and wrote a shared-file proof.
Authenticated WebDAV requests read that same proof and the current review, metadata, and I360
reports. The first isolated probe lacked a service token. Its corrected replacement passed, and
the failed probe was archived and removed with a UID precondition.

The final scan found no active controller or nonterminating workload that mounted a
Central-class claim in either namespace. Old terminating Pods still await platform cleanup.
Both sensor API replicas were ready, with an uplink received nine seconds before the check. The
Studio dead-man alert had cleared, and its upload was in progress. The historical archive
restore was still running, with more than 23,000 files verified. Do not count that copy as
done.

The cutover passed 16 focused checks, both reviews, and the full gate with 3,937 main tests and
145 Dagster tests. Runtime evidence includes `worker-proof-verified.json`,
`webdav-verified.json`, `dagster-health-verified.json`, and `active-central-dependencies.json`
in the recovery directory. The old instance ConfigMap and Central claim remain intact.

The historical archive restore completed at 02:15:59 UTC with 73,357 verified files, totaling
50,836,637,922 bytes. It made no source writes. Separate read-only Job
`dagster-west-recovery-verify-20260915` passed complete inventory/journal coverage and every
file size on a second West node. It rehashed 35 files totaling 819,603,213 bytes. The original
restore verified every file. This does not prove completeness against unavailable Central
storage. See the [service checkpoint](operational-status-2026-09-15.md) for current health.

### Concurrent restart changes

The deployed restart reads each deployment again immediately before its ordered restart. It
checks the UID, resource version, `Recreate` strategy, and replica count in the same JSON patch
that updates the restart annotation. Existing annotations remain intact. A concurrent change
rejects that patch and stops the Job before the next service. It does not retry against a new
state automatically. Stopped deployments remain stopped.

The maintained pinned job image includes jq, verified in a disposable West Pod. The regression
harness reproduces the old script's missed race. It checks strategy changes before and during
the patch, concurrent identity, replica and version changes, missing annotations, stopped
deployments, and rollout failure. The full gate passed 3,947 main tests and 145 Dagster tests.
Both reviews passed.

The September 16 verification Job completed on `cph-blade13.humboldt.edu` in West. Both
deployments retained their identities, `Recreate` strategy, and one desired replica. All seven
daemon heartbeats were 14 seconds old and error-free. GraphQL returned the running version, and
authenticated WebDAV reads passed for three reports. Deployment changed only the inline script,
preserving the existing wrapper layout and images. Both the maintained and deployed image
passed the jq probe. Test Pods were removed. Evidence is in
`/tmp/ihv-dagster-restart-race-20260916/`.
