# Complete Map logical recovery

## Current gate

The native capture is terminal with exit one. Its complete directory dump finishes after 701.4
seconds. Full row verification fails after 1,302.5 seconds with `QueryCanceled` and
`canceling statement due to statement timeout`. The container terminates at
`2026-10-11T06:56:06Z`. The Job reports `Failed` with `BackoffLimitExceeded`.

Job `map-complete-logical-local-20261010` has UID `dacae950-3189-46fd-b376-487b49b6b6ad`. Pod
`map-complete-logical-local-20261010-w7lcz` has UID `95ac3140-1c47-4f44-8030-cf4472b89def`.
Zero retries prevent an unchanged repeat. Encryption, archive publication, and exact-version
readback do not start. The completed dump remains unqualified Pod-local scratch. No complete
retained backup or restore qualifies. The source connection closes through the failure path.

Fresh host guards pass after failure. The original primary Pod UID and IP, both source PVC
identities and specifications, and both database Services remain unchanged. Hold another
capture until the full verification method changes. Do not extend the timeout or repeat this
attempt unchanged.

## Complete capture scope

Four dump workers share an exported source snapshot. The capture includes all consumer schemas,
roles, role passwords, owners, grants, database settings, and large objects. It records full
row fingerprints for every stored table from that snapshot. Unfiltered binary copies preserve
extension tables that a normal dump can filter. Column privileges, function permissions, type
permissions, and large-object metadata retain separate source catalogs.

The separate `template_postgis` dump uses its own snapshot. It does not qualify complete
template recovery or a consistent snapshot across databases. The shared application database
remains the task scope. PostgreSQL describes parallel directory dumps and synchronized
snapshots in its [dump reference](https://www.postgresql.org/docs/18/app-pgdump.html).

Private encryption uses the existing recovery recipient and namespace identity. The controller
hashes and privately caches the recipient before encryption. Local decryption must reproduce
the exact archive. East publication must retain a private, explicit version. Complete range
readback must match every byte and the full digest. A private receipt also requires exact
version readback. Pod-local scratch alone does not qualify durable retention.

## Native controls

The pinned existing backup image provides PostgreSQL 18.6, PostGIS, age, Python, and database
and S3 clients. Existing namespace Secrets provide database, S3, and recovery credentials. Only
the public database CA is projected. No new role, credential, Kubernetes API token, or Service
is created. Verified TLS uses the source hostname and pins the original primary Pod IP.

Native SQL checks the primary state and source system identifier `7636818931317841955`. Host
checks guard the original Pod UID, source PVC identities and specifications, and both database
Services. Native proof explicitly requires the final host guard. Neither source data nor
production routing changes. The retained unavailable writer and its fences stay separate.

On timeout or table failure, the controller cancels queued checks and active database queries.
It closes source connections and terminates its child process groups. Failure evidence redacts
database, S3, and age credentials before entering the termination log. Preserve completed
versions. Reconcile only the exact owned multipart upload if publication fails.

## Bounded corrections and proof

The first host capture stops before data export because PostgreSQL 18 no longer exposes the
`lc_ctype` setting. The corrected catalog query confirms `en_US.utf8`. The next attempt stops
because the installed host client lacks zstd. Gzip corrects that client requirement. The third
attempt loses its port-forward connection when the dump begins. No unchanged host retry runs.

The first native claim names an absent storage class. UID and resourceVersion guards suspend
the Job and remove only its empty, unbound claim. The corrected class is the repository's West
`rook-cephfs`. Both UID 70 and UID 1000 fail their first write on that fresh claim. Both
containers terminate before a database connection. Stop this CSI path without a node or storage
investigation. Existing production claims remain unchanged.

The separate native local-scratch preflight succeeds with exit zero. It proves write/read,
PostgreSQL 18.6 tools, existing recovery-key access, verified source TLS, primary identity, and
read-only snapshot export. Its Pod UID is `4bc2e787-939f-490b-aaea-3feed1b17ef0`. The actual
capture uses the same image, user, Secrets, and local-scratch approach.

Python compilation passes. Focused checks cover chunked and empty fingerprints, cancellation of
queued and running checks, and meaningful globals changes. Comparison excludes fresh dump
wrapper tokens only. Native controls and server admission pass. Both independent review axes
clear the frozen local-scratch capture. Their earlier deadline and recipient-input findings are
corrected before this capture starts.

Private controls and live checkpoint: `/tmp/ihv-map-complete-logical-20261010/`. The capture
script SHA-256 is `af04cd313d56b8b5c78eb63e320b5ed2566d04286ac19681ef60d28178011eb1`. The
admitted manifest SHA-256 is
`9d42cbd6b2362bb60b10f1565a35ca97afb06b47dd90e8e0b5e49c6cbc94d348`.

## Snapshot coverage correction

The audit filter `nspname NOT LIKE 'pg_%'` also matches `pgstac`. The complete dump includes
PgSTAC, but the initial source audit omits its metadata and fingerprints. A read-only
supplement imports the same live snapshot, `00000003-00006FA8-1`, before the capture fails. It
captures all 24 PgSTAC stored tables and 458 rows. The complete inventory has 107 stored
tables. The supplement changes only owned scratch metadata. It makes no source writes.

A future capture must use an exact system-schema prefix filter and cover all 107 tables. The
base audit's 83 tables alone do not qualify complete parity. Supplement completion does not
qualify the failed overall capture. A bounded streaming method with local ordering is a
candidate for replacing the timed-out database sort. That method remains unimplemented.

## Scratch cleanup and evidence

Normal UID and resourceVersion guarded deletion removes the earlier failed CSI Job and its Pod,
both completed preflight Pods, and the unused 40 GiB scratch claim. The claim UID is
`4ac989c3-9c67-460e-8beb-d2568d17d75b`. Both CSI containers fail their first directory write,
before any database connection. Absence checks confirm the deleted Job, its children, both
preflights, and scratch claim. Source claims and the terminal local-capture Job stay separate.

Private terminal evidence is retained at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-map-complete-logical/terminal/`.
It contains terminal native status, logs, source guards, supplement controls and receipt, and
guarded cleanup responses. The earlier publication records launch controls only.

## Remaining acceptance

Qualify a changed bounded verification method before another capture. Preserve every consumer
schema and the full 107-table inventory. Retain an encrypted complete backup with private,
exact-version readback and final source identity guards. Restore solely from that retained
backup. Compare all stored tables, large objects, schemas, owners, grants, settings, and
consumer data with the source capture. Qualify native Map, Dagster, authentication, and
archived ChirpStack behavior. Keep the TODO open until these gates pass. Regional promotion and
writer fencing retain their separate requirements.
