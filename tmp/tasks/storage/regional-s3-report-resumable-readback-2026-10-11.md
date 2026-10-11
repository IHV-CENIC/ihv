# Resumable East report readback

The changed reader retains completed version-pinned reads before a failure. Full East body
coverage remains open. Central remains held after its signature failures. Existing report
objects, the verified initial copy, credentials, routing, and schedules remain unchanged.

## Captured inventory and checkpoints

The new `resumable` mode retains all captured current versions and natural older metadata
before any report-body read. It retains each completed older-body sample read before reading
the next sample. An interrupted sample resumes only its missing versions. All 70,221 names
remain bound to the original retained selection hash. West requests fail before HTTP. The read
client cannot write. The publisher permits only three private auxiliary keys under the current
Pod identity and selection hash.

A checkpoint contains exact version, length, and SHA-256 references for the captured inventory
and completed-row proof. Each auxiliary object receives full exact-version readback before its
checkpoint qualifies. Checkpoints retain complete object reads only. The reader publishes one
at every 1,000 completed names and after a terminal read failure. An unchanged inventory and
proof do not publish again. A failed checkpoint publication does not trigger another
publication attempt.

An optional `READBACK_RESUME` token identifies one exact checkpoint version. The reader checks
all proof bytes, gzip bounds, selection coverage, object identities, version IDs, lengths,
ETags, SHA-256 values, and available single-part MD5 values. It rejects duplicate, partial,
wrong-owner, and conflicting records. Resume uses the same captured inventory. It skips only
qualified completed reads and reads every remaining name. No fresh inventory replaces it.

The final gate still requires every selected name and the exact captured byte total. It retains
multipart SHA-256 values without treating multipart ETags as full-content MD5. Older body
checks remain a ten-version sample. The inventory is not an atomic snapshot. Current West
parity, Central completion, complete older-version reads, and update scheduling remain separate
open gates.

## Bounds and validation

The Job retains its three-hour deadline, zero retries, four streams, shared 32 MiB/s limit, one
CPU, 2 GiB memory, and 512 MiB temporary space. No claim or namespace API token is added. The
application retains its 10,200-second budget and reserves its last 120 seconds for evidence
retention. Data reads stop earlier. Retention has its own deadline so a stopped data stream can
still publish completed progress. No report body is staged on disk.

All 50 focused tests pass with warnings treated as errors. The interruption regression retains
completed rows, resumes from the exact checkpoint, and reads only missing names. It proves that
resume does not refresh the inventory or repeat completed older sample reads. A separate
historical interruption retains the full inventory and its first completed sample body before
resume reads the remaining sample and all current files. Negative controls reject wrong
versions, hashes, identity fields, duplicate rows, incomplete lines, wrong owners, false
completion flags, and oversized or inflated proofs. Failed publication cannot qualify a resume
token. Existing preflight and full modes remain supported.

The aggregate passes 5,145 main tests and 148 Dagster tests. Its 38 skips have documented
exemptions. Both review axes clear the corrected method. The original review found that older
sample reads preceded inventory retention. The correction retains inventory and empty proof
before any body, then retains each complete historical sample before reading the next one.

## Native qualification and deployment

Two separate native Jobs qualify checkpoint retention and resume against East storage. Both
complete with all containers at exit zero. Each retains the complete 70,221-name inventory and
ten historical sample proofs. The first retains one current body, then stops through a
controlled qualification fault. The second loads that exact checkpoint, skips its verified
body, reads one new body, and retains two complete rows. Both checkpoints pass independent host
exact-version proof readback. Their frozen inventory hashes match.

| Phase  | Original Job UID                       | Original Pod UID                       |
| ------ | -------------------------------------- | -------------------------------------- |
| Retain | `44bcadd3-790c-442c-9c47-7fc19acd5ac6` | `26357398-8b88-47ee-8a70-7c479cfdd303` |
| Resume | `49230e01-07da-4856-929d-a71a634b02de` | `5474d8bb-66cb-4bcb-a74c-266ed750ad75` |

The controlled fault acts before HTTP for unselected current bodies. The qualification changes
checkpoint cadence to one body. It preserves full metadata coverage and uses the actual reader,
checkpoint owner, and East SDK. It proves recovery of completed progress, not complete report
readback. Private records are retained before both completed Jobs, Pods, and ConfigMaps are
removed normally. The fixtures are absent.

The full worker is `regional-s3-report-resumable-east-20261011`, UID
`d90cb8bc-7b56-4d76-b4c9-0c695d57b326`. It resumes the exact two-row checkpoint with all 70,221
names still required. Its immutable ConfigMap contains only the reviewed production reader. It
uses the normal 1,000-name checkpoint interval, original resources, three-hour deadline, and
zero retries. The qualification fault code is absent. Native launch does not qualify full
coverage. Keep the migration task open until complete body and byte coverage pass. Hold another
worker until the original terminal result and a retained checkpoint establish the next step.

Private qualification evidence is retained under:

```text
/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-report-resumable-readback/native-qualification/
```

All 20 files pass byte and hash readback. The inventory SHA-256 is
`39a9ec73e92e0e551a1d779084c233f20a0259e28d1d414b3c163048db3fcd59`. Files use mode `0600`;
directories use `0700`. Full East readback, Central transfer, complete older-version checks,
and sustainable scheduling remain open. The
[earlier record](regional-s3-report-readback-2026-10-10.md) retains the failed full reader and
its original evidence.

## Full-worker terminal result

The original full worker fails on October 11 at `22:22:25 UTC`. Its container exits 1 and its
native Job reaches `Failed`. A response-stream connection breaks after 7,097,335,844 bytes of a
36,536,401,956-byte object. No full object or complete selection qualifies from those partial
bytes. No node or service investigation follows this transient connection failure.

The final checkpoint retains 386 complete rows and 12,046,227,095 bytes. It passes independent
exact-version proof readback. This includes the original two-row seed and 384 new complete
reads. The complete frozen inventory and ten historical sample proofs remain recoverable. The
interrupted large object has no completed-row proof. The worker has zero retries and does not
restart. The next changed reader must resume the final 386-row checkpoint.

Hold an unchanged full reader. The next bounded correction must read large exact versions in
short byte ranges, validate each returned range and identity, and commit bytes to the whole
object digest only after a range completes. Keep complete object length, SHA-256, available
full-content MD5, exact version, all 70,221 names, and total-byte coverage required. Retry only
a bounded failed range within the existing application deadline. Preserve source objects,
private checkpoints, credentials, West blocking, resource limits, and zero Job retries.
