# Sensor count interval disposition

## Result

Archive this investigation after one bounded comparison on October 11, 2026 UTC. The February
monthly count equals the sum of all 28 daily counts: **6,193,912**. Mapping each value to `1`
before counting and equivalent Pacific bounds give the same total. These 31 read-only queries
make no writes and restart no services.

The historical cause remains unproven. This disposition closes an inactive investigation, not
an engine defect. It does not qualify monthly counts for other intervals or validate an older
export against today's changed data. Keep daily export batches authoritative.

This follows the user's request to close the backlog without exhaustive failure investigations.
It also follows the TODO policy to archive recovered investigations with evidence and reopening
criteria.

## Historical finding

On September 16, the public endpoint returned **4,080,626** for February 1 through March 1,
2026 Pacific. Consecutive daily counts over the same interval summed to **4,154,165**.
Equivalent UTC bounds and mapping values to `1` did not change the lower monthly total.

All 243 daily counts matched the January 1 through September 1 export: **28,932,289** rows. The
eight monthly counts summed to **28,806,623**. Sampled daily raw reads stayed within bounds and
the export contained no duplicate rows. These historical checks support the daily export. They
do not establish why the monthly count differed.

The original queries and signals were recovered from the September 16 session records. The
current check pins the historical repository catalog, excluding `EM300-DI` as the exporter
does. All 25 selected names also match the current catalog. No additional measurement filter
applies.

## Current comparison

The endpoint is `https://nrp-thingsboard-influxdb.nrp-nautilus.io/public`. Queries use the
existing public read token without copying its value into evidence. The bucket and organization
come from the maintained notebook owner.

| Query                  | Bounds                                                       |     Count |
| ---------------------- | ------------------------------------------------------------ | --------: |
| Monthly count          | February 1, 08:00 UTC through March 1, 08:00 UTC             | 6,193,912 |
| Sum of 28 daily counts | The same interval, partitioned into adjacent 24-hour windows | 6,193,912 |
| Mapped count           | The same interval, with each value mapped to `1`             | 6,193,912 |
| Pacific monthly count  | February 1, 00:00 -08:00 through March 1, 00:00 -08:00       | 6,193,912 |

Every range includes its start and excludes its stop. All queries use the same direct device
predicate and `_field == "value"`. The first 30 queries finish in **15.143 seconds**. The
equivalent Pacific query finishes in **4.598 seconds**. Each request has a 20-second timeout.
The first comparison also has a 240-second outer deadline. No unchanged retry follows the green
result.

The replay catalog revision is `99e5d44bef810ee113c160c21c763a877e1b69a5`. Its SHA-256 is
recorded in the private verification receipt. This is the historical repository catalog, not a
recovered September 16 container filesystem.

Independent parsing checks every saved response hash and recomputes all 31 count totals.
Monthly, mapped, Pacific, and summed daily results must agree. This directly checks the
reported interval symptom. It does not compare complete row identities across those queries.

## Limits and disposition

The October field repair and historical backfill changed the source after September 16. The
[field recovery record](../../../../k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md)
documents those changes. We did not replay the exact September 16 shard and cache state.
Today's larger count cannot prove which change removed the earlier discrepancy.

No historical cause, engine fix, or automatic monthly-count guarantee qualifies. Do not reopen
this investigation merely because an old count differs from today's data.

Reopen it if a fresh comparison reports unequal counts for identical filters and adjacent
bounds. Retain the exact Flux queries, raw responses, UTC boundaries, source identity, and
engine version. Compare complete row identities if the count disagreement persists. Keep that
work bounded.

The current exporter and its daily batching remain unchanged. Production images, workloads,
claims, schedules, tokens, and query permissions remain unchanged.

## Evidence and validation

Private evidence is under:

```text
/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-count-interval/
```

The publication contains **68 files** plus its manifest. It includes 31 Flux sources, 31 raw
responses, the replay catalog, original historical receipts, the probe, its log, current
results, and independent verification. Every published file passes byte and hash readback.
Files have mode `0400` and the evidence directory has mode `0700`.

The manifest SHA-256 is:

```text
6b56a3e2b432f3f65781ba9f0f2d880554e6ca798112dcaa7628955fff95bc3a
```

The first local probe failed before interpretation because the client returns an HTTP response,
not a string. The corrected probe decodes response bytes before saving and parsing them. The
corrected comparison completes successfully. That local adapter error is not an endpoint
failure.

Owned changes are this record, the InfluxDB README, the changelog, and the matching TODO span.
Unrelated notebook work and prior TODO deletions are excluded. No runtime code changes. The
final documentation gate and independent reviews are recorded in the closeout receipt.
