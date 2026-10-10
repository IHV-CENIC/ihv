# Offline nightly payload installation check

Date: 2026-10-10

## Result and scope

The current test had replaced real installation with a shell command recorder. It used the
repository interpreter for copied CLI imports. That preserved package-copy checks but did not
satisfy the open task's real dependency installation and isolated import requirements.

Restore the real installer call and fresh virtual environment. Supply seven unmodified
universal wheels from a
[verified local source](../../../tests/fixtures/nightly-upload-wheels/README.md). The capture
matches each complete wheel against its PyPI release size and SHA-256. The fixture occupies
16,281,366 bytes and retains upstream license files. Production installer bytes and its boto3
requirement stay unchanged.

The test verifies fixture bytes before installation. A same-size changed-wheel case must fail
at that boundary. Real pip installs the complete dependency set without indexes or cache.
Inherited pip configuration and Python package paths are excluded. The install report must
identify exactly the local wheels, versions, and hashes. Pip checks dependency consistency.
Both CLI help checks use the installed interpreter outside the repository. Additional checks
prove boto3 belongs to the fresh environment and the CLI belongs to the copied payload.

## Validation

The first focused run passes both installation and changed-wheel checks in 3.23 seconds. The
final focused run passes all 22 installer tests in 5.01 seconds with warnings treated as
errors. Inherited pip indexes and find-links point at an unavailable localhost endpoint. The
test removes those settings and installs only from the verified local directory.

The original command recorder copies successfully but fails the restored installed-interpreter
CLI contract with exit one. The retained real install report identifies all seven local wheels.
The virtual environment configuration and import origins confirm isolation from host packages.

The authoritative lint, build, and test gate exits zero. It passes 4,837 main tests and 148
Dagster tests, with eight documented skips. The wheel guide scores 1.44, and strict refresh
directives score 0.00. Standards and Intent reviews report no blockers. Coverage and deployment
are not required because this slice changes tests and fixtures, with no runtime source change.
The historical DNS failure remains a transient test dependency failure without a production
cause claim.

## Ownership and evidence

Owned files: the installer test, seven wheels and their manifest and guide, tests README, TODO,
changelog, and this record. The immutable baseline preserves prior work and all active CVAT
changes. No staging or commit occurs.

Scratch evidence: `/tmp/ihv-nightly-offline-install-20261010/`. It includes the original
snapshots, upstream release metadata, install test results, and review and validation receipts.
Retained evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-nightly-offline-install/`.
