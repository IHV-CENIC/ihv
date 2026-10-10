# PurpleAir historical DNS closeout

Date: 2026-10-10

## Decision and current result

Close the October 5 historical DNS investigation by disposition. Cause remains unknown. No new
paired probe or node investigation runs. The original failure and October 6 Fiona recurrence
remain preserved. Later success does not identify their cause. The prior
[diagnosis](../../../k8s/monitoring/incidents/2026-10-06-purpleair-dns-diagnosis.md) stays
unchanged as a dated historical record.

The retained natural Job `ihv-purpleair-sync-29860480` completes at 10:40:56 UTC. Its UID is
`e11435d7-e95c-4496-b285-d47cc14b4a75`. The successful Pod on `rci-tide-gpu-01.sdsu.edu` has
UID `78c3782d-0b4a-48a4-95f0-766c96ed27f5` and exits zero. Its credential-free report contains
sensor 286076, a 10:38:45 UTC sample, and 25 fields. It reports one accepted record in
ThingsBoard and one in InfluxDB, with dry run disabled. The deployed collector digest matches
the original failure's image.

These acknowledgments are collector evidence, not independent full sink readback. The earlier
10:20 natural run also reports one record in each sink. Both results retain their exact Job and
Pod identities, reports, timestamps, and image digests.

The 10:54 UTC native read reports another natural success at 10:50:16 UTC. The CronJob UID and
complete specification match the initial read. This is a fresh scheduler success record, not a
new full sink readback.

## Recent failures and admission limit

The 10:30 Job fails after three attempts. Two Humboldt Pods report ThingsBoard HTTP 500, and a
UCSC Pod reports a ThingsBoard timeout. The first 10:40 Fullerton attempt also reports a
ThingsBoard timeout. The later SDSU attempt succeeds. None of these four captured failures
reports the historical DNS error. Their causes remain unknown. All six selected Pod logs are
saved before ordinary CronJob retention can remove them.

The tenant's direct Chase02 node read is denied with HTTP 403. Current admission and taints are
therefore unverified. The October 9 admission evidence remains historical. No toleration, node
exclusion, collector setting, resource limit, credential, or alert threshold changes. The
maintained 30-minute last-success policy remains intact. An initial discovery query used the
wrong namespace and returned NotFound. The maintained manifest identifies `ihv-cenic`. The
corrected CronJob and Job reads succeed.

## Reopening criteria

Reopen a bounded current service check for a delivery or freshness blocker. Reopen for a
data-integrity failure. Reopen the DNS investigation for a useful new failure capture that
retains hostname, timing, and resolver or source response. Keep normal admission rules. Keep
current exclusions. Preserve failure evidence before cleanup.

Node readiness or admission alone does not require restarting the old paired matrix. No live
resource is created, patched, restarted, or deleted in this slice. Natural collector scheduling
and retention continue. The old prepared probe remains unapplied.

## Validation and evidence

The owned files are TODO, changelog, and this record. Immutable baselines exclude all prior
work. The collector source, manifest, node registry, and historical diagnosis remain unchanged.
Original failure logs and identities are copied from the retained October 6 archive with
SHA-256 checks. Current native Job ownership, Pod exits, images, and report fields pass
explicit checks. Repository lint passes with exit 0. Both review axes have no blocker. Strict
reopening instructions score 0.00.

Scratch evidence: `/tmp/ihv-purpleair-retirement-20261010/`. Retained evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-purpleair-dns-closeout/`. The
bundle preserves the original failure, recent sink errors, natural-run acknowledgments, bounded
read failures, source hashes, baselines, and review dispositions.
