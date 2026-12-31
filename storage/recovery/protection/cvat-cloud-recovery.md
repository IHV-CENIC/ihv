# CVAT cloud recovery copies

CVAT tasks can reference cloud objects outside the backend claim. Database and backend backups
need matching cloud versions before an application restore can pass frame and export checks.

The [copy module](cvat_cloud_copy.py) preserves audited West versions in private regional
objects. It supports [East](https://s3-east.nrp-nautilus.io) and
[Central](https://s3-central.nrp-nautilus.io). Each endpoint has its own versioned `ihv-cenic`
bucket. Authentication is required. The module leaves production cloud references and source
objects intact.

## Inventory and copy

Supply a JSON array with `key`, `versionId`, `bytes`, and complete `sha256` fields. Use exact
versions captured for the matching database point. Recheck current task dependencies before
using an older inventory. Keep credentials in the existing AWS environment or credential store.

```bash
python3 -m storage.recovery.protection.cvat_cloud_copy INVENTORY.json east EAST_RECEIPT.json
python3 -m storage.recovery.protection.cvat_cloud_copy INVENTORY.json central CENTRAL_RECEIPT.json
```

The module limits each object to 64 MiB, the inventory to 10,000 objects, and total content to
8 GiB. Four workers stage one object each in private temporary files. Each worker reads the
complete source version and checks its byte count and SHA-256 before publication.

Copies use `_backups/cvat_cloud/v1/objects/<sha256>`. Their private ACL grants only owner
access. Existing names require complete verification. The publisher records the returned
version, reads every destination byte, and checks its ACL. Anonymous live-key and exact-version
HEAD must both return HTTP 403. Conditional PUT is a request hint. Exact versions and complete
hashes establish copy identity.

A receipt maps every original key and version to its destination key and version. Receipt
publication follows complete verification of all objects. Receipt readback and privacy checks
must also pass. An error can leave completed objects but cannot produce a successful command
result. SDK diagnostics contain the error type, operation, and code without request details.

## Retention and recovery

The module does not delete objects or versions. Retain all receipt versions and their
referenced objects until a separate retention policy is qualified. Bucket versioning alone does
not protect against authorized deletion. The standalone copy path has no scheduled dependency
inventory. The coordinated East schedule below captures new recovery points without changing
production references.

Store a matching database dump and backend archive in an encrypted regional recovery bundle.
Include the cloud inventory and complete input hashes. Keep the recovery identity outside the
cluster. Download exact destination versions and verify all bytes before decryption or staging.

Restore onto disposable claims. Verify SQL table hashes and backend hashes, ownership, modes,
and timestamps before starting CVAT. Map receipt objects to their original cloud paths only in
the fixture. The [fixture gateway](cvat_cloud_fixture_gateway.py) serves local complete and
range reads on loopback. It rejects writes and path escapes. Give the carrier no S3 credential
references. Block the fixture's external network access.

Verify authentication, task and annotation parity, complete frame reads, annotation writes, and
dataset export. Delete only owned fixture resources with identity guards. Verify production
controllers, routing, claims, and source versions afterward.

The [October 9 record](../../../tmp/tasks/storage/recovery/cvat-cloud-recovery-2026-10-09.md)
records the qualified point and remaining gates. A copy receipt keeps
`applicationRestoreQualified` false. Application evidence belongs to the separate drill record.

## Bounded Central read retries

Central read self-redirects can interrupt a complete copy. The CLI retries only an HTTP 302
whose Location exactly matches the request URL on Central over HTTPS. It permits three attempts
for bucket versioning, object HEAD, exact-version GET, and exact-version ACL reads. Delays are
0.25 and 0.5 seconds. The retry disables SDK region discovery for that matched request. It does
not send a request to the redirect target. Other regions, failures, and write operations keep
their existing SDK policy.

The copy must still verify every source and destination byte, version, private ACL, and
anonymous denial. A retry does not qualify a copy. Preserve partial objects after failure.
Resume only from the exact retained inventory or a newly coordinated recovery point.

## Uncertain Central writes

Publication uses private conditional PUT calls to names fixed by complete content hashes. After
a Central PUT reports HTTP 302, the publisher reads current metadata for the destination. A
retained version must pass complete byte, version, ACL, and anonymous-denial checks before
acceptance. It does not infer a committed write from the failed response.

If the name is absent, it can rewind the verified body and repeat the conditional PUT. The
application permits at most three PUT calls and four metadata checks for that name. The
existing SDK request budget still applies to each call. Retry delays are 0.25 and 0.5 seconds.
Other failures stop. Different regions get no new application retry.

Existing object and receipt versions require the same complete checks before reuse. The
publisher checks the receipt only after every selected object passes. The ten-minute process
deadline bounds the whole copy. This recovery policy preserves all objects, versions,
production references, and schedules.

## Recurring coordinated capture

The [capture module](cvat_coordinated_backup.py) binds a database dump, database roles, a
backend archive, and exact cloud versions. It uses the existing PostgreSQL, Redis, and S3
Secrets. Database connections verify the served TLS identity. The source backend mount is
read-only. The private decryption identity stays outside the Job.

A capture requires all nine deployed RQ queues to have no queued, started, scheduled, or
deferred work. It rejects unknown queue names. It checks again before and after the local
capture. The module hashes complete user-table rows, their transaction identities, catalog
definitions, roles, and sequences. It pins current cloud versions and reads every byte. An
exported PostgreSQL snapshot supplies the database dump. The backend archive passes its
existing complete file and metadata checks.

Before publication, the database state must match its first state. Backend hashes, metadata,
inodes, and change times must remain unchanged. Every current cloud version must still match. A
change fails the run. The schedule does not pause writers or retry a busy capture. We can
select a quiet window after a failure. This protects committed task state. It does not retain
queued jobs, Redis state, or ClickHouse analytics.

The East copy verifies every cloud version through the existing bounded copier. Its complete
receipt must match the captured inventory hash. Only then can the module publish the encrypted
matching bundle and its private completion receipt. Bundle encryption uses the shared
[publication owner](cvat_backend_publication.py). Both objects require exact-version full
readback, private ACLs, and anonymous denial. Plaintext exports stay in private temporary
storage. Failure cannot publish a qualified completion receipt or prune any recovery copy.

The [CronJob](../../k8s/cvat-coordinated-backup.yaml) runs since its qualification on October
11, and its manifest records `suspend: false`. The deploy script keeps the live suspended state
of the CronJob, so a later deploy cannot stop the schedule. A new CronJob starts suspended
until `--enable`. Its daily window is 06:47 UTC. It has a three-hour deadline and two retries,
because the backup deletes nothing. Each capture process stops after 50 minutes, so each
attempt keeps 10 minutes for Pod start and the failure-log upload. Change the deadline, the
retry count, and the process limit together. One CPU, 2 GiB RAM, and 1 GiB scratch bound the
capture. Existing per-object, total-cloud, and backend limits remain enforced. Database
fingerprinting and each export are bounded at 128 MiB. The encrypted bundle is bounded at 260
MiB. Growth beyond any limit fails the run.

1. Install the immutable code and the schedule, which starts suspended when it is new:

   ```bash
   ./storage/recovery/protection/deploy_cvat_coordinated_backup.sh
   ```

2. Run one Job from the exact suspended CronJob template.
3. Verify its original terminal state, both receipts, and all exact regional bytes.
4. Decrypt the bundle and verify every member, database restore, and backend restore.
5. Enable the reviewed schedule after those checks pass:

   ```bash
   ./storage/recovery/protection/deploy_cvat_coordinated_backup.sh --enable
   kubectl apply -f k8s/monitoring/ihv-cronjob-alerts.yaml
   ```

The pinned backup image includes the deployed source and its dependencies. The backup and the
import autoscaler use `common/protocols/redis_protocol.py` in their respective images. Each
caller retains its own connection and queue policy. Existing Jobs keep the image or code volume
from their original template. The shared alerts cover failures, approaching deadlines, and a
30-hour last-success window. Verify the next scheduled run separately from a manual Job.

All receipt versions and their referenced objects are retained. There is no pruning or
automatic full-resync loop. Recovery targets are the latest verified daily point and an
independently accessible East copy. Capture failures can increase lag. The fixed byte limits
bound each run, not total retained storage. Monitor bucket capacity and review retention before
growth consumes free space. This path does not claim immutable retention or a guaranteed
recovery time.

Restore the exact bundle version named by its receipt. Check ciphertext length and SHA-256
before using the existing workstation identity to decrypt it. Check every member against
`manifest.json`. Restore database roles with conflict review on disposable storage. Restore the
custom database dump with its matching PostgreSQL tools. Check all saved table hashes before
starting CVAT. Restore the backend with the existing verifier and numeric ownership. Use the
cloud receipt for destination-only frame and export checks. A completion receipt leaves
`applicationRestoreQualified` false until a separate application drill passes.

Production now uses PostgreSQL 18.6. The retained earlier capture used PostgreSQL 18.6 export
tools with the former PostgreSQL 15.2 source. Restore either capture onto PostgreSQL 18.6. If
the role dump names `postgres` as the grantor, initialize the disposable cluster with
`postgres` as its bootstrap superuser. Verify that role before skipping its duplicate
`CREATE ROLE postgres;` statement in the disposable roles file. Keep all role changes and
grants from the archive.

Render the complete dump with `pg_restore --create --file=complete.sql database.dump`. Execute
every statement with PostgreSQL 18 `psql` and `ON_ERROR_STOP=1`. Preserve all session, owner,
and grant statements. Remove no compatibility header commands. Verify complete table, sequence,
role, and backend parity before starting CVAT.

The coordinated bundle publisher accepts East and Central. The selected region must match both
the client endpoint and the verified cloud receipt. The complete source cloud inventory must
match the capture before publication. It preserves ciphertext bytes and publishes a private
completion receipt only after full readback. Application qualification stays false. The
recurring capture schedule continues to publish to East.

East and Central qualify complete cloud-copy and coordinated application recovery for the
retained nine-task point. The first natural East capture completes on October 12 at 06:54 UTC.
Independent exact-version readback, privacy, bundle decryption, and every member hash pass.
This closes the copy and coordinated recovery qualification task. The database-copy task also
closes under our October 12 acceptance scope. Outage and recovery drills are not required. No
promotion or routing change occurs at closeout. A real promotion must preserve exclusive writer
ownership. See the
[regional acceptance closeout](../../../tmp/tasks/storage/recovery/regional-acceptance-closeout-2026-10-12.md)
and
[natural capture closeout](../../../tmp/tasks/storage/recovery/cvat-natural-capture-closeout-2026-10-12.md),
[Central copy qualification](../../../tmp/tasks/storage/recovery/cvat-central-qualified-copy-2026-10-11.md)
and
[Central coordinated recovery](../../../tmp/tasks/storage/recovery/cvat-central-coordinated-recovery-2026-10-11.md).
See the
[October 11 record](../../../tmp/tasks/storage/recovery/cvat-recurring-capture-2026-10-11.md).
