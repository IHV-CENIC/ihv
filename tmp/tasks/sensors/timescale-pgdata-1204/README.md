# Timescale PGDATA permission actor

This record identifies the actor that writes invalid PGDATA permissions on the three Timescale
Pods. All checks are read-only. No Pod, StatefulSet, operator resource, or claim changes.

## Result

The kubelet writes the invalid mode at each volume mount. The Pod security context sets
`fsGroup: 103` without `fsGroupChangePolicy`, so Kubernetes uses the `Always` policy. At each
mount, the kubelet recursively adds group read and write permission. It also adds setgid and
group execute permission to directories. A PGDATA directory with mode `2700` becomes `2770`.
PostgreSQL rejects `2770` because it accepts only `0700` or `0750`.

Spilo repairs the mode at each container start, before runit starts Patroni. The image's
`/launch.sh` runs these lines on all three Pods:

```sh
chown -R postgres: "$PGROOT" "$RW_DIR/certs"
chmod -R go-w "$PGROOT"
chmod 01777 "$RW_DIR/tmp"
chmod 0700 "$PGDATA"
```

The October 18 startup control observed the same sequence on a synthetic claim. The mount gave
PGDATA mode `2770`, and Spilo startup changed it to `2700`.

## Current state

On December 4 at 19:49 UTC, all three Pods show valid modes. See the
[readback](live-readback.txt).

| Path                                         | Mode   | Owner               |
| -------------------------------------------- | ------ | ------------------- |
| `/home/postgres/pgdata` (mount root)         | `2775` | `root:postgres`     |
| `/home/postgres/pgdata/pgroot`               | `2755` | `postgres:postgres` |
| `/home/postgres/pgdata/pgroot/data` (PGDATA) | `2700` | `postgres:postgres` |

No file or directory under PGDATA is group-writable. The mount root mode shows that the kubelet
fsGroup pass ran on each volume.

## Open gap

The October 16 outage does not match a container start. The writer Pod was Running, and Patroni
tried to start PostgreSQL every 10 seconds. PostgreSQL rejected PGDATA mode `2770` each time.
The last checkpoint was at 18:58:31 UTC on October 16. If that image had the same `/launch.sh`,
the mode changed after the last container start. Patroni restarts PostgreSQL inside the
container and does not run `/launch.sh`.

The probable actor is a second kubelet ownership pass on the mounted volume, for example after
volume reconstruction. Tenant evidence cannot confirm this. The namespace cannot read kubelet
logs or the CSI driver settings. A list of `csidrivers` returns Forbidden. Directory timestamps
do not identify the actor.

## Prevention options

1. Set `fsGroupChangePolicy: OnRootMismatch`. The kubelet then skips the recursive pass when
   the mount root already has the correct group. The `postgresql` CRD has no such field. The
   operator owns the StatefulSet template and replaces a changed pod security context. A direct
   StatefulSet edit does not last. This option needs an operator change outside the namespace.
2. Start PostgreSQL through a guard in the custom `ihv-timescaledb-spilo` image. The guard
   removes group write permission from the PGDATA directory only, then starts the normal
   `postgres` binary. East and Pacific already use this image. The writer uses the upstream
   image. This option rolls each Pod, so it needs approval for the writer.
3. Keep detection only. `IHVTimescaleDBUnavailable` fires when SQL is unavailable. A repeat of
   the October outage stops writes until a person repairs the mode.

## Other observation

The operator re-creates the three StatefulSets with orphaned Pods. East was re-created at
19:17:58 UTC and again at 19:48:01 UTC. Each new StatefulSet has generation 1 and the same
revision, so the Pods do not restart. All three StatefulSets retain claims on delete and on
scale. No claim has an owner reference. The operator logs are outside the namespace, so the
reason for the replacement is not visible.
