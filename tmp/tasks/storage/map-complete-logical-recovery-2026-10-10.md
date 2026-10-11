# Complete Map logical recovery

## Current gate

One native logical capture is running. It uses the complete shared `ihv-cenic` database, not
only the PostGIS update scope. Backup qualification and complete restore remain open. Do not
restart the capture after an observation timeout. Inspect the same Job and its native result.

Job `map-complete-logical-local-20261010` has UID `dacae950-3189-46fd-b376-487b49b6b6ad`. Pod
`map-complete-logical-local-20261010-w7lcz` has UID `95ac3140-1c47-4f44-8030-cf4472b89def`. Its
container is running on `exp-19-12.sdsc.optiputer.net`. The Job has a 55-minute deadline and
zero retries. The capture controller has a 50-minute deadline. The directory dump has a
20-minute deadline.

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

## Remaining acceptance

First inspect the same Job's terminal result and exact-version retention proof. Verify the
final host source guards. Then restore solely from the retained encrypted backup. Compare all
stored tables, large objects, schemas, owners, grants, settings, and consumer data with the
source capture. Qualify native Map, Dagster, authentication, and archived ChirpStack behavior.
Keep the TODO open until these gates pass. Regional promotion and writer fencing retain their
separate requirements.
