# S3 conditional-write audit

Date: 2026-10-10

## Result

The maintained [write contract guide](../../../../storage/s3-write-contracts.md) records each
writer family's guarantees and limits. Storage and recovery guides link it. Four explicit
conditional PUT sites occur in two CVAT publishers. Both also require content-derived names,
enabled versioning, exact-version readbacks, and privacy checks. No other explicit
conditional-create header occurs in the inspected maintained sources. Generated third-party
requests and historical scratch code remain outside this source audit.

The retained October 8 controls verify six HTTP 200 responses with conditional headers. Each
region created two different versions. All fixture versions were removed. The audit makes no
new PUT, deletion, application test, or endpoint change. It preserves the user's CVAT pause and
all concurrent source work.

## Scope and verification

Parse 1,375 maintained Python files without executing them. Record 35 upload or copy call sites
in 22 files. Inspect the additional presigned-upload owner and maintained CLI and Job paths.
Freeze 32 complete source files and their hashes. The inventory distinguishes direct calls from
caller wrappers. It also includes ordinary replacement and selected-version copy.

All 123 focused tests pass. They cover backup acceptance, queue ownership, selected-version
copy, gallery publication, failure-log upload, reviewed media operations, and cache dispatch.
These local tests qualify their stated contracts. They do not prove endpoint enforcement or
unreachable-writer fencing.

The alert-audit receipt does not identify the version created by its upload. The guide retains
this limit alongside complete latest-object readback. It does not invalidate independently
captured version and restore evidence. HEAD-before-copy and generated-marker paths also retain
separate exclusive-worker requirements under the existing writer-fencing and recovery tasks.
The audit does not initiate unrelated publisher rewrites or new outage investigations.

Repository lint passes. All 32 audited source hashes remain unchanged, and all 40 local links
resolve. The guide scores 2.19; strict recovery directives score 0.00. Standards and Intent
reviews report no blockers. No runtime source changes, so coverage and deployment are not
required for this guide.

The first lint run rejected the guide at 2.52. Remove three unsupported verbs; the final
repository lint run passes. Preserve both validation results in the evidence.

## Evidence and ownership

Owned files: the write contract guide, storage README, recovery README, TODO, changelog, and
this record. The immutable slice baseline excludes all prior work and active CVAT changes. The
source snapshots are read-only evidence.

Retained evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-s3-conditional-write-audit/`.

Scratch evidence: `/tmp/ihv-s3-conditional-write-audit-20261010/`. It contains the source
inventory, complete source snapshots, original regional control receipt, source hashes, focused
results, and review and validation records.
