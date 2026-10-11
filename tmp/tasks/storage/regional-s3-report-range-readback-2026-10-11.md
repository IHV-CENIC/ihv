# Bounded East report ranges

The failed worker retains 386 complete report proofs and 12,046,227,095 bytes. The next reader
resumes that exact checkpoint and uses bounded ranges for objects larger than 8 MiB. Full East
readback, complete older-version checks, Central completion, and update scheduling remain open.

## Method

Each large-object request includes its captured version ID, ETag condition, and one range of at
most 8 MiB. The reader requires HTTP 206, the exact content range and object size, the captured
version and ETag, and complete segment bytes. It buffers one segment in memory. Only a complete
segment contributes to the ordered whole-file SHA-256 and MD5 hashes. Single-part ETags still
require matching whole-file MD5. Multipart ETags do not claim MD5.

A connection or stream interruption discards that segment and permits at most three attempts
for the same range. Completed segments do not repeat within the process. Permission errors,
missing versions, failed conditions, service response errors, invalid identity, and deadline
failures stop the reader. Every received byte consumes the shared bandwidth limit, including
discarded bytes. Every attempt uses the original deadline. SDK and Job retries remain disabled.

Small objects retain one streamed request. Four object readers share the original 32 MiB/s
limit, 2 GiB memory, and 512 MiB scratch space. Report bodies do not use disk. Checkpoints
retain only complete objects. A process loss can lose partial-object progress. This method does
not provide durable byte-offset resume.

## Qualification

All 71 focused tests pass with warnings treated as errors. An interrupted second segment
repeats only that range, closes every stream, charges discarded bytes, and preserves both
whole-file hashes. Controls reject ignored ranges, wrong ranges, versions, ETags, lengths,
truncation, excess bytes, and single-part corruption. All six supported transport exception
types stop after three attempts. Service errors and expired deadlines do not retry.

The aggregate passes 5,166 main tests and 148 Dagster tests, with 38 documented skips. Both
independent reviews clear the frozen method patch
`c709307ee6e997e0e9f05aa09bae5adc1b4c60462d23f14b4cb1084ed4949fbd`. The response identity
checks remain explicit in each branch because their size contracts differ. The informational
duplication heuristic requires no extra module or task.

The native East fixture completes at exit zero. It loads the exact 386-row checkpoint and reads
the large captured version's first, middle, and tail segments twice. All repeated hashes match.
Independent host reads match all three segments and independently verify the seed checkpoint.
The samples cover 20,791,332 bytes, with 41,582,664 bytes read in the native repetitions. All
requests use the reviewed 8 MiB limit and exact version, ETag, range, and size guards. The West
negative control is blocked before HTTP. These samples do not qualify the whole object.

Qualification Job UID: `9160cc6e-f25f-4021-a8c5-85acbacb9bbc`. Qualification Pod UID:
`792a1ec3-d907-4e9b-b3d0-29a2b127a0df`. Private evidence is retained at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-report-range-readback/`. Its
qualification inventory SHA-256 is
`bb2c9d8196da87c10c52528d46d766be8ad2a4f9b6cd537b1e6b270e936f1924`. Normal UID-guarded deletion
removes the completed Job, Pod, and ConfigMap. All are absent.

## Changed full reader

One changed full reader starts at 23:13:37 UTC with zero Job retries and the original
three-hour limit. Its immutable ConfigMap contains only the reviewed production reader. The
qualification harness is absent. Native startup shows the original Pod running with zero
restarts. Independent exact-version readback verifies its new initial checkpoint: all 386
original rows, 12,046,227,095 bytes, and the same complete frozen inventory. All 56 namespace
claim identities and specifications match the preflight capture.

Job: `regional-s3-report-ranges-east-20261011`. Job UID:
`88c6de02-2582-40e8-a719-29bc84fe8ea2`. Pod UID: `0a4dfc91-a9b0-44c8-be42-0dbc4884b911`.
Reviewed and deployed code SHA-256:
`049e7c2c8e56580f88cd276a04501263f24fd8d9ada3341a06d11725c8e13d04`.

Full 70,221-file readback remains open. Do not repeat this worker or extend its deadline.
Inspect its terminal result after other work. Retain the last verified complete-file checkpoint
before any later changed method. Central, complete older-version reads, current West parity,
and a sustainable update schedule remain separate open gates.

## Preservation

The immutable baseline is `c624b05ae2f09fa48f4fd7b54f1c0ecb6482517c`. Work uses an isolated
checkout. Existing notebook changes and their changelog entries remain outside this slice. The
original captured inventory, 386-file checkpoint, initial East copy, report objects, namespace
Secrets, source claims, production routes, and schedules remain preserved.
