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
python3 -m storage.recovery.cvat_cloud_copy INVENTORY.json east EAST_RECEIPT.json
python3 -m storage.recovery.cvat_cloud_copy INVENTORY.json central CENTRAL_RECEIPT.json
```

The module limits each object to 64 MiB, the inventory to 10,000 objects, and total content to
2 GiB. Four workers stage one object each in private temporary files. Each worker reads the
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
not protect against authorized deletion. This copy path has no scheduled dependency inventory
or automatic refresh. Repeat it for each new recovery point.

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

The [October 9 record](../../tmp/tasks/storage/recovery/cvat-cloud-recovery-2026-10-09.md)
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
