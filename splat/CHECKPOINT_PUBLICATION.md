# Checkpoint publication

Use this contract to retain checkpoints and exports when a finished run has no documented
publication destination. Keep the source claim and files until all required checks pass.

## Destination and ownership

Use the West endpoint `https://s3-west.nrp-nautilus.io` and a dedicated private recovery
bucket. Name each new bucket `ihv-splat-recovery-<random-id>`. Enable versioning on that new
bucket. Verify anonymous denial with a disposable object before uploading retained data. A
private object ACL alone does not prove privacy. Create a new snapshot prefix under
`IHV/RECOVERY/SPLAT/<owner>/<UTC-time>-<random-id>/`. Record the workload owner label and
source claim UID. The prefix identifies a recovery snapshot. It does not replace the configured
training output prefix.

Store each complete file at `objects/<full-file-sha256>` within the snapshot prefix. Store the
final manifest at `manifests/<manifest-sha256>.json`. Record the complete relative source path
in the manifest. Do not infer a source file's role or scientific validity from its extension.

Use a new prefix for each snapshot. A missing object and a conditional PUT do not reserve a key
on the regional endpoints. Stop on an existing destination with different bytes. Preserve
existing objects and their versions. Use the
[S3 write contract](../storage/s3-write-contracts.md).

## Manifest fields

The manifest must identify its schema version, snapshot, source namespace, claim name, claim
UID and selected inventory scope. Each file record must contain these fields:

- relative source path, byte count, modification time and full-file SHA-256
- destination bucket, endpoint and object key
- stored version ID when the endpoint returns one
- complete downloaded byte count and SHA-256
- readback time and anonymous access result

Reject absolute paths, parent traversal, links and duplicate source paths. A file's size and
modification time must match before and after its read. A missing checksum or failed readback
keeps that file pending.

A planned inventory must use `publication_state: planned`. It must not claim a stored version,
readback or publication. Publish a separate immutable manifest with
`publication_state: verified` only after every selected file passes the required checks.

A verified manifest records byte integrity and private storage. Keep model resume, complete
training output, scene rendering and scientific validity as separate unqualified fields unless
their own evidence passes. A retained PLY is not proof of a usable scene.

## Qualification

1. Freeze the selected source inventory and claim UID. Mount the original claim read-only.
2. Hash each complete source file. Upload it to the new snapshot prefix with TLS verification.
3. Download each complete stored object. Match its byte count and SHA-256 to the source.
4. Verify anonymous access is denied. Publish the manifest last and verify its complete
   readback.

Select the recorded object version for readback when a version ID is available. Otherwise,
record that verification observed the current object at the readback time. Do not claim an
exact-version guarantee without a version ID. Preserve the source files, claims and prior
versions after publication. Any later cleanup needs its own log, ownership and recovery gates.
