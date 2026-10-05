# West primary file migration

Status: incomplete, October 4, 2026. West is the required default for all active primary
storage. Other pools provide mirrors and backups. The current CVAT and shared-media file mounts
remain migration gaps under the [regional storage policy](regional-storage-policy.md). Root
[TODO](../TODO.md) owns the implementation tasks.

## Current state

| Data                                               | Current active claim                         | Required destination              | Redundancy role                                          |
| -------------------------------------------------- | -------------------------------------------- | --------------------------------- | -------------------------------------------------------- |
| CVAT writable data, keys, and logs                 | `cvat-backend-data`, Pacific CephFS, 100 GiB | New West primary on `rook-cephfs` | Independent versioned regional backups                   |
| Shared IHV media used by CVAT, WebDAV, and sorting | `ihv-data-cephfs`, Pacific CephFS, 10 TiB    | New West primary on `rook-cephfs` | Independent regional copies with separate transfer paths |
| CVAT PostgreSQL                                    | Existing West block claim                    | Keep current West primary         | Existing East and Pacific database replicas              |

Normal compute placement on West does not move PVC data. Read-only Pacific media mounts still
block CVAT worker startup. The Helm values also still declare Pacific as CVAT's backend file
storage class. That configuration requires a migration-aware change, not a blind values edit.

Existing claims remain intact. No empty claim replaces current task data or keys. A claim name,
successful admission, or Bound status does not establish copied bytes or usable reads.

## Current preparation and blockers

Pacific file consumers are paused at the user's request. Block-only database replicas remain
active. The
[winddown record](../k8s/monitoring/incidents/2026-10-04-pacific-cephfs-winddown.md) contains
the original settings and remaining termination work. Studio local bisync and S3 uploads remain
independent. This pause does not create or populate West file claims.

Private evidence is in `/tmp/ihv-west-primary-file-migration-20261004/`. The candidates
`cvat-backend-data-west-v1` at 100 GiB and `ihv-data-cephfs-west-v1` at 10 TiB use
`rook-cephfs`. Both candidate definitions passed `kubectl create --dry-run=server` under the
current tenant identity. They were not provisioned. Destination capacity, fresh reads and
writes, and file parity remain unverified.

A directory scan through the existing Ready CVAT server timed out after 15 seconds. It began
with `/home/django/data` and returned no complete inventory. The probe exited 124. This blocks
source qualification for the backend-file copy. Pod readiness does not establish readable
backend files. Find a readable source or verified backup before changing this active claim.

The shared-media copy can use authoritative S3 objects without waiting for Pacific repair.
Inventory the exact required prefixes and source identities first. Do not assume the old
nightly `IHV_UPLOAD` sync includes every sorted or published object needed by current
consumers. Keep private CVAT objects and credential files outside anonymous publication.

## Required migration sequence

1. Qualify West destination provisioning, capacity, and fresh file reads and writes with
   tenant-owned probes.
2. Inventory required source data and obtain complete copies with retained identities and
   content hashes.
3. Quiesce file writers for final reconciliation and preserve application queues and database
   references.
4. Verify exact file bytes, ownership, permissions, keys, and a rollback copy before switching
   consumers.
5. Change maintained Helm and workload manifests to the verified West claims, then verify
   application behavior.
6. Enable independent regional copies and verify primary writes and fresh startup during a
   mirror outage.

CVAT acceptance includes annotation, import, export, quality, consensus, and webhook work.
Shared-media acceptance includes WebDAV reads, successful sorting and sync, and fresh health
checks. Remove media mounts from workers that do not need source files. Required media
consumers must use the verified West primary. Mirror failures must not gate application
startup.

Keep deployment defaults and live state aligned after the cutover. Preserve old claims and
unrelated regional database replicas. Retire redundant objects only after their data and
recovery role are verified. No administrator privilege, CSI repair, or native Ceph mirroring is
a required migration step.
