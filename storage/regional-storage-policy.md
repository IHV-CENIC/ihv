# Regional storage policy

Accepted direction, September 14, 2026. West-primary service recovery is verified. See the
[September 15 checkpoint](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/operational-status-2026-09-15.md).
Placement and replication work continues, and regional failover tests remain pending.

US West hosts normal services, their workers, and active primary storage. Other regions run
backups, recovery copies and drills, and monitoring. A temporary recovery primary outside West
requires verified failover and an explicit return plan. Verify mirror mechanisms, capacity, and
replication limits before choosing each workload's replica layout.

## Permission scope

IHV operates as a tenant user, not a cluster administrator. Execute changes only within our
user permissions and authorized resource scopes. Verify access before each new operation. Do
not bypass RBAC or use privileged identities to extend access.

Replication, migration, and failover must work with our existing tenant privileges. No required
step may depend on administrators granting access, configuring replication, repairing CSI, or
changing the control plane. Verify each operation under our actual identity. If an operation
needs administrator help, redesign that path. Platform repairs may restore a failed region, but
our recovery must not wait for those repairs.

## Region mapping

Use NRP/Nautilus region names and live topology labels. Do not substitute AWS region names or
infer mappings from an AWS SDK region setting. The
[NRP storage guide](https://nrp.ai/documentation/userdocs/storage/intro/) and live node labels
confirm `topology.kubernetes.io/region=us-west` for Nautilus West compute.

Compute regions, Ceph storage locations, and S3 endpoints require separate verified mappings.
An S3 client region used for request signing does not establish physical storage location.
Confirm each destination against [NRP documentation](https://nrp.ai/documentation/) and live
resources before configuring placement or replication.

| Purpose           | West setting                            |
| ----------------- | --------------------------------------- |
| Service placement | `topology.kubernetes.io/region=us-west` |
| Shared filesystem | `rook-cephfs`                           |
| Block storage     | `rook-ceph-block`                       |

The storage classes exist in the live cluster. Node labels include `us-west`, `us-central`,
`us-east`, and `pacific`. Storage regions and compute labels are separate mappings. For
example, do not assume a South East storage class has a matching compute region label. The
[NRP storage catalog](https://nrp.ai/documentation/userdocs/storage/ceph/) identifies the
unsuffixed classes as US West. Extra copies within West do not meet regional recovery needs.

## Workload rules

- Require West for normal services and their workers. Preserve hardware constraints and node
  exclusions. Keep recovery replicas and monitoring independent of West.
- Use database-native replication for databases, with independent storage for regional
  replicas.
- Replicate durable media, reports, logs, and backups with our own transfer jobs and bucket
  credentials. Use independent destinations and verified, versioned copies. Do not depend on
  administrator-configured object-store replication.
- For remaining shared files, publish complete versions through tenant-owned transfer jobs to
  separate regional PVCs or buckets. Exclude native CephFS and RBD mirroring that requires
  administrator setup. Do not copy live database files as ordinary filesystem replicas.
- Use disposable local storage for scratch data. Remove shared storage from service startup
  when that storage is not essential to the service.

Each backup destination must have an independent job or transfer path. A failed destination
must not prevent writes to healthy destinations. Application pods must not mount every mirror
as a startup dependency. Replication must report lag and failures without blocking the primary.

West compute placement does not satisfy West storage placement. Each active file mount must
resolve to the verified West primary. A read-only mount of a remote mirror can still block Pod
startup. Remove unnecessary mirror mounts and migrate required file mounts after verified copy
and cutover. The current CVAT and shared-media migration is recorded in
[West primary file migration](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/west-primary-file-migration.md).

## Write availability and replica recovery

Keep the active primary accepting writes while a mirror is unavailable. Use asynchronous
regional replication. Do not impose a fixed outage duration after which a missing mirror stops
primary writes. This policy requires a healthy primary with enough local capacity. It does not
guarantee unlimited storage or writes after the primary itself fails.

Retain enough change history for normal replica catch-up. Monitor replica lag, retained
history, and free space. A stale replica must not cause unlimited log growth that fills primary
storage. If its required history expires, rebuild that replica from a consistent snapshot of
the active primary, then replay newer changes. Preserve existing copies until the replacement
passes verification. Define workload-specific retention and capacity limits before enabling
replication.

After connectivity returns, restore parity with the active primary. Verify a shared replication
position and data checks before declaring recovery. A replica that previously accepted writes
requires reconciliation before it can rejoin. Do not blindly merge two independent write
histories or switch back to the former primary.

During a mirror outage, possible data loss on primary failure grows with replica lag. There is
no fixed 15-minute loss limit under this policy. A stale mirror cannot recover writes that it
never received if the primary and its recoverable history are lost. Failover must report the
missing interval and establish exclusive write ownership before promotion. Recovery-time
targets and per-workload verification methods remain pending.

## Failover requirements

Failover changes compute placement and the selected storage or object endpoint together. Moving
a pod while retaining its old PVC does not switch storage regions. Before enabling a
replacement writer, prevent the old writer from modifying authoritative state. Select a healthy
replica and verify its replication position before promotion. Writer coordination must work
through application or database controls available to our identity. Pod deletion alone does not
prove an isolated writer has stopped. If exclusive write ownership cannot be established, keep
the recovered copy read-only until it can. Test this limit during network partitions.

Set acceptable data loss and recovery time per workload before deployment. Monitor actual lag.
Retain versioned backups because replication can also copy deletions and corruption. Recover
the former primary through reconciliation before any planned return to West. Do not switch back
automatically when West first becomes reachable.

Test an unavailable primary region, an unavailable mirror region, and a network partition.
Verify real file access, database writes, artifact reads, and job progress after failover. Also
verify that a failed mirror does not stop the healthy primary. Regional storage copies alone do
not protect against failure of the shared Kubernetes control plane.

## Rollout order

1. Inventory workload PVCs, object endpoints, authoritative state, and regional dependencies.
2. Verify tenant permissions, existing quotas, regional storage access, and transfer paths.
3. Separate Influx backup destinations and remove avoidable Dagster shared-mount dependencies.
4. Prepare West storage and remote replicas, then verify copies before migrating each workload.
5. Test failover and return to West, then record measured recovery time and replication lag.

Existing PVCs require migration. This policy does not change their storage classes or move
data. Track implementation in the root [TODO](../TODO.md).
