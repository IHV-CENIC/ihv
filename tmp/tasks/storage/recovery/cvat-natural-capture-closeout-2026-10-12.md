# CVAT natural capture and recovery-copy closeout

- [x] Add independent regional copies of CVAT cloud files and qualify coordinated recovery.

The last listed gate passes. The original scheduled East capture completes on October 12 at
06:54:03 UTC, or October 11 at 23:54:03 Pacific. Its only container exits zero without a
restart. Independent destination-only readback qualifies all new receipts and the matching
encrypted bundle. The completed task and its working marker leave the active TODO list.
Production promotion, sustained outage, reseeding, and exclusive writer fencing remain in the
existing database-replication task. This closes recovery-copy qualification, not production
failover.

## Natural run and identity

The Job is `cvat-coordinated-backup-east-29863127`. Its UID is
`a3211ec1-2c76-426f-9c73-01a243c96be8`. The Pod UID is `eb569882-06de-4618-8d15-8010ec2df9a0`.
The unchanged CronJob UID is `cd041d28-fc76-4010-b14f-fb43540d42e1`. It remains enabled, and
its last successful time matches this Job's completion time. The reader creates no replacement
producer and performs no source or controller mutation. Normal CronJob history manages the
completed scheduled resources.

The captured point contains all 69 database tables, 25 backend files, and 217 cloud versions.
It records unchanged source state during capture. Cloud bytes total 755,365,180. The ciphertext
contains 15,350,374 bytes. Its exact version is `-EjQM4zlitAAnUgtaIGKQ0kmgtQNqaq`. Its SHA-256
is `7d38a1fadbae66e5cf1ba9b8733b92c51915afcc0dfff139bdafadf5fa3c6cd5`. The completion receipt
version is `hSHj8T43NZrQFaE1eQBBfbXjct0pMjO`. Its SHA-256 is
`0d82736a6158096792bfdc13d4b8e65e4f88cc45a4f93ea0b6d77996fbdc818c`.

## Independent verification

One reader has a fixed six-minute deadline and no SDK retry. Its wire guard permits only
selected East GET and HEAD requests. It uses the existing namespace Secret and existing
recovery identity. It requests no West or Central source body and creates no credentials.

Both exact receipt versions pass full byte length and SHA-256 checks. Every cloud body passes
complete length and SHA-256 readback at its exact destination version. All cloud versions,
receipts, and ciphertext have only private owner grants. Anonymous HEAD requests return HTTP
403 for current and exact-version access. All 217 cloud rows match the declared source
inventory hash and byte total.

The complete ciphertext passes exact-version length and hash readback. Authenticated decryption
succeeds. All seven bundle members have safe names and complete bytes. Every declared member
length and hash matches. The backend archive verifies all 25 files. The saved database state
contains all 69 tables. The cloud inventory and bundled cloud receipt match the new completion
receipt. The reader completes without a restart or a deadline extension.

This new point's receipt correctly retains `applicationRestoreQualified: false`. A daily
publisher does not perform an application drill or change a signed capture receipt. Separate
existing East and Central drills qualify the retained nine-task, 414-frame recovery point.
Those drills verify full database/backend parity, annotations, frame hashes and decode,
authentication controls, a disposable write, and dataset export on PostgreSQL 18.6. No second
unchanged application drill is required to observe the natural daily capture outcome.

## Validation and preservation

Native Job, Pod, CronJob, log, receipt, ciphertext, inventory, and readback proof are retained.
Independent archive readback verifies their byte lengths and hashes before plaintext cleanup.
All original object versions and source claims remain preserved. No pruning or producer restart
runs. Original Central failures and the uncertain auxiliary-probe DELETE remain historical
evidence. Old Dagster report mirroring remains retired.

This slice changes only task and recovery documentation. Repository lint and prose checks pass.
Both final review axes clear the completion scope. No new runtime source, image build, database
restart, or production routing change occurs.

Private evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-12-cvat-natural-capture-closeout/`.

Prior proof:

- [East capture and restore](cvat-recurring-capture-2026-10-11.md).
- [Central cloud qualification](cvat-central-qualified-copy-2026-10-11.md).
- [Central application recovery](cvat-central-coordinated-recovery-2026-10-11.md).
