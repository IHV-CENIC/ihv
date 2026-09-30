# Isolated TimescaleDB regional handoff drill

This drill uses disposable PostgreSQL clusters in `nrp-thingsboard`. It does not change the
production TimescaleDB writer, replicas, Service, or application route. The database identity
is `7686233542031257664`. The source uses PostgreSQL 16.6 and the deployed Spilo image.

## Fixture layout

| Cluster                                  | Role during first handoff     | Storage class          | Compute region |
| ---------------------------------------- | ----------------------------- | ---------------------- | -------------- |
| `thingsboard-ts-handoff-916-west`        | Original writer, then stopped | `rook-ceph-block`      | `us-west`      |
| `thingsboard-ts-handoff-916-east`        | Standby, then writer          | `rook-ceph-block-east` | `us-east`      |
| `thingsboard-ts-handoff-930-west-return` | Fresh return standby          | `rook-ceph-block`      | `us-west`      |

The [East fixture manifest](k8s/timescaledb-handoff-east.yaml) and
[West return manifest](k8s/timescaledb-handoff-west-return.yaml) use 10 GiB claims and bounded
64 MiB slot retention. They use separate claims and the tenant's normal service account. No
administrator action is part of the drill.

These manifests describe bootstrap state. Do not apply them to the promoted clusters. That
would restore their old standby settings. Inspect live roles and resource identities before
making another fixture change.

## Verified first handoff

The original West writer had no application database. The East standby bootstrapped from it on
East storage and compute. Both reported the same database identity. The source reported the
`ihv_ts_handoff_east` physical slot in use and TLS 1.3 streaming. East replayed the West test
write past `0/501A608` and rejected a direct write with SQLSTATE `25006`.

We scaled the original West cluster to zero before East promotion. Its Pod and Service endpoint
were absent, and its original PVC stayed bound. East replayed through `0/60000A0` with both
West test rows present. Removing the East `standby` setting and explicit slot environment
variable promoted it on timeline 3. East accepted a third test row at `0/6120238`.

The first authenticated TLS connection through the East Service failed. The new cluster's
operator-generated `postgres` Secret differed from the password in the copied database. We
copied the source credential to the East Secret and replaced the East Pod to load it. The
verified TLS connection then returned a writable database with all three rows. A local socket
test did not show this fault.

The fresh West return copy uses a new claim. We copied both `standby` and `postgres`
credentials before its bootstrap. It streamed over TLS 1.3 from East. It reported the same
database identity, remained read-only, and read all three rows through its authenticated TLS
Service. The Pod Ready condition appeared before PostgreSQL accepted connections. The drill
required SQL and Patroni checks before it accepted the return copy as ready.

## Mirror outage and return to West

We stopped the West return standby at 17:03:07 UTC. East accepted two more writes while the
West Pod was absent. Its physical slot was inactive and retained the short WAL gap. We
restarted the West cluster at 17:06:45 UTC on the same PVC UID
`1337954b-5ef9-4e83-bec9-e8fe2bf4696c`. It replayed past `0/90004F0` and read all five rows.
The outage lasted about three minutes and 38 seconds from scale down to scale up. The actual
database recovery completed after scale up.

East accepted one final write at `0/90005F0`. West replayed past that position and read all six
rows while it was still read-only. We then scaled East to zero. Its Pod and Service endpoint
were absent, and its PVC stayed bound. Removing the West return cluster's `standby` setting and
explicit slot environment variable promoted it on timeline 5. The database identity remained
`7686233542031257664`.

An authenticated TLS connection through the West return Service confirmed a writable database
with all six earlier rows. A write through that Service added row 7 at `0/A0EAE68`. The
production writer and Services did not change. The original West fixture and East fixture are
stopped with their claims retained. The West return fixture is still active at the end of this
drill.

## Recovery rules

Keep the original West fixture stopped. Its old claim has a divergent timeline after East
accepts writes. Do not start it as another writer or try to rejoin it by adding `standby` to
its cluster specification. Bootstrap a new West claim from East, verify replay, and stop East
before promoting the new West copy.

The
[Zalando standby guide](https://github.com/zalando/postgres-operator/blob/master/docs/user.md#setting-up-a-standby-cluster)
requires source credentials on a remote standby. Its promotion section says to remove the
`standby` setting and warns that adding it back after promotion does not resynchronize the old
cluster. Preserve old claims until the replacement passes identity, replay, data, and TLS
checks. If the old writer cannot be proven stopped, keep the replacement read-only.

This fixture can prove the handoff mechanics. It cannot prove production application routing,
Kafka recovery, a West control-plane outage, or fencing an unreachable production writer.
