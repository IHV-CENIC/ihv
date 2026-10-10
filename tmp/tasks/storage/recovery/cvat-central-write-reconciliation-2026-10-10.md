# Central CVAT uncertain-write reconciliation

The prior bounded Central copy ends after 25.819 seconds with `PutObject` code 302. It produces
no qualified receipt. Preserve its terminal result and all partial objects. This continuation
addresses the uncertain write without diagnosing the regional service or changing production
references.

## Publication owner

One private owner now handles object and receipt publication. Existing names require complete
exact-version byte reads, SHA-256, private ACLs, and anonymous live-key and exact-version
denial. The owner accepts only names fixed by the expected complete content hash. Source frames
still receive complete exact-version verification before their private temporary staging.

After an actual Central PUT error with HTTP status and code 302, the owner checks the same
content-addressed name. If a version exists, its full proof must pass before reuse. A corrupt,
public, unversioned, or wrong-version object fails without another write. A missing name
permits a conditional private PUT of the same verified body. Streams rewind before every PUT.

At most three application PUT calls and four metadata checks occur for one name. Delays total
0.75 seconds. The existing SDK request budget applies to each call. A hard ten-minute process
deadline bounds the complete copy. Other failures and other regions get no new application
retry. The publisher preserves objects and versions. It checks or publishes the receipt only
after every selected object qualifies. Reusing an existing matching receipt requires full
readback and privacy checks again.

## Validation and live gate

The focused suite passes 55 warning-strict tests. It covers lost committed object and receipt
responses, absent writes, complete body replay, retry exhaustion, a final committed third
write, wrong versions, corrupt or public data, anonymous access, other errors, other regions,
invalid publication paths, and verified receipt reuse. All prior SDK read tests still pass.

Aggregate lint, build, and tests pass: 5,085 main tests, eight existing skips, and 148 Dagster
tests. Explicit source Mypy and Ruff pass. Standards and Intent reviews clear the frozen slice
without blockers.

The single corrected copy starts at 19:14:23 UTC and exits 1 at 19:16:33 UTC. It stops after
130.078 seconds with `PutObject` code 302. No completion receipt exists. Independent readback
therefore does not run. Preserve partial objects and all prior versions. The hard ten-minute
process deadline stays intact. No unchanged retry, schedule change, or service investigation
follows this failure.

The retained selection contains 217 exact versions and 755,365,180 bytes. Its complete
inventory SHA-256 is `9967f789f56948a08aa531a1a14ddfaca090960109674209e8e5b94144c09cba`. The
independent verifier retains its hard five-minute process deadline for a future successful
copy. Resume Central only when a concrete usable transfer method or service change provides new
evidence. This correction qualifies uncertain-write behavior under injected controls. It does
not qualify Central completeness or diagnose its HTTP 302 cause.

Recurring coordinated capture and Central application restore remain separate gates. The saved
nine-task recovery point does not claim a current atomic application snapshot. The earlier East
copy and application restore remain preserved. Production controllers, routes, claims,
credentials, source versions, and schedules receive no changes.

Private evidence retains 52 files with complete byte and SHA-256 readback under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-cvat-central-write-reconciliation`.
Its inventory SHA-256 is `2ddbb2c2856ea064879e906e1ee56ff73bab02763da5e6ceb8d78063d787216c`.
