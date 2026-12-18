# S3 write contracts

Use this guide when adding a writer or qualifying backup and recovery work. A key name, a
client flag, and a stored version have different guarantees. Keep each guarantee tied to its
verification evidence.

## Conditional creation

The October 8 isolated controls sent `If-None-Match: *` on two PUTs to each regional endpoint.
West, Central, and East returned HTTP 200 for both different payloads and created both
versions. The controls and their cleanup are recorded in the
[CVAT backup qualification](recovery/protection/cvat-backend-backup.md#october-8-qualification).
Treat the header as a request hint on these endpoints. The recorded result does not qualify
atomic creation or assign the historical SDK retry cause.

[Amazon S3 documents](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)
server rejection of a conditional write when a current object exists. That published Amazon
contract does not establish enforcement by the project's Ceph endpoints.

An absent HEAD records one observation. It cannot reserve a destination for a later PUT or
copy. A complete readback verifies the selected bytes. A version ID selects a specific stored
version. Neither check establishes exclusive worker ownership.

[Rclone documents](https://rclone.org/docs/#immutable) `--immutable` as refusing updates to
existing files. It still permits deletion through commands that delete files. Treat this client
option as a separate protection. The option alone gives no live proof of an atomic reservation
on the regional endpoints.

## Maintained writer inventory

The October 10 source audit parsed 1,375 maintained Python files. It found 35 upload or copy
call sites in 22 files. Four explicit conditional PUT sites belong to the two CVAT publishers.
The audit also inspected the presigned-upload owner and maintained CLI and Job paths.
Historical scratch code, vendored transports, and generated network requests are outside this
source inventory. These limits do not weaken the required writer ownership checks.

| Writer family                                                                                                                                                             | Current protection                                                                                           | Limit                                                                                                                     |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| [CVAT backend backup](recovery/protection/cvat_backend_backup.py)                                                                                                         | Full ciphertext-hash name, enabled versioning, exact-version byte and privacy checks.                        | Repeated requests may create more versions. The header does not establish exclusivity.                                    |
| [CVAT cloud copy](recovery/protection/cvat_cloud_copy.py)                                                                                                                 | Full data-hash keys, exact source and destination versions, complete byte checks, hashed receipt keys.       | No objects are deleted. This audit makes no new application recovery claim.                                               |
| [Alert-audit backup](recovery/protection/alert_audit_backup.py)                                                                                                           | Timestamp and random suffix, private complete archive and receipt readbacks.                                 | Publication reads the latest object. Its receipt does not bind the upload's version ID.                                   |
| [ODM state backup](recovery/protection/odm_state_backup.py)                                                                                                               | Full archive-hash key, complete download hash, local restore.                                                | HEAD-before-upload is not a reservation. Readback remains the acceptance check.                                           |
| [ChirpStack backup wrappers](macos/run-chirpstack-database-backup.sh)                                                                                                     | Timestamp names, `--immutable`, full ciphertext readback, anonymous rejection.                               | Receipt checks cover observed ciphertext. They do not establish atomic creation.                                          |
| [Regional artifact copies](k8s/regional-s3-artifacts.yaml) and [report copies](k8s/regional-s3-report-copy.job.yaml)                                                      | Fixed source list and full one-way downloaded comparison.                                                    | Copies can update destination keys. Full comparison must complete before qualification.                                   |
| [Shared-media staging](k8s/west-shared-media-stage.job.yaml), [reconciliation](k8s/west-shared-media-reconcile.job.yaml), and [Mac moves](macos/run-ihv-upload-bisync.sh) | Maintained scope and client immutable policy.                                                                | Keep each operation's parity, deletion, and ownership gates. A client flag does not fence another writer.                 |
| [Operation queue stores](scripts/locks/s3_operation_lock_stores.py)                                                                                                       | Token-specific candidate keys and version-aware release.                                                     | [Queue ordering](scripts/locks/s3_operation_lock.py) owns acquisition. No shared-key conditional PUT implements the lock. |
| [Reviewed media operations](../ingestion/review/actions/s3_operations.py) and [sorted corrections](../ingestion/sorting/mismatch/destination_preflight.py)                | Observed source/destination checks, conflict backups, marker readback, verified copy-before-delete ordering. | HEAD and readback cannot replace exclusive worker ownership for destructive operations.                                   |
| [Selected-version restore](recovery/restore_selected_s3_versions.py)                                                                                                      | Exact source versions, destination identity checks, byte samples.                                            | Sampling is not a complete content hash. Concurrent destination ownership remains a separate requirement.                 |
| [Capture gallery](../ingestion/media/capture/gallery.py)                                                                                                                  | Render-input hash keys and a PostgreSQL advisory lock for manifest merge/write.                              | Image keys hash render inputs. The manifest uses database coordination, not conditional S3 creation.                      |
| [GPS cache](../ingestion/media/gps_evidence/embedded_cache_s3.py)                                                                                                         | Stable cache identity and JSON payload checks.                                                               | Ordinary PUT replaces the key. The cache is not an exclusive-create store.                                                |
| [YOLO launcher storage](../vision/semantic_launcher/storage.py), candidate and media owners, and standalone SAM3 scripts                                                  | Run/product identities, recorded content hashes, and owner-specific readback checks.                         | JSON state, media, and model uploads use ordinary PUT or upload. Keep validation with each consumer.                      |
| [Training output](../vision/scripts/train_cvat_semantic_trial.py) and [cloud prefix setup](../vision/scripts/configure_cvat_s3_cloudstorages.py)                          | Explicit output prefixes.                                                                                    | These replace known keys or write an empty prefix marker. They do not request atomic creation.                            |
| [Failure-log upload](../k8s/failure_logging/failure_log_upload.py)                                                                                                        | Signed ordinary PUT under the selected log prefix.                                                           | Signing authenticates the request. It does not reserve the key.                                                           |
| [Field-capture uploads](../map/field_capture/storage.py)                                                                                                                  | Server-selected owner/session/media keys, type checks, and expiring signed URLs.                             | The PUT URL contains no conditional-create parameter. A URL is not a single-use reservation.                              |

## Recovery requirements

Preserve the existing writer-fencing and exclusive-worker gates before destructive recovery or
activation. Keep recovery read-only when ownership is unproven. Preserve source objects,
retained versions, and current claims while qualifying a replacement.

For backup acceptance, identify the stored object, compare complete bytes, and verify privacy.
When a receipt promises an exact version, require a stored version ID and read that version. A
stored version ID is a non-empty string other than `"null"`.
[`s3_exact_version.py`](recovery/s3_exact_version.py) owns this rule and the exact readback.
Keep restore proof separate from upload success. Retain all required archive and receipt pairs
before deleting aged versions.

Under load, the Central endpoint can answer with an HTTP 302 back to the request URL. The
shared checks treat two requests as safe to repeat: a read that the command names, after a
same-URL 302, and a create-only PUT, after a same-URL 302 or a 302 with no `Location`. They
never repeat a delete, because the outcome of a redirected delete is unknown.
[`central_s3_redirects.py`](recovery/central_s3_redirects.py) owns these checks, the limit of
three attempts, and the wait between them. Each command keeps its own read list and its own
action after the last attempt and after a redirected delete. Only the alert-audit backup and
the artifact repair repeat create-only PUTs.

The alert-audit publisher's latest-object readback remains a documented limitation. Do not
claim an exact uploaded version from its current receipt. The existing backup and independent
restore results remain valid for the versions captured in those qualification records.

The
[audit record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/s3-conditional-write-audit-2026-10-10.md)
retains the source hashes, inventory, validation, and review disposition.
