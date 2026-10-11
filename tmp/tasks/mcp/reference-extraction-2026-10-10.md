# Reference PDF extraction qualification

The local parser now recovers the malformed first page with Poppler. It preserves healthy page
text and source PDFs. Production image qualification, affected-input reindexing, and checkpoint
readback remain open. Automatic OCR remains disabled.

## Source copies and parser coverage

The qualification reads eleven West S3 objects through the existing read-only credentials. The
input manifest records each source path, version, byte length, LastModified, and SHA-256. Every
downloaded copy passes byte-length and hash checks. The checks use current downloaded versions.
They do not establish byte parity with the October 8 PVC files. PVC modification times differ
from S3 LastModified values.

The ten zero-chunk inputs still return no text through both pypdf and Poppler. The eleventh
input reproduces the first-page `/DescendantFonts` error. Its three later pages remain
readable. Poppler recovers 6,855 characters from page one. The actual production chunk owners
produce six child chunks and four parent chunks from the candidate document. The recovered
checkpoint records three child chunks and three parent chunks for this document. The four-point
increase does not explain the collection-wide fifteen-point difference.

The extractor runs Poppler only after a primary-parser exception. Each subprocess has a
20-second timeout. A missing tool, nonzero exit, or timeout leaves that page empty and retains
its diagnostic. Later pages remain available. An empty image-only page does not start OCR. The
standard CPU, GPU, and combined Dockerfiles include Poppler. The dated recovery Dockerfile adds
only Poppler and the changed extractor to the qualified October 8 GPU image.

## OCR on copies

A fixed local run renders eighteen image-only pages and the malformed font page. The run uses
two workers, per-command deadlines, and a four-minute outer bound. All nineteen renders pass.
All eighteen OCR commands pass in the corrected run. The source hashes remain unchanged. The
initial run fails because Tesseract cannot read the macOS `/tmp` alias. The resolved
`/private/tmp` path removes that failure. Orientation detection recovers the sideways team page
and certificate.

| Input                                      |  Pages | Candidate child / parent chunks | Disposition                                        |
| ------------------------------------------ | -----: | ------------------------------: | -------------------------------------------------- |
| WindBorne team page                        |      1 |                           2 / 1 | Readable search text                               |
| Soil moisture article                      |      9 |                          30 / 6 | Readable body text, retain figures and tables      |
| Growing-degree-day chart, two source paths | 1 each |                      3 / 1 each | Chart labels readable, numerical table unqualified |
| DLOS8 enclosure drawings, three files      | 1 each |                      1 / 1 each | Reject noisy OCR for indexing                      |
| SDI-12 declaration                         |      1 |                           1 / 1 | Readable search text                               |
| Soil-sensor declaration, two source paths  | 1 each |                      1 / 1 each | Readable search text                               |
| Fruit shape and texture article            |      4 |                           6 / 4 | First-page parser fallback, later pages unchanged  |

The two chart paths contain identical PDF bytes. The two soil-sensor declaration paths also
contain identical PDF bytes. Each path retains its separate source identity. No source is
removed. OCR confidence supports triage, but does not prove accurate numbers or reading order.
The enclosure drawings have mean word confidence from 32.56 to 51.08 and visibly noisy output.
The team page, article, and declarations produce forty-five candidate points across five source
paths. Their figures, tables, signatures, and model numbers require the original PDF for exact
interpretation. Candidate chunks remain local and do not prove live indexing.

## Earlier snapshot comparison

A read-only inventory of the existing East backup claim passes. It retains seven snapshots. The
October 5 through October 8 receipts record 18,602 points. The three later receipts record
18,587 points. The October 8 snapshot is 204,917,760 bytes and passes full SHA-256
verification: `88be425c5f38c8ef5e3ca68de5a449982126fcaea0d8843a532ee258e6683505`.

The first disposable comparison Job fails because the copied Qdrant binary lacks
`libunwind-ptrace.so.0`. The source checksum passes before that failure. The corrected Job
copies the required libraries with the binary. Both attempts have zero retries and a
four-minute Job deadline. Their mounts are read-only, and their Qdrant storage is disposable.
The corrected Job completes with exit zero. It scans every earlier and current point ID. The
earlier snapshot contains 18,602 points, and West contains 18,587 points. Exactly 37 IDs are
absent from West and 22 IDs are new in West. Seven source paths account for the removed IDs,
and four other paths account for the new IDs. None belongs to the malformed-font input. This
reconciles the fifteen-point count difference. The selected payload fields also differ for
2,687 shared IDs. The comparison does not explain source changes, prove vector parity, or
establish that earlier text was correct. Complete ID sets and changed-point payload hashes
remain in the private evidence archive.

## Validation and native build

The parser regression fails before the implementation change. All seventeen focused tests then
pass with warnings treated as errors. Direct extraction of all eleven verified copies recovers
the malformed page, leaves image-only pages empty, and preserves every source hash. A
missing-executable check retains the empty-page contract and diagnostic. The full `make lint`
gate passes. The full `make test` gate passes with 4,945 main tests, 38 documented skips, and
148 isolated Dagster tests. The initial lint attempts stop at formatting in the owned TODO
paragraph. The corrected paragraph passes the final gate.

The native build Job `build-mcp-reference-poppler-20261010`, UID
`e1d360c7-0d90-4534-9b23-c6095bfdc659`, is submitted with zero retries and a fifteen-minute
deadline. Its context contains only the dated recovery Dockerfile and changed extractor. The
2,735-byte context passes complete S3 version readback and SHA-256 verification:
`df0f75e769d68216e44602a5aafb5a7435658b03558d8d4fcc9234a56f69a375`. The build reuses the
documented Kaniko archive and Skopeo publication workflow and existing namespace Secrets. Image
publication and native PDF acceptance remain unqualified. No production CronJob, collection,
checkpoint, or PDF changes.

The native build reaches its fixed deadline and fails at 16:56:27 UTC on October 10. Its
terminal condition is `DeadlineExceeded`. The terminal Job readback retains the original UID. A
fresh Pod list is empty, so terminal container logs are unavailable. The last retained build
log shows Poppler installation and a filesystem snapshot. Image publication remains unverified.
No retry, node investigation, or production change occurs. The prepared fresh-state acceptance
worker remains unsubmitted. Resume only with a bounded native publication method and immutable
image proof. The complete earlier snapshot comparison already reconciles the fifteen-point
count difference.

## Remaining acceptance

Publish and qualify the fallback image through the native image workflow. Verify source bytes
against the selected current inputs before changing production points. Reindex only the
qualified affected inputs with stable source paths and the existing chunk policy. Preserve the
other checkpoint entries. Verify point IDs, child and parent counts, text, and the atomic
checkpoint readback. Resolve the chart and drawing disposition before adding OCR text. Compare
native indexed point IDs with the qualified candidate chunks. The earlier snapshot comparison
is complete.

## Evidence

The private evidence directory is
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-reference-extraction`. It retains
verified source copies, rendered pages, OCR output and confidence data, candidate chunks,
native Job specifications, source receipts, and validation output. Credentials and `.env` are
excluded.

## Bounded closeout attempts

The archive builder repeats under a new Job UID with zero retries. It reaches its
fifteen-minute deadline. Direct native publication then stops at its permission check. The
existing namespace credential has pull and push grants. The slim builder lacks the credential
path setting. The corrected attempt sets `DOCKER_CONFIG` to the mounted file directory.

Job `build-mcp-reference-direct-v2-20261010` has UID `f6f7c859-faea-4b98-bc4e-3f94511121ca`. It
installs Poppler and copies the extractor. Its last retained log shows image pushing. The Job
fails at its fixed deadline at 05:07:22 UTC on October 11. Registry readback returns 404 for
tag `20261010-reference-direct-closeout`. Image publication remains unverified. Stop build
retries here.

The prepared acceptance covers the font repair and five readable OCR inputs. All OCR text
hashes match the earlier source-copy receipts. The native chunk owners must match all 55
candidate IDs and texts before production. Automatic OCR stays disabled. Noisy drawings stay
excluded. Chart numbers remain unqualified.

The prepared production control requires an exact six-file input tree. It checks that candidate
IDs cannot overwrite unrelated points. It requires a verified recovery export before mutation.
It preserves other point hashes and 738 checkpoint entries. It rolls back selected points and
the checkpoint on failure, including result-export failure. These controls remain unsubmitted.
No production source, point, checkpoint, or CronJob changes during these attempts.

Both reviews clear the prepared worker and recovery exporter. Python compilation passes. Native
image acceptance and production readback remain open. The private attempt archive passes byte
and hash readback for 19 files. It includes terminal Job records, registry readback, and
prepared controls:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-reference-closeout-attempts`.
