# Controlled Map production cutover

The active West writer is now `map-postgis-west-recovery-20261002` on timeline 4. East and
Pacific stream from this independent replacement. The October 4 disaster failover preserved the
unavailable original CNPG Cluster, its claims, stop request, and client quarantine. The
original writer's shutdown remains unknown. Never return clients to that stale timeline.

The `map-postgis` Service kept its UID, ClusterIP, and port 5432. It selects the replacement.
Application writes through verified TLS reached both standbys. Owned test cleanup also reached
both standbys. The Studio Map backlog has drained. All three copies match 16,404 audited
packets without missing or mismatched readings. See the
[October outage record](../../../k8s/monitoring/incidents/2026-10-02-map-stac-readonly-recovery.md).

The following sections record the September 15 controlled handoff and native retirement. Those
results do not establish shutdown of the unavailable October CNPG writer. Native `map-postgis`
remains scaled to zero. Keep its original claim and persistent fence.

## Verified results

| Check                     | Result                                           |
| ------------------------- | ------------------------------------------------ |
| Database identity         | `7636818931317841955` throughout                 |
| East promotion            | Timeline 2                                       |
| Return to West            | Timeline 3, using East's fresh demotion token    |
| Catalog and sample parity | Passed while fenced, on East, and on West        |
| Test writes               | A row from each writer reached both replicas     |
| Test cleanup              | Both owned schemas removed from all three copies |
| Canonical SQL/TLS         | Passed, with preserved application access        |
| STAC                      | Seven collections and a successful search        |
| Sensor readiness          | Passed                                           |
| West monitoring           | Five metric families and ten alert rules checked |
| Native retirement         | Pod absent, original PVC UID and volume retained |
| Maintained files          | Final West state installed                       |

Evidence and request logs are under `/tmp/ihv-map-production-cutover/`. Preserve these files.
The sequence below records this run. Do not rerun it against the retired native state. This
test does not prove that an unreachable writer can be fenced.

## Executed sequence

1. Refresh live UIDs, roles, settings, endpoints, and replay positions. Preserve the first
   preflight report. Check STAC and sensor readiness. Require three direct native standbys.
2. Create the owned persistent fence, then stop native cleanly. Require all three copies to
   replay beyond its shutdown checkpoint. Compare their catalogs and sampled data.
3. Record the East promotion request before the API call. Promote East only after the fence and
   replay checks pass. Native has no operator demotion token. Its separate fence and clean
   shutdown provide the proof for this first handoff.
4. Check East's database identity, timeline, writable state, role attributes, and password.
   Check TLS through the canonical hostname. Reject a wrong hostname and wrong password.
5. Point West and Pacific at East. Check each actual sender and receiver. Wait for each copy to
   replay one captured East position. Compare catalogs and sampled data again.
6. Set East's expected metrics role to writer. Change the canonical selector and port together.
   Keep the Service UID and IP. Check its ready endpoint and TLS. Native and CNPG port names
   differ, so use numeric port 5432.
7. Commit an owned test row through the canonical hostname. Check the row on both replicas.
   Check STAC and sensor readiness. Suspend native reload and restart jobs. Retire native alert
   rules only after the regional checks pass. Keep native metric discovery in place.
8. Before return, require East to be the sole writer. Require both replicas to follow East.
   Demote East with West as its primary and source. Get East's fresh operator demotion token.
   Confirm that East cannot write.
9. Promote West with its primary name and token in the same guarded patch. Check identity,
   timeline, and application access. Confirm that East follows West. Move Pacific to West.
10. Compare catalogs and sampled data. Set the metrics roles to West writer and two standbys.
    Route the canonical Service to West. Keep its UID and IP. Commit a second owned row and
    check it on both replicas.
11. Check each test schema's owner and exact contents before removal. Do not use `CASCADE`.
    Check that removal reaches both replicas. Verify TLS, STAC, sensor readiness, and
    monitoring.
12. Scale native to zero. Wait for its Pod to disappear. Check the original PVC UID, bound
    state, and volume. Run SQL and HTTP checks from the independent East verifier.
13. Check the final West roles before installing maintained files. Preserve exact old and new
    file contents. Refuse changed inputs. Recheck hashes after API work and before each atomic
    file replacement. Update bootstrap sources without changing the active writer.

## Recovery rules

Before a promotion request, only the guarded native release path can restore the old writer. It
checks UIDs, timeline, replica roles, and routing. After a promotion request, keep native
fenced. After any new timeline or accepted write, recover forward from the current writer.

Keep request logs when an API response is lost. Compare the request with live state before
retrying. Do not repeat an accepted patch or adopt an unowned test schema. Never invent a
promotion token. If writer ownership is unproven, keep writes disabled.

All mutation commands use one shared lock. They reject optimized Python, which disables
assertions. Monitoring keeps each verified result and refreshes its latest-proof file.

## Findings and remaining work

Both ingestion sessions stayed on read-only East after routing moved to West. Closing those two
idle sessions moved both clients to West. Readiness used `SELECT 1`, which also succeeds on a
replica. The writable-readiness and reconnect candidate passed 34 focused tests, the cluster
build, both reviews, and the full gate: 3,851 main tests and 144 Dagster tests. Two temporary
Pods retained read-only East connections while their isolated Service moved to West. One
recovered readiness. The other recovered an authenticated HTTP write. Neither Pod restarted,
and no session was closed manually. The row reached both replicas.

Production deployment remains open. Its live migration command used the obsolete
`map.sensor_ingestion.migrate` path. After that path was corrected, the migration held DDL
locks during `ANALYZE chirpstack.events` and blocked ingestion inserts. The previous deployment
was restored. The two migration sessions were terminated using their PID, client address,
backend start, application name, and exact query. Database checks then found no blocked
ingestion sessions and confirmed a fresh sensor uplink. The temporary row and resources were
removed. Keep migration outside ordinary Pod startup before redeploying this candidate.

Evidence is under `/tmp/ihv-sensor-readonly-reconnect/`. `recovery-verified.json` records the
canary result. `rollback-verified.json` records restored production state.
`cleanup-verified.json` records removal of the owned test data and resources.

Gatekeeper rejected both one-replica creation and old ReplicaSet scale-down under
`minAvailable: 1`. The deployed strategy uses `maxSurge: 2` and `maxUnavailable: 0`. The PDB
uses `maxUnavailable: 1` with the same selector. The controller completed the rollout without
manual Pod deletion. Two replacement Pods are ready and connect only to West. The PDB reports
two expected Pods, one required healthy Pod, and one allowed voluntary disruption.

Both final reviews and the full gate passed: 3,846 main tests and 144 Dagster tests. SQL/TLS,
STAC, readiness, five metric families, and ten regional alert rules passed after rollout. The
15:15 UTC scheduled canonical health Job passed. The temporary verifier was deleted using its
recorded UID, and its absence was verified. See `final-validation-verified.json` and
`runner-deleted.json` in the cutover evidence directory. Rollout proof is in
`/tmp/ihv-map-sensor-pdb/verified.json`.

The first rollout verifier compared PostgreSQL addresses containing `/32` with plain Pod IPs.
Using `host(client_addr)` corrected this comparison, and the verifier passed.

The pre-cutover gate passed 3,857 main tests and 144 Dagster tests. Twenty-one offline cutover
checks passed. Both reviews cleared the full procedure before fencing. CNPG self references
were deployed first, and self-promotion server dry-runs passed for all three regions.

The independent verifier ran in NRP East on `dtn-crispie.njedge.net`. Its recorded Pod is now
absent. Its SQL and HTTP results remain in the evidence directory.

The return follows the
[CNPG 1.29 distributed promotion procedure](https://cloudnative-pg.io/docs/1.29/replica_cluster/#promoting-a-replica-to-a-primary-cluster).

## Regional certificate health scheduling, September 29

The active `map-postgis-tls-health` CronJob selected West compute. During a West compute
outage, that selector would stop its certificate check even after the canonical Service moved
to a regional writer. I generated full Jobs from the deployed CronJob and changed only each
disposable Job's region selector. The East Job completed on `usra-sti-01.uah.edu`; the Pacific
Job completed on `dtn-gpu2.kreonet.net`. Both reached the canonical Service over TLS and
reported the same certificate fingerprint and December 14 expiry. Their terminal Job and Pod
states and logs are in `/tmp/ihv-sections-1-2-20260929/map-tls-health-regional/`.

The maintained canonical check now prefers West at scheduler weight 100 and keeps its required
hostname exclusions. The suspended native reload check still selects West. This change lets the
canonical certificate check schedule in another region. It does not prove that every
application can reach a promoted writer during a West outage, or that a certificate renews
successfully during failover.

Both review axes passed. A guarded live patch removed the hard West selector and added the West
preference. Readback confirms the 21 required hostname exclusions stayed unchanged. The live
CronJob diff now returns zero. A full Job generated from the deployed template then ran on East
compute at `usra-sti-01.uah.edu` with no affinity edit. It verified the same certificate
fingerprint and expiry. Its terminal Job, Pod, and log are in the same evidence directory. The
native reload CronJob remains suspended and pinned to West.

An unpinned full Job from the deployed template then completed on `rci-nrp-cpu-04.sdsu.edu`, a
Ready `us-west` node. It reported the same certificate fingerprint and expiry. Its terminal
Job, Pod, and log are in the evidence directory. This confirms one normal scheduler placement
under the new preference; it does not guarantee every run uses West.

The first natural 11:00 UTC Job after deployment completed on `igrok-la.cenic.net`, a Ready
`us-west` node. It reported the same fingerprint and expiry, and the CronJob recorded a new
last-success time. Its Job, Pod, and log are in the evidence directory. The deployed placement
supports a regional fallback while observed normal scheduling still used West.
