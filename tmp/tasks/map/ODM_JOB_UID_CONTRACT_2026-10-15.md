# ODM Job UID contract

The shared Kubernetes owner now keeps optional UIDs tied to observed Job identities. A changed
name or namespace archives the prior stage UID in `job_identity_history`. The audit retains the
recorded stage, name, namespace, and UID. It preserves unknown fields as unknown and retains
all earlier audit entries. Other stages remain unchanged.

A submission can create a new Job with the same name. It therefore archives the prior UID after
the creation call succeeds or returns an accepted conflict. A non-conflict API error leaves
execution state and the audit unchanged. A non-empty UID from the actual creation response
becomes the current stage UID. Both mapping and Kubernetes object responses work. Missing,
empty, malformed, and conflict-response UIDs remain unknown. Rendered manifest UIDs do not
supply evidence about the created object.

Adopting an already-running or successful cached Job uses the existing identity projection. An
unchanged name and namespace preserve its optional UID. The existing canonical namespace
fallback still applies when a legacy execution omits its namespace. A different name or
namespace retires the prior observation before recording the replacement.

Metadata recovery now records its successful replacement preflight through the same owner. This
removes a direct metadata-name assignment that could retain a failed preflight's UID. Later
processor retries preserve the unchanged successful metadata cache and UID. Original source
fields, approval fields, retry history, failed Jobs, and quality holds remain.

## Design and evidence

The existing public function signatures and typed name/namespace identity remain unchanged. The
new persisted audit belongs to the shared Kubernetes owner. Removing that owner would spread
UID handling across five stage writers and both retry paths. One private archival helper keeps
the implementation local without adding a caller-facing option or adapter. These UID fields are
observations. They do not add UID-fenced Kubernetes reads or mutations.

The regression first fails on the original owner because a replacement name retains the old
UID. The fixed warning-strict focused run passes 80 checks, including 31 new UID cases. It
covers all five stages, namespace changes, legacy cached identity, same-name recreation, API
response forms, conflict handling, failed submission preservation, and both retry paths. The
tests use the real public retry owner and rendered native processor builders.

Evidence root: `/tmp/ihv-odm-uid-contract-1792050259490131000/`. The immutable baseline
includes all earlier dirty files, the original shared owner, and the original HEAD. The slice
changes only the shared owner, metadata retry assignment, one regression module, and task
records. No staged files or commits are part of this work.

The full repository gate passes 5,304 main tests and 148 Dagster tests. Eight main tests have
expected skips. Formatting, lint, type checks, JavaScript, shell checks, and the frontend build
pass. The new branches are covered by 31 UID cases within the 80-check focused run. The
repository has no dedicated coverage target for this slice.

The canonical build and import verifier pass. The immutable operator image is:

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:09cb0403586bdca0d4c5d319651ffe8003d7b562e4ccb2b1248e8ce1e5cb6ea9
```

Build Job: `build-ihv-map-dagster-20261015-odm-uid-contract-005203`. Import verifier:
`verify-map-dagster-q6xfq`. The packaged behavior probe is `odm-job-uid-native-probe-20261015`,
UID `57f0bcb4-95e6-4373-9653-8d9675aa7852`. It completed at `2026-10-15T08:13:15Z`. Its
token-free container verifies both packaged source hashes and the retained failed input. It
preserves source and approval fields, cache UID and token, and all earlier retry history. The
synthetic adapter makes no real Job mutations. Its synthetic response UID is labeled as probe
data and does not claim a new processor identity.

The outer checkout adapter creates that bounded probe through the authenticated tenant
`kubectl` transport. The actual creation-response UID matches an independent API read. The
prior probe identity remains in the durable audit. This verifies the real JSON-response path
without submitting a processor or changing a catalog record.

The local Python SDK attempt stopped before creation with `Missing Authority Key Identifier`.
Python is 3.14.8 and OpenSSL is 4.0.3. Both SDK and `kubectl` verification remain enabled. The
failed local SDK transport is a separate TODO. The image's native SDK read passes against the
existing probe Job. No trust setting or installed package changed.

The RGB controller and processor retain their original images and identities. The later
approved [shared rollout](ODM_IDENTITY_ROLLOUT_2026-10-15.md) deploys this owner in image
`c97901dd` and passes native contract checks in both services. This slice adds no UID-fenced
reads or mutations. Both independent reviews pass with no blockers. The reviewed patch SHA-256
is `9c7de5b7f678c9d69102e4514d9a45d0442423f419d2f0ec8d1663d5422dd3be`.

Native SDK probe: `odm-job-uid-sdk-read-probe-20261015`, UID
`b18b5d63-3099-4be3-9bea-4db28d77107a`. It completed at `2026-10-15T08:28:10Z`. It uses the
standard Dagster tenant service account only to read the existing namespace probe. TLS
verification passes. The real response is a Kubernetes `V1Job`, and its UID matches the outer
API proof. A read-only response adapter verifies extraction from that observed object. That
adapter simulates a creation response and makes no real Job mutations. This qualifies the
intended in-cluster SDK read without claiming a repair to the local Mac certificate path.
