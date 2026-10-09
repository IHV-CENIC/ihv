# Regional S3 client outage test

Central and East recovery reads passed on October 9. The recovery reader rejected West requests
before HTTP transmission. A separate West client continued to write and read. Production
controllers, routes, and schedules did not change.

## Checked recovery set

The frozen inventories contain 25,594 West compute logs, 25,417 Central logs, and 25,419 East
logs. Central holds 70,472,208 log bytes. East holds 70,473,683 log bytes. Each region holds
two approval archives. The three inventories have 12,830 nonempty logs with matching sizes and
ETags. The test selects ten logs spread across that common set.

| Read result                |    Central |       East |
| -------------------------- | ---------: | ---------: |
| Sampled compute logs       |         10 |         10 |
| Complete sampled log bytes |     24,346 |     24,346 |
| Complete approval archives |          2 |          2 |
| Complete archive bytes     | 72,089,600 | 72,089,600 |
| Exact object-version reads |         14 |         14 |

The log bytes and SHA-256 digests match the captured West source. Each archive digest matches
its content-addressed filename. The reader uses an exact returned version ID for each log and
archive. Each sampled log has different version IDs in West, Central, and East. Both regions
also pass current and older reads of a private disposable test object.

The two approval archive digests are:

- `09c5b45c2d16a81141819c2bab843490441036d99e3c3b9645d7ef4c49b86f52`
- `e7538909d9231d0c763934e76997d2fed130b4cb53547e8a1f6cb7cd22f004b0`

## Client fault and West availability

A transport check permits only the Central and East hostnames in the recovery reader. It
rejects West and any other redirect destination before transmission. The West negative control
fails through that same check. The trace records one blocked West request and 66 permitted
regional requests. No permitted recovery request uses the West hostname.

An independent client writes two private West test versions during the regional reads. Exact
version readbacks match both payloads and digests. These are disposable S3 write controls. They
do not prove every application writer's progress. They confirm West remains writable while the
recovery reader cannot use it.

The drill creates two test versions per region under one unique private key. It records every
returned version ID. Cleanup verifies each payload and deletes only those six exact versions.
Final listings find no test version or deletion marker in any region. Existing objects and
schedules remain outside cleanup.

## Central redirect failure

The first two inventory attempts fail with HTTP 302 from Central. A captured failure occurs on
the third listing page and redirects to the same Central hostname. Replaying its exact
continuation token succeeds. Three first-page checks also succeed. These green replies do not
explain the earlier redirects.

The completed test uses at most three attempts for a read that receives an HTTPS redirect to
the same endpoint. It does not follow the redirect or permit a different region. All required
reads must finish with complete matching bytes. The completed run records five listing retries
and five object-read retries in Central. The Central redirect cause remains a separate
maintenance task.

## Limits and evidence

This is a client outage test. Production West stayed available. Ten logs are checked for full
content parity. The complete log prefixes are inventoried, but their bytes are not all reread
in this drill. Both approval archives are read in full. Regional copies have different capture
times and fewer logs than the current West source. The large Dagster report prefix remains a
separate copy task. Production failover and application routing remain open.

The source manifests are unchanged. Before-and-after checks match both schedule identities and
settings. The existing schedules remain enabled. Their latest successful times before the drill
are 05:46:34 UTC for Central and 05:56:00 UTC for East on October 9. No copy Job is started or
stopped by this drill.

Private evidence is in
`../../../ihv-health-evidence/2026-10-09-regional-s3-read-drill-20261009T201249Z/`. It includes
the frozen inventories, full read digests, transport trace, owned-version journal, failed
requests, replay checks, and cleanup result.

## Validation

The private harness syntax, five scoped Markdown checks, and 123 local links pass. The owned
prose meets the repository threshold. Repository formatting, syntax, lint, and all three
type-check groups pass. No maintained runtime source changes in this slice.

The full `direnv exec . make lint` run exits 2 at the final prose gate. Two concurrent CVAT
documents fail: [CROPMIND_MEETING_2026-10-09.md](../../yolo/CROPMIND_MEETING_2026-10-09.md)
scores 3.67, and
[CROPMIND_METHODOLOGY_2026-10-09.md](../../yolo/CROPMIND_METHODOLOGY_2026-10-09.md) scores
3.82. Both contain em dashes. Those files are outside this slice and remain untouched after the
user stops CVAT work. A root maintenance task records the remaining check. The full command log
is retained with the private evidence.

Both independent review axes have no current-slice blocker. The two follow-ups are recorded in
the root TODO. The private evidence includes the frozen patch, checksum, and review report.
