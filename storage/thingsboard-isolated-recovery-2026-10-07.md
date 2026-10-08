# Isolated ThingsBoard database recovery qualification

Started October 7 Pacific time. The production writer and five retained copies remain
unchanged. SouthEast expiration drills remain paused. The protected
`thingsboard-postgres-east-expiry-drill` and all original claims remain outside this run.

Evidence is retained in
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-07-regional-storage-preparation-20261008T025546Z/`.

## Production preflight

Read-only queries use the existing database Pods and five-second statement limits. The source
runs pinned PostgreSQL 16.9 with data checksums and system identifier `7676251926143000596`. It
has two local HA connections and five independent copy connections. All seven stream through
TLS 1.3 at the captured source position.

East, Pacific, SouthEast, West recovery, and the retained East expiration copy are in recovery.
Each streams and replays beyond the captured source position `39/BD043BE8`. All six databases
contain the same 35 device IDs and names, with MD5 `f1c81b0e8301878bcb657c3f71c4323f`. This
sampled identity check does not prove all telemetry matches. Current SouthEast streaming does
not resolve its recorded synchronization stalls.

The sanitized inventory includes Pods and native Cluster resources. It contains 787 resources
in `ihv-cenic` and 161 in `nrp-thingsboard`. The older inventory used fewer resource kinds.
Compare matching kinds before drawing a count conclusion. Secret values and environment values
are excluded.

## Fixture ownership

The run prefix is `ihv-pg-qual-20261008t034220z`. Its West writer has a new system identity,
`7694137519053430804`. East and Pacific copy only that writer. Each cluster has separate 2 GiB
data and 2 GiB WAL claims. The PostgreSQL image matches production. Fixture requests and limits
are equal: one CPU and 2 GiB memory. Fixture creation preserves production resource settings.

The maintained generator reuses the regional replica generator. It copies only approved source
fields. It excludes source fences, backup destinations, and managed credentials. Fixture
settings retain `fsync`, full-page writes, synchronous commits, checksums, and WAL
initialization. WAL recycling is off. The smaller 16 MiB retention and 64 MiB slot bound apply
only to these fixtures. Placement uses regional AMD64 scheduling and the maintained
`postgres-backup` exclusions. East selects MGHPCC storage hosts. Pacific selects the maintained
Hawaii host. No fixture adds a taint toleration.

The maintained client projects the fixture application Secret and public CAs. It has no API
token or production volume. Fixed endpoint names and SQL operations prevent arbitrary database
targets or statements. Connections require `sslmode=verify-full`. Errors return a redacted
failure and SQLSTATE without connection details. A new client Job can reload rotated
credentials.

Cluster hibernation and cleanup require recorded UIDs, resource versions, and exact run
identity. Hibernation also tests the complete current specification. Child cleanup requires a
recorded fixture Cluster owner. Normal deletion preserves API preconditions.

The installed operator supports
[hibernation with retained claims](https://cloudnative-pg.io/docs/1.29/declarative_hibernation/).
The controlled fixture handoff uses its
[fresh demotion and promotion token procedure](https://cloudnative-pg.io/docs/1.29/replica_cluster/).
This run has not promoted a production copy or changed application routing.

## Failed paths and retained limits

Initial Pacific bootstrap on `dtn-gpu2.kreonet.net` hit CSI mount timeouts. Both claims later
mounted and bootstrap completed. A request before readiness failed without a WAL switch. A
second connection request also failed before switching. Instrumented connections later verified
TLS and credentials on all fixtures. Pacific hit a five-second SQL query timeout. Two later
status reads passed. The first read took 8.54 seconds across its statements. The next took 0.98
seconds. Those reads do not identify the cause of the earlier timeout.

The first replay cycle on Korea compute caught up but failed the ten-second acknowledgment
target at 10.48 seconds. East acknowledged at 2.48 seconds. The guard stopped further cycles.
Pacific moved to the maintained Hawaii host with both original claims unchanged. The next run
stopped at cycle four when East on `usra-sti-01.uah.edu` acknowledged at 16.82 seconds. East
then moved to MGHPCC with its original claims unchanged. Neither failed run qualifies that
earlier compute path. The connection and replay limits remain unchanged.

The first client projected all keys from fixture CA Secrets. A replacement projects only
`ca.crt`. Its mounted source checksum matches the local maintained client. The first Job and
Pod are absent after UID-guarded deletion. No production credential or claim entered either
client. CA selection is independent of client generation, so credential reload does not require
a replacement database to exist.

## Retained-history results

Both fixtures pass eight subsequent replay cycles on MGHPCC and Hawaii. The largest
acknowledgment time is 9.41 seconds. Timing starts before the source switch inside the client.
It includes the role checks and sequential replica acknowledgments. This is an observed upper
bound on acknowledgment, not a precise measurement of each physical replay instant. The run
preserves enabled checksums and durable writes. Failed earlier paths remain recorded.

Pacific then entered confirmed hibernation with no database Pods. West accepted four tagged
writes while East stayed read-only and verified each resulting record set. The first and last
complete write-verification receipts span 255.24 seconds. The period from confirmed hibernation
to resumed Ready state is 403.77 seconds, or 6.73 minutes. That period includes restart time.
The last hibernated observation is more than five minutes after the first. These observations
do not prove availability between every pair of requests.

Pacific resumes streaming and matches all five tagged rows through verified TLS. The record
SHA256 is `c34bc4b1899df75439f10e7d9f12110e8abcd9361d417656de746cb0f770735d`. All six fixture
claim UIDs remain unchanged.

## Expired history and credential rotation

East entered confirmed hibernation after the five-row parity check. West wrote row six while
Pacific verified it. Twelve fixture-only WAL switches and a checkpoint removed East's required
segment, `000000010000000000000018`. The resumed East receiver reported that the requested
segment had already been removed. The old East claim remained intact.

A separate East reseed cluster bootstrapped from West into two new claims. Its system identity,
checksums, read-only role, streaming receiver, and verified TLS pass. It matches all six rows
with SHA256 `e7eaf2499cbb9ab82c8fa922b3ef092d18c2e893a29338b28e3578b582cc6d41`. All six
original fixture claims remained unchanged through this check. The expired East copy remained
retained until the replacement passed.

The fixture application Secret then received a new password through guarded identity and
resource-version tests. The same update changed its derived URI and password-file fields. The
operator reconciled the password from the reload-labelled Secret. No password or Secret body
entered the saved evidence. The old client received a password authentication failure. Its
client SQLSTATE was absent. A new client verified the new credential on West, Pacific, and the
fresh East copy. Their six-row records still match.

## Controlled handoff and return

West wrote row seven and the fresh East copy caught up before demotion. The operator returned a
new demotion token. West then passed all shutdown checks: the recorded Pod UID matched,
`pg_ctl` returned exit three, control data reported shutdown, and no PostgreSQL process
remained. West stayed fenced while East received that token and promoted.

East accepted row eight with West still stopped. The elapsed time from confirmed shutdown to
that write was 423.31 seconds. It includes the operator wait and local validation time. It does
not measure an unreachable-writer failure or a whole-region outage. West resumed as a read-only
copy. West and Pacific matched East's eight rows before the return.

The return used a new East demotion token and the same shutdown checks on East's current Pod.
West promoted and accepted row nine with East still fenced. The elapsed time from confirmed
East shutdown to the verified West write was 88.00 seconds. East resumed as a read-only copy.
West, East, and Pacific matched all nine rows through verified TLS. Their SHA256 was
`41d6baabdbe5939aef12e688a84c6761babb9db6165949aecd4b192b4145f6b1`. West was the only writer.
All eight fixture claim UIDs remained unchanged through final parity.

An early West rejoin request failed after the fixture fence was lifted. A bounded readiness
wait and separate record readback passed. The first return status reported a writer, but the
next write connection failed. A later Pod restart and Ready state were observed. The next
status read confirmed that row nine was absent before one write retry. That write and all
subsequent readbacks passed. A temporary harness also expected record fields from the compact
catch-up result. The corrected harness uses a separate status read. Failed receipts remain
retained. These corrections did not widen connection or statement limits.

## Cleanup and production preservation

Normal deletion used recorded UIDs and current resource versions. All four fixture clusters,
eight claims, client Jobs, client Pods, and the code ConfigMap are absent. The protected
production copies, including the earlier East expiration drill, remain outside fixture cleanup.

Both namespaces retain all 110 original PVC UIDs and specifications. All original controller
specifications match the initial capture. The original native Cluster UIDs also match. Six
TimescaleDB StatefulSets changed UID with unchanged specifications during this run. Those
resources were not fixture targets. Their controller metadata is retained for a separate drift
diagnosis. The existing Pods retained their UIDs and were Ready at that capture. The two
zero-replica handoff controllers still had no Pods. This run does not claim that every
production controller UID stayed unchanged.

After cleanup, the final read-only production sample passes on the writer and all five retained
copies. They share system identifier `7676251926143000596`, enabled checksums, and 35 device
identities. Every copy streams beyond source position `39/DB0A0A98`. The source has seven TLS
1.3 replication connections. The final sample uses a different identity serialization from the
initial sample. Its MD5 is `94a66f6f60187b3211c3b65787e84f2c` across all six databases. These
samples do not prove complete telemetry parity.

## Validation and remaining scope

The focused generator, identity, TLS, cleanup, placement, and client regressions pass 34 cases.
Both maintained source modules pass Mypy. Error prose scores 0.74 in strict mode. The first
aggregate run stopped on TODO formatting after its record changed. Its Python, frontend, and
test stages did not complete. The final `make all` rerun passes formatting, lint, all three
Mypy groups, frontend checks, nine JavaScript tests, shell tests, 4,639 main Python tests, and
148 isolated Dagster tests. Eight existing conditional tests skip. The main suite takes
1,221.34 seconds. The Dagster suite takes 24.06 seconds. The repository has no coverage target.
The maintained source hashes match the focused tests and live client.

Independent Standards and Intent reviews report no current-slice blockers. The frozen review
patch SHA256 is `1d18831b5e87485384b07406d0a19321fa34bf40b8193b4f48b9f1654a5a2ee3`. Final
records receive a separate documentation check. Unrelated patches and staged content remain
unchanged.

Production promotion, TimescaleDB extension recovery, application routing, and
unreachable-writer fencing remain outside these native fixture results. The SouthEast
mitigation remains open. The broad regional preparation task remains in progress.

Maintained sources:

- `sensors/thingsboard/regional_qualification.py`
- `sensors/thingsboard/regional_qualification_client.py`
- `tests/test_thingsboard_regional_qualification.py`
