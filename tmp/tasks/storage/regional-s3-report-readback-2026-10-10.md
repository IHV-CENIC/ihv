# Full East report readback

The original East copy completes all 71 batches at 18:06:08 UTC. Independent reads qualify
every receipt and all 70,221 exact selected names. This closes the initial East copy gate at
its downloaded-comparison checkpoints. The selection fixes names, not source versions or an
atomic snapshot. Central remains held after its terminal signature failures.

## Reader and proof

One complete standalone worker owns the separate East readback. It uses the existing namespace
credential references and immutable YOLO image with boto3. It configures verified HTTPS and
rejects West or another host before HTTP transmission. A real SDK negative control must fail
before the first East request. The read client also rejects write operations. No source or
report object changes.

The reader verifies the retained list hash, all 70,221 unique names, and East bucket
versioning. It inventories current and natural older versions for the complete selected set. A
missing name, current deletion marker, duplicate current version, or stalled pagination fails
the gate. Returned East version IDs fix the reads. The inventory does not claim an atomic
snapshot.

Full mode reads every captured current version with four streams and a shared 32 MiB/s limit.
Each read checks its version, ETag, byte length, and complete body. Single-part ETags also
receive MD5 checks. Every read retains its SHA-256. Multipart ETags are not treated as
full-content MD5 values. One failed read stops concurrent streams. No full body needs local
staging. Ten naturally retained older report versions also receive complete reads. Their scope
remains a sample, with all older-version metadata retained separately.

Only an exact private auxiliary proof prefix permits PUT operations. The publisher verifies
both compressed proof files before publishing the completion record. Each published object
receives exact-version byte readback before native success. No report delete, old-version
delete, claim, API token, production route, or schedule changes.

## Bounds and validation

Preflight has a five-minute Job deadline and a four-minute application deadline. It checks full
name coverage, ten older versions, one current body, and auxiliary publication. Full mode has a
three-hour Job deadline and a shorter application deadline. Both have zero retries, one CPU, 2
GiB memory, and 512 MiB temporary space. The native image remains unchanged. Server admission
passes the ConfigMap and both Job shapes.

The focused suite passes 34 tests with warnings treated as errors. It covers wrong inputs,
incomplete bodies, wrong versions, corrupt single-part bytes, missing reports, current deletion
markers, duplicate versions, stalled pagination, abort behavior, and real SDK transport guards.
The complete worker also runs from a foreign directory without repository files. The first SDK
publication test exposes a guard against the wrong pre-endpoint path. The corrected guard
checks the complete request URL and passes. Initial manifest decoding rejects numeric labels.
Quoted labels pass native admission. The local system interpreter lacks YAML support. The
existing repository interpreter supplies it without an install.

The full `make lint build test` passes 5,045 main tests and 148 Dagster tests. It retains 8
existing skips. Standards and Intent reviews find no blockers. The review follow-up clarifies
the module description: current-version reads are complete; older-version reads are sampled. No
executable changes follow the aggregate. Ruff and native ConfigMap admission pass again.

The immutable ConfigMap is created once with UID `c47ca395-1388-4dde-88a9-346cd7474ba9`. Its
complete worker bytes match SHA-256
`749213b6495ab35f276c2c3a1317b84f2385f2a46a6b50ef120cf42ea1605314`. Preflight Job UID
`4f721504-88c4-48f5-b8ee-28588817841f` starts at 18:31:23 UTC. Its five-minute deadline and
zero retries remain enforced. Full live readback requires a successful native preflight and its
proof. Admission or launch does not qualify that gate.

The initial-copy evidence archive contains 227 files and passes complete byte readback. Its
inventory SHA-256 is `9117066629023c4ed441366e1e3213838bac4b04b5aaddadffde0ed6b233e5c6`. It is
retained under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-east-report-initial-complete`.
Reader evidence remains under `/tmp/ihv-report-readback-20261010/` until closeout publication.
Neither launch nor prepared code is reported as a completed readback or whole migration.

## Terminal preflight disposition

The same Job reaches `DeadlineExceeded` at 18:36:36 UTC. Its last observed container state is
`ContainerCreating`; no worker run or proof qualifies. Its Pod is absent at the terminal read.
The immutable ConfigMap and terminal Job remain retained. No full Job, retry, image rebuild, or
node investigation starts. Resume only with a bounded usable runtime method. The prepared
worker remains tested, but full destination readback remains open.

## Qualified replacement runtime

The replacement preflight uses the existing immutable alert-audit backup image and `python3`.
Only its name, image, and interpreter differ from the initial preflight. It retains the same
worker bytes, immutable ConfigMap, namespace credentials, limits, deadlines, and isolation. The
reader needs no repository imports. No image rebuild or node investigation runs.

Job UID `9b08eb31-e654-42dc-9786-97516dad9aa2` and Pod UID
`db414ad0-943d-44f1-b426-83972c6e87bc` pass native completion and exit-zero checks. The worker
completes its preflight checks at 19:15:08 UTC. Independent exact-version proof reads verify
all 70,221 captured names, metadata for 14 natural older names, ten complete older bodies, and
one 10,244-byte current body. All three private auxiliary proof files pass complete byte
readback. West remains blocked before HTTP. This qualifies the preflight, not full current-body
coverage.

The first independent verifier rejects an extra native environment entry. Namespace admission
appends exactly `NVIDIA_VISIBLE_DEVICES=void` to this CPU Pod. The corrected binding accepts
only that exact appended entry and preserves every submitted setting. Seven controls reject
other values, extra variables, changed mode, changed resources, and extra containers. Both
review axes clear this correction. The original failed verifier evidence remains retained. Only
the read-only verifier runs again. The preflight Job never restarts.

The full manifest now selects the qualified image and interpreter. Its existing full mode,
three-hour deadline, zero retries, resource bounds, immutable code, and Secret references stay
unchanged. Its guard test checks the new exact digest and command. All 34 focused tests pass.
The aggregate passes 5,085 main tests and 148 Dagster tests with eight existing skips. Server
admission and both review axes pass. Worker source bytes remain unchanged.

The full Job launches once as `regional-s3-report-readback-east-20261010`, UID
`3fd2be66-63fa-491a-8070-417ce505ba7b`. It retains its 10,800-second deadline and zero retries.
Launch does not qualify full body coverage. The original Job must complete with exit zero and
pass independent native identity, immutable-code, complete proof-byte, and all-name read
checks. Observe this same Job after other work. Do not launch another full reader from a
progress checkpoint.

A separate read-only verifier attempts all 14 naturally retained older versions from the
qualified capture. They total 871,103,092 bytes. It reuses the exact-version streaming owner,
blocks West before HTTP, stages no bodies, and makes no writes. A hard 180-second process
deadline bounds its one attempt. The verifier exits 1 after 150.494 seconds when its shorter
application deadline expires. It produces no complete older-version proof. Keep the ten-body
preflight sample and all 14 older-version metadata entries. Do not retry the unchanged full
older scan. Full current-body coverage, complete older-version body coverage, Central, update
scheduling, and whole migration remain open.

The saved active checkpoint is historical. The original Pod terminates with exit 1 at 21:57:24
UTC; the same Job records `BackoffLimitExceeded` at 21:57:31 UTC. The native log ends with
`ConnectionClosedError` during an exact-version East report read. No complete current-body
proof or completion receipt qualifies. The cause remains unknown. Preserve the initial verified
copy and preflight proof. Hold another full scan until a resumable readback method can retain
completed version-pinned reads. Do not extend the deadline, restart the Job, or investigate
nodes for this transient failure. Actual termination evidence is retained with the original Job
and immutable ConfigMap. Full destination readback and the parent migration remain open.

Verified private runtime evidence is retained under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-east-report-readback-runtime`. It
includes preflight proofs, retained verifier failures, reviewed controls, full launch identity,
and the dated active checkpoint. Full completion remains a later qualification.
