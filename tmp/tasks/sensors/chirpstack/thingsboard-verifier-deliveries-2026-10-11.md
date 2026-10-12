# ThingsBoard verifier and five-delivery closeout

All five retained SE01 metadata deliveries now pass exact source-value readback and audited
settlement. The expired verifier key is replaced through the existing owner-only archive
environment. Replay resumes successful deliveries. This slice does not qualify the complete
backlog or production regional recovery.

## Failure and repair

A fresh snapshot finds the five ThingsBoard rows pending with zero attempts. The replay worker
is enabled with all three sinks and a verification key. The older ready rows have hundreds of
failed attempts. Ten minutes of ThingsBoard attempts contain 640 failures and no success.

A native read-only trace fails at the first tenant-device lookup with HTTP 401 in 0.147
seconds. The three hypotheses are a stale worker key, a wrong endpoint, and changed tenant
authorization. Live API-key metadata identifies the September replacement as expired. Its
expiry is October 10 at 15:25:32.157 UTC. The existing administrative client still
authenticates at the same HTTPS endpoint.

The replacement uses the same tenant and user with tenant-admin authority. It uses the
maintained service-key convention with `expirationTime=0`. A native trace with only the
verifier key changed passes device, credential, and time-series reads. Empty series initially
reflect undelivered source values. Both the exposed older key and the expired September key
remain disabled. No device token, account, password, permission, or endpoint changes.

The installer changes only `ARCHIVE_THINGSBOARD_API_KEY` in `.env.local-archive`. The file
retains mode 0600. Every other environment byte and runtime value matches. The previous replay
container stops with exit zero. Only replay restarts, using the same image and mounts. All nine
other Compose containers retain their IDs, images, running states, and start times. The new
replay container is `6c5f08ad795ed13ac9c05aaea51f2a4555fc4e7575920d5df5d649a326fd2441`. It
starts on October 12 at 03:32:10.378072587 UTC.

## Exact delivery proof

One bounded operation leases only the five original ThingsBoard rows with normal ready-state
checks and `FOR UPDATE SKIP LOCKED`. It creates normal attempt records and uses the maintained
renderer, sink writer, verifier, and settlement owners. All five FPort 3 renderings contain
only `dr`, `f_cnt`, `f_port`, `rssi`, and `snr`. No historical sensor value is admitted as
canonical telemetry. No device command is sent. Original IDs and original millisecond
timestamps remain intact.

The first operation takes 2.24 seconds. All five initial read-after-write checks fail with the
retained asynchronous-storage message. They remain failed attempts. Independent later reads
find all 25 source values at their five exact timestamps. A changed settlement operation then
prohibits all attribute and telemetry POSTs. It verifies existing stored values and settles all
five rows in 0.896 seconds.

The five failed attempt IDs are 1866570 through 1866574. The five successful verified-only
attempt IDs are 1866803 through 1866807. A read-only audit query confirms all ten immutable
outcomes. HTTP status is null for verified-only settlement because it sends no telemetry POST.

All 15 selected sink rows are delivered. The ten original InfluxDB and PostgreSQL HTTP ledger
rows match every captured field. All five native event fingerprints and exact raw-envelope
SHA-256 values match before and after the operations. The wider ThingsBoard delivered count
rises from 387,277 to 387,383 while normal archive capture continues. At the captured
checkpoint, 11,713 rows remain pending. Those rows are not called complete.

## Validation and cleanup

All 32 focused storage-verification, HTTPS transport, and replay tests pass. The affected live
worker runs with the replacement key. Native exact-source checks and immutable attempt readback
qualify the five-row closeout. The repository changes contain records only and use `make lint`
as final authority. Two independent review axes cover the frozen records and operation scripts.

The temporary replacement-key file and generated old environment copy are removed after live
worker hash comparison. No key value enters Git or the evidence export. No debug
instrumentation changes a maintained module or the long-lived worker. Private credential-free
evidence lives in `../ihv-health-evidence/2026-10-11-thingsboard-verifier-deliveries` beside
the repository.

Remaining: complete backlog reconciliation, complete ingestion health, production writer
fencing, regional routing, and return. Preserve the existing claims and held storage-path
evidence. Do not repeat those paths without a concrete change.
