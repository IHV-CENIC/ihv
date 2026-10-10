# Operational Dagster instance selection

Date: 2026-10-10

## Result and scope

Both operational release helpers had named `map-dagster-instance-object-v1`. Fresh read-only
Deployment snapshots show that daemon and webserver instead mount
`map-dagster-instance-west-v2` at `/dagster-home/dagster.yaml`.

One shared selector now reads both active consumers and resolves their mounted ConfigMap. The
operator must supply its exact expected name. Missing or ambiguous mounts, remapped keys,
conflicting consumers, and a different name stop the helper before release work. The selected
ConfigMap must have its expected identity, UID, resource version, and `dagster.yaml` data.

Both callers retain their verified-image inputs and release order. The admission caller now
uses a JSON patch with UID, resource-version, and original-data tests. The alert caller also
retains those identity tests. Importing either module is inert. A check-only option reads the
selection without image artifacts, scale changes, patches, or local manifest writes. All
command and rollout waits are bounded at 60 seconds.

## Design and verification

The shared interface accepts the caller's existing read transport and expected name. It hides
mount and volume selection, pair agreement, identity checks, and complete configuration reads.
Transport and release policy stay with each caller. Removing the owner would duplicate these
checks in both helpers. The patch owner keeps selected identity and original data together.

All 30 selector and caller cases pass. Two related preflight cases pass in the configured
Dagster environment. Both native check-only commands select West v2. A native check with the
old expected name exits 2 before release work. These checks qualify instance selection. No
image or deployed configuration changed. Writer fencing and regional recovery keep their gates.

The configured `make lint build test` gate exits 0: 4,867 main tests and 148 Dagster tests
pass, with eight documented skips. Both review axes are clear. Standards review found 11
missing test contract docstrings. Each now has a specific contract. A normalized AST comparison
proves that this correction leaves executable bodies unchanged. All 30 focused cases and final
repository lint pass after the correction. The build and aggregate tests were not repeated for
docstring metadata alone.

The shared selection and patch policy removes meaningful duplication. Two short local option
parsers keep separate release workflows. Review found no need for a further shared parser. The
diagnostic guide scores 0.84 in flavored mode. Strict directives score 0.00.

## Corrected validation routes

An unused import failed the first Ruff check; its removal passes. The root environment lacked
Dagster, so related preflight tests ran in the configured map environment. The optional
coverage command failed because pytest-cov is absent; no coverage target or numeric coverage
claim applies. Focused behavior checks and the actual aggregate gate passed. The old-source
control first lacked PyYAML in system Python. It then ran in the repository environment with an
isolated fake transport that blocked every mutation. Both old helpers selected the stale name
in that control. Error receipts and their dispositions remain in the evidence bundle.

## Ownership and evidence

Owned files: the shared selector, both deploy helpers, diagnostic and test guides, the focused
test, TODO, changelog, and this record. The immutable baseline follows the completed offline
nightly-installation slice and excludes all concurrent CVAT work.

Scratch evidence: `/tmp/ihv-dagster-instance-selection-20261010/`. It contains the original
snapshots, design assessment, live Deployment observations, and test and review receipts.
Retained evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-dagster-instance-selection/`.
