# CVAT cloud-copy review closeout

The optional shared-owner review is complete. Keep the current owners and serialized inventory.
The review requires no source change before the next migration step. Central copy and recurring
recovery capture remain open. The CVAT pause remains in force.

## Decision and evidence

`read_verified` already owns complete exact-version reads for source objects, destination
objects, and receipts. It checks the returned version and byte length. It also checks SHA-256
and closes the stream. `private_version` already owns exact-version ACL checks and anonymous
denial for both live keys and exact versions. Repeated calls apply these policies to different
retained objects. They do not duplicate the policy implementation.

Source `versionId`, `destinationVersionId`, and `receiptVersionId` describe different objects.
Keep these names in schema 1. A new identity type would require conversion at this serialized
interface. No second identity implementation currently needs that interface. A wrapper around
the existing owners would add an interface without moving meaningful policy.

The deletion test favors the current owners. Deleting `read_verified` or `private_version`
would move their checks into several copy and publication paths. Retain their locality. The
existing shared `head_object` separately owns absent-object handling and propagates other
client errors. Its metadata and sample-read policies do not replace full cloud verification.

The existing tests exercise complete source and destination reads, retained-object reuse,
private receipt ordering, invalid inputs, wrong returned versions, and failed publication. They
reject a public live key even when anonymous exact-version access is denied. These are contract
checks for this decision. They do not prove a current regional copy.

Revisit shared identity or verification when a new consumer needs the same complete-read and
privacy contract. Also revisit when a real policy change exposes divergent implementations.
Keep distinct failure context and serialized compatibility in that review. This closeout adds
no open refactor task.

## Original review request

> Review shared exact-version identity and destination verification before extending the CVAT
> cloud copy module. The review notes repeated version/readback/privacy checks and separate
> identity fields. Keep serialized inventory compatibility and distinct error context if a
> shared owner improves maintenance.

## Validation and ownership

Owned changes are this record, the selected TODO row, and one changelog bullet. Runtime source,
tests, deployed settings, credentials, objects, versions, claims, and schedules are unchanged.
This recorded design decision requires no new tests or semantic diff review. The existing 15
focused contract tests pass. Repository lint passes as the final validation gate.

Immutable baseline, reviewed source hashes, and validation receipts are retained under
`/tmp/ihv-cloud-copy-review-closeout-20261010/`. Private evidence is published at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-cvat-cloud-copy-review/`. The
archive inventory binds every file to its byte length and SHA-256. All files pass verification
after publication.
