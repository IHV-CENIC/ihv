# Storage architecture

Storage connects field copies, durable objects, shared files, processing workspaces, and
regional recovery copies. Each path has its own authority and writer. A mount, completed
transfer, or available replica does not prove a complete backup or application recovery.

Use [the storage guide](README.md) for commands and installation. The
[root architecture](../ARCHITECTURE.md) describes component relationships.
[Ingestion](../ingestion/ARCHITECTURE.md) owns processing and orchestration.
[Map](../map/ARCHITECTURE.md) owns catalog and serving behavior.

## Copies and authority

| State                  | Authority and purpose                                                                      | Boundary                                                                                                                  |
| ---------------------- | ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| Field volumes          | Retain original captures and the reviewed local sorted tree.                               | Local reconciliation and the external-drive mirror have their own source and deletion rules.                              |
| West S3                | Holds intake, sorted media, published products, reports, logs, and backup archives.        | Each prefix has a specific writer and acceptance contract. A missing local file does not authorize object deletion.       |
| Shared West CephFS     | Makes selected S3 media available to WebDAV, notebooks, sorting, and other consumers.      | The intake mirror follows S3. Sorted-media copy is additive. Shared files are not a complete copy of every bucket prefix. |
| Dagster reports volume | Retains workflow reports, approval files, and recovery journals.                           | PostgreSQL separately holds orchestration state. Report files alone do not restore the service.                           |
| Processing workspaces  | Retain selected inputs, intermediate outputs, and failed-attempt evidence for staged work. | Scratch is not publication. Keep required caches and evidence until the workflow permits cleanup.                         |
| Regional copies        | Provide independent object and file recovery paths.                                        | Their scope, verified receipt, freshness, and restoration checks determine what they can recover.                         |

No one copy is authoritative for every workflow. The external-drive mirror treats its selected
local source as authoritative. Reviewed source identities and approvals govern media sorting.
Verified publication and catalog registration govern the products that consumers can discover.
Physical source folders remain lineage records when several captures contribute to one product.

## Field media flow

```mermaid
flowchart LR
    Field[Field volumes] -->|additive upload| Intake[S3 IHV_UPLOAD]
    Field -->|separate additive upload| Sorted[S3 IHV/SORTED]
    Intake -->|mirror sync| Shared[West shared-media CephFS]
    Sorted -->|additive copy| Shared
    Shared --> WebDAV[WebDAV and mounted consumers]
    Intake --> Processing[Approved ingestion and processing]
    Sorted --> Processing
    Processing -->|verified output| Products[S3 published products]
    Processing -->|registration| Catalog[Map catalog]
```

The uploader checks the mounted field volume and required sorted tree before copying. Its
nightly wrapper uses additive copies for intake and sorted media. Upload selection compares
size, timestamps, and recorded remote identities. A legacy baseline records an accepted
starting point. It does not prove matching contents. The separate checksum audit reads full
contents and reports differences without repairing them.

Canonical sorted media uses `IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/`. Reviewed
non-block collections use the sibling `OFFICE/` and `CREEK/` paths. Intake retains
`IHV_UPLOAD/`, including the `_unsorted/` review queues. The [sorting rules](../map/SORTING.md)
own assignment and movement decisions.

The [nightly cluster mirror](k8s/s3-to-cephfs-cronjob.yaml) syncs intake from S3 into
`/data/IHV_UPLOAD/` on `ihv-data-cephfs-west-v1`. It then copies canonical sorted media under
the same Lease. Intake sync can remove destination-only files. Sorted copy preserves them. The
mirror does not scan the whole bucket. The [WebDAV deployment](k8s/cephfs-webdav.yaml) exposes
the shared claim. WebDAV and FUSE mounts are access paths, not additional durable copies.

Processing uses separate stage identities and workspaces. A successful download does not
qualify metadata, reconstruction, upload, COG quality, or publication. Recovery can retain and
reuse verified intermediate files while preserving the failed attempt. These transitions belong
to [ingestion](../ingestion/ARCHITECTURE.md#execution-recovery-and-failure-boundaries).

## Writer ownership and verification

The [S3 writer contracts](s3-write-contracts.md) distinguish client protection, stored object
identity, complete byte verification, and exclusive ownership. Their guarantees are separate.
The project's recorded Ceph controls do not qualify conditional PUT headers as atomic key
reservations. A prior HEAD or an immutable client flag cannot establish exclusive ownership.

Three coordination paths protect different resources:

| Owner                                                  | Protected work                                                   | Coordination                                               |
| ------------------------------------------------------ | ---------------------------------------------------------------- | ---------------------------------------------------------- |
| Nightly upload and sorted/unsorted Dagster report jobs | Media inventory and its dependent reconciliation or publication. | Token-specific S3 candidates ordered by server timestamps. |
| S3-to-CephFS mirror Jobs                               | Intake sync and sorted copy on the shared destination.           | Kubernetes Lease plus the CronJob concurrency policy.      |
| East Dagster file backup                               | Its versioned destination and success receipt.                   | Exclusive destination file lock.                           |

The [S3 operation queue](scripts/locks/s3_operation_lock.py) keeps candidate ordering separate
from its boto3 and CLI transport stores. Candidate release binds the observed object version.
The nightly wrapper uses a ticket that requires explicit release. A failed or crashed upload
keeps that ticket so a possible orphan writer cannot overlap its replacement. A missed
heartbeat does not authorize takeover. The
[upload runbook](README.md#field-data-backup-local-volume-to-s3) owns stopped-writer checks and
abandoned-ticket handling.

Content checks must match the claim. Upload selection metadata is weaker than a full content
comparison. A sampled read does not prove all bytes. A receipt for an exact stored version
needs that version's identity and readback. Preserve source objects and failure evidence while
qualifying replacement copies. Verified copy-before-delete rules belong to each workflow, not
to a shared transport helper.

## Regional recovery paths

The [regional policy](regional-storage-policy.md) selects West for normal primary storage and
compute. Independent destinations hold asynchronous copies. Compute labels, storage classes, S3
endpoints, and SDK signing regions describe different settings. The policy requires verified
mappings before placement or recovery changes.

The [regional artifact Jobs](k8s/regional-s3-artifacts.yaml) copy compute logs and approved
state archives from a fixed source list into separate Central and East buckets. Copies retain
destination objects, compare the MD5 of each log each night and its bytes each Sunday.
Destination-only readback checks access without depending on West. Bucket versioning retains
replaced versions but does not define a retention period. The broader report-prefix copy has a
separate [copy and readback path](regional-s3-artifacts.md#report-prefix-copy-jobs).

The [daily shared-media copies](shared-media-mirrors.md) read the complete West shared-media
claim into independent East and Pacific claims. Pacific updates its existing paths. Replaced
files remain in destination history. Each success receipt requires every selected SHA-256
comparison and a stable source inventory. Recovery also requires a destination-only readback.
These asynchronous copies do not create an atomic filesystem snapshot.

The [East Dagster file backup](k8s/dagster-artifacts-east.yaml) copies selected files from the
West artifact claim and retains replaced destination files. It stages one version of the survey
journal when the file exists. The copy and checksum use the same staged version. The one-hour
age filter applies to other files. Those files use source checksums and a second copy to
reconcile changes. The copies compare size and modification time, so they do not read unchanged
files. A file keeps its hash from the last verified receipt while the size and time of its
destination copy stay the same. The `verified-identities` file holds the size and time of each
destination file that the last verified run accepted. The final check reads the journal, each
source file with a new hash, and each destination file whose size or time differs from these
identities. Every seventh run reads every file on both sides and names itself in `latest-full`.
Thus a daily receipt reads only the changed files, and the seventh run reads every byte. If a
checked file differs, the Job copies it again, keeps the replaced version, and checks it again.
The Job publishes `latest-success` only after every checked destination file matches the
receipt. Each receipt row reflects the last run that read that file.

Database recovery uses database-native paths for
[Map PostGIS](map-postgis-regional-replication.md),
[ThingsBoard PostgreSQL](thingsboard-regional-postgres.md), and
[CVAT PostgreSQL](cvat-postgres-regional-replication.md). Ordinary file copies do not replace
consistent database backups and replication positions.

A failed mirror must not stop writes to a healthy primary. Application startup must not require
every regional mirror. Replica catch-up depends on retained history and capacity. A replica
outside that history needs a consistent rebuild. Promotion requires primary fencing, verified
data, and a return plan. Regional copies alone do not establish production failover or protect
against failure of the shared Kubernetes control plane.

## Failure and access boundaries

Storage recovery uses tenant permissions. It cannot depend on administrator-only CSI repair,
native Ceph mirroring, or control-plane changes. Workload manifests own placement, mounts,
limits, and node exclusions. Health checks and retained logs report failures. An observation
timeout leaves the observed Job's state unresolved and does not authorize a duplicate writer.

Public access is a separate boundary from possession of an S3 credential. Only approved
prefixes and published records belong on anonymous delivery paths. Backup acceptance must also
verify required privacy. [ACCESS.md](../ACCESS.md) and [the security guide](../SECURITY.md) own
access rules.

The [legacy retention decision](recovery/legacy-retention.md) preserves original claims,
objects, fences, partial state, and recorded uncertainty. A closed historical effort does not
authorize source deletion or writer restart. New recovery work must retain those boundaries.

## Implementation and operating guides

`common.s3.client` owns typed boto3 construction and missing-object classification. Callers
keep credential resolution, timeout policy and recovery decisions.

Shared `common.s3.cli`, `common.s3.uri`, and `common.s3.object_metadata` modules own AWS CLI
transport, S3 identities, and common metadata predicates. Domain callers retain source
selection, mutation policy, credentials, and recovery gates. The storage scripts, macOS
LaunchAgents, Windows mounts, and Kubernetes Jobs compose those mechanisms for distinct flows.

- [Storage commands, installers, and manifest inventory](README.md)
- [S3 writer contracts](s3-write-contracts.md)
- [Regional policy](regional-storage-policy.md) and
  [artifact recovery](regional-s3-artifacts.md)
- [Ingestion architecture](../ingestion/ARCHITECTURE.md) and
  [Dagster configuration](../ingestion/dagster/README.md)
