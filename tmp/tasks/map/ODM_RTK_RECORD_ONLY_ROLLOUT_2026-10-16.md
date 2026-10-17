# Record-only RTK policy rollout

The candidate records RTK solution status and correction age without requiring approval for
those fields. Fixed, float, and unknown solutions can proceed when other quality checks pass.
Observed position conflicts, missing evidence, invalid counts, changed source hashes, and other
quality failures still hold publication. Absolute accuracy remains unverified. Both shared
services and their mounted and loaded launchers now use the approved `6afae641` image.

The October 16 deployment passes native policy, source, application, heartbeat, and
preservation checks. Both services have one ready replica and zero restarts. The independent
RGB and spectral processors remain separate quality trials. This deployment does not qualify
their outputs or reopen the skipped July 3 repair.

## Built and checked candidate

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:6afae641ef3b2dbdce30465a1d2aa142c444ff820fec3c2a1ed887b8bbe24f64
```

The canonical native build and published-image import check pass. A packaged native probe
passes six RGB and spectral producer cases for fixed, float, and unknown RTK. It also passes
twelve bindings of current and older source reports. The probe checks exact source hashes,
recorded correction ages, preserved accuracy status, and observed-conflict holds. It makes no
source or catalog writes.

The initial source audit covers 553 Python files in four directories. The complete native image
audit now verifies 620 copied Python files and 621 after the unchanged startup step. It also
verifies 652 AppleDouble files and 36 other copied files. Only
`ingestion/direct_odm_rtk_summary.py` and `ingestion/sorted_odm_rtk_gate.py` differ from the
prior runtime. The policy code reviews pass on both axes. The
[independent-capture record](odm-independent-profile-2026-10-16/README.md) covers actual source
trials and preserved evidence.

## Concrete change and availability

The final change updates exactly three image references:

- The webserver container image.
- The daemon container image.
- The mounted Dagster run launcher image.

Both Deployments retain `Recreate` with one replica. The user approved the exact image and its
brief UI and scheduling interruption. The daemon stopped before the launcher and webserver
changed. The replacement webserver started at 21:44:50 UTC. The replacement daemon started at
21:46:02 UTC after the webserver's mounted and loaded launcher checks passed. Standalone RGB
and spectral Jobs retain their original identities and specifications.

## Guarded sequence

1. Fresh guards verified exact identities, specifications, source hashes, launchers, and zero
   active runs.
2. The daemon stopped and its owned Pods exited.
3. The launcher ConfigMap changed with UID, resource-version, and exact prior-value tests.
4. The webserver became ready and loaded the candidate launcher.
5. The daemon changed to the candidate image and returned to one ready replica.

Both services pass native policy, image identity, and mounted and loaded launcher checks. Each
runtime matches all 621 Python files, 652 AppleDouble files, and 36 other copied files. The
mounted workspace configuration remains unchanged. Each service passes six producer cases and
twelve current or legacy report bindings. Explicit observed conflicts still hold. These native
checks make zero source or catalog network writes.

The web application returns HTTP 200 for its root and server information routes. GraphQL loads
the expected repository without errors. All seven daemon heartbeats are newer than the new
daemon container start, less than sixty seconds old, and error-free. They share one daemon ID.

All sixty original claim UIDs and specifications remain unchanged. All 39 protected Job UIDs
and specifications remain unchanged, including the five independent trial Jobs. Both services
verify twenty unchanged prior run records and five unchanged schedule or sensor states. The
shared approval and metadata files remain absent. Historical held-product approvals and reasons
remain unchanged. Namespace-wide Job retention is not claimed because unrelated Jobs have their
own lifecycle.

The [execution result](odm-rtk-record-only-rollout-2026-10-16/evidence/execution/result.json)
links the authorization, applied responses, native checks, and final health evidence. Its
snapshot time bounds these health claims.

## Rollback

The prepared rollback restores the exact old launcher YAML and both prior service images. It
restores the daemon replica count to one. UID, complete-specification, exact prior-value, and
fresh ConfigMap resource-version checks protect the rollback. A concurrent change stops
execution instead of being overwritten. Eight API server dry runs verify the forward patches
and complete rollback round trips. Both independent preparation reviews pass. The successful
deployment did not require rollback.

## Validation status

The focused policy tests pass: seventy tests and one expected root-environment skip. All
eighteen standalone gate tests also pass in the isolated Dagster environment. The complete
repository gate passes on frozen `44e35d26` sources with normal socket access. The main suite
passes 5,303 tests with 38 skips. All 148 isolated Dagster tests pass. Native build, import,
policy probes, exact source comparison, and all eight server dry runs pass. The
[final validation receipt](odm-rtk-record-only-rollout-2026-10-16/evidence/final-validation.json)
binds the complete source inventory to that gate.

The complete audit binds every copied workspace file to the uploaded archive and exact
Dockerfile COPY selections. It preserves functional assets and fixtures. One Finder metadata
file differs from the old image. The existing mounted workspace ConfigMap is checked
separately. The first expanded probe includes an empty startup package file in its raw-image
expectation and fails. Its hashes match the corrected expectation exactly. The corrected native
probe checks the raw image and the unchanged startup touch separately, then completes
successfully.

The first complete gate fails on an intermittent sensor notebook timeout. The unchanged focused
test passes. A second gate stops on concurrent sensor vendor prose before tests. The complete
gate runs in the frozen `44e35d26` checkout. Runtime code and tests match the candidate
sources. The final gate passes without changing the notebook deadline or assertions. That
passing run does not close the intermittent notebook issue or claim a repair to concurrent
vendor prose.

The frozen run then stops after 3,348 passes on the TLS CLI's ten-second health deadline. A
sandbox control denies loopback binding, while the unchanged normal-access control passes in
6.46 seconds. The final full gate passes with normal socket access. The root TODO retains this
timing issue. Its cause remains unproved, and the deadline and assertions remain intact.

Both independent reviews of the frozen execution helpers pass. The exact V3 packet has SHA-256
`33d4a66fba742d01795198aff44efa28523ffb4137f98990a5c83df619df3782`. All thirteen reviewed
helpers retain their frozen hashes. The user's exact-image outage approval and successful final
validation receipt preceded every mutation. All deployment phases and postchecks exit
successfully.

The first local plan helper lacked the repository import path and stopped before producing
patches. The corrected invocation supplies `PYTHONPATH=.` and passes all dependent server dry
runs. The first build launch hit an automatic approval-review timeout. The permitted single
retry completed the build. Neither event changed a running service.

The evidence folder retains the guarded plan, patches, dry-run results, native checks, and
exact encoded reviews and execution helpers. The deployment subtask is complete. Final raster
quality qualification remains open in the independent-capture task. The notebook and TLS timing
issues remain separate root TODO items.
