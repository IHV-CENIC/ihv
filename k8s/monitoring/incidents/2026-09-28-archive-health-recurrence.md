# September 28 archive health recurrence

## Live alert

The `ihv-chirpstack-archive-deadman` CronJob reported a fresh Mac Studio watchdog heartbeat,
with `delivery-backlog` and `checksum-audit` failed checks. This is an active alert, not a
heartbeat outage. The read-only namespace and Mac captures are in
`/tmp/ihv-sections-1-2-20260928/archive-deadman/`.

The Studio was reached through the existing UniFi Teleport VPN. Tailscale was left running, and
the local `rclone` processes remained present. The archive container reported 294,917
application events, 294,923 application receipts, and 333,396 gateway frames at the first
readback. Its ledger had two old ThingsBoard deliveries still pending, with no blocked
deliveries. The two old rows had 1,972 and 1,181 attempts, respectively, with no HTTP status.
Later snapshots also included normal recent deliveries that may clear on retry. The old rows
date from September 21 and 24. Their last error is
`ThingsBoard accepted telemetry but source values are not stored`.

## Exact-value check

Both old rows belong to `SenseCAP-S2103-CO2-2`. At their source timestamps, a read-only
ThingsBoard query found every expected key. The only mismatch was `data_payload`: the archived
value is a 46-digit string beginning with `0`, while the stored value is the same remaining 45
digits. A query limit of 3 and a limit of 5,000 returned the same one point per key. This rules
out a truncated read and establishes that the zero was lost along the storage path. The current
replay verifier correctly refuses to settle these deliveries as exact source values. The query
did not change the ledger or stored telemetry. It printed key names, types, lengths, and match
status, without payload values or credentials.

A separate read-only query on a ThingsBoard PostgreSQL replica found `str_v` set for both
`data_payload` points, each with length 45; `long_v`, `dbl_v`, and `json_v` were unset. The
database holds the shortened string. This narrows the loss to a step before or during storage,
without identifying whether ChirpStack's direct integration, the replay request, or ThingsBoard
processing first removed the zero.

Do not treat numeric equivalence as exact string storage. Keep the archived source, pending
ledger rows, retry policy, and alert until the lossless replay path passes live readback.

## Isolated storage test

A temporary device with the affected sensor's default profile reproduced the loss through both
the device-token and tenant telemetry endpoints. A synthetic 46-digit string starting with `0`
read back as 45 digits under both `data_payload` and another key. A prefixed string read back
with its full text. A single device-token point with the original key and
`ihv_archive_exact_data_payload` stored the canonical original key and the prefixed exact copy
together. Readback matched both expected forms. The device was deleted and a subsequent lookup
returned 404. The sanitized probe output is in the same evidence directory.

The replay change adds a prefixed companion only for ASCII decimal strings with leading zeroes.
Its verifier requires the companion to hold the exact source text and the original key to hold
ThingsBoard's canonical form. This preserves the old key for consumers without settling a lossy
write.

At 17:46 UTC, we built the updated image from the Mac Studio bundle and recreated only
`chirpstack-local-replay`. The new image contains the reviewed source hashes; the old image is
retained as `ihv/chirpstack-local-archive:pre-exact-20260928`. The archive intake container
kept its original ID and stayed healthy. The replay container became healthy on the new image.
The original source files are backed up under
`/Users/ihv/chirpstack-docker/local-archive/backups/archive-exact-20260928/`.

The first natural retries wrote the exact companion for both old points. Independent tenant
readback found their 46-digit source values under the companion key and the canonical values
under the original key. The September 24 row settled at attempt 1,193. The September 21 row's
immediate post-write check ran before readback was ready; its next natural retry settled at
attempt 1,985. Both ledger rows now say `delivered`, and direct readback verifies every source
value at both original timestamps. The archive and replay containers remained healthy. The
Tailscale transfer remained running during the rollout.

The 18:02 UTC cluster deadman Job reported only `checksum-audit` as failed. Its fresh Mac
Studio heartbeat no longer listed `delivery-backlog`. Current new uplinks continue through the
normal short delivery queue; a transient ThingsBoard post-write check may need a natural retry.

## Separate checksum audit

The September 27 weekly checksum audit still reports `failing`, with a run start of 11:00:05
UTC. Its sorted-tree path mismatch was traced to six July 3 files and aligned on September 28.
The alignment has local and S3 inventory and SHA-256 evidence. See
[the checksum review](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/CHECKSUM_AUDIT_20260927.md).
That proves the targeted repair, while the scheduled full audit has not passed again. Preserve
the failed state and alert until a full scheduled or equivalent content audit succeeds. Keep
this check distinct from the ThingsBoard delivery backlog. The prior full audit read 3.092 TiB
from the raw tree and ran about 20 hours. A Tailscale file move is active, so do not start
another full disk and network read during that move.

The Tailscale move completed at 2026-09-29 04:48:38 UTC: 9,816 of 9,816 files moved, zero
errors, and its process exited. UniFi Teleport then connected while Tailscale stayed connected.
The Mac Studio's installed `com.ihv.checksum-audit` LaunchAgent started at 04:50:03 UTC. Its
separate state reports `running`. This is a full read-only audit, but it has no terminal result
yet. Keep the independent alert until that result and its raw and sorted reports pass.

On September 29, that audit finished with `status=ok` and launchd exit status 0. Its full raw
and sorted reports contain 506,094 and 242,892 matches, with zero differences. The September 30
cluster deadman reported a healthy heartbeat and no failed checks. See the
[full audit evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/CHECKSUM_AUDIT_20260927.md#full-audit-after-path-alignment).
