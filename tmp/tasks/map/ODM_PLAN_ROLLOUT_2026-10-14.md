# ODM saved-plan runtime rollout

The main Dagster runtime lacked the saved-plan path fix already present in the repository. Its
registration call passed the durable plan path as a string to the atomic JSON writer. The
writer requires a `Path`. The old-image control reproduced the failure in all three
position-review cases before catalog access.

## Release and runtime checks

The repository build publishes one packaged image for the webserver, daemon, and run launcher.
The release includes ten changed source files and three new modules relative to the old image.
The frozen source diff records those existing committed changes. Product source is not mounted
from a ConfigMap.

The isolated candidate check saved the plan through the real registration owner and retained
all three position-review holds. It also loaded and validated the Dagster definitions. The
check has no production credentials or storage mounts.

The rollout changes only the two Deployment image fields and the launcher's `job_image`. The
daemon pauses during the launcher update. UID and prior-value checks protect each patch.
Runtime readback verified both loaded and mounted launcher digests, both registration source
hashes, and all nine ODM policy modules. Application queries pass. All 60 original claims keep
their UIDs and specifications. The 20 sampled run records and all instigator states remain. The
approval manifest remains absent. No processor or new batch was admitted.

## Validation and review

The focused registration, batch lifecycle, and Job tests pass: 19 tests. The repository
aggregate passes 5,238 main Python tests and 148 Dagster tests. Eight main tests are skipped.
JavaScript, shell, formatting, lint, types, and frontend build checks pass. An initial focused
command named a nonexistent test file and ran zero tests. The corrected command uses the
discovered lifecycle and Job test files.

The Standards and Intent reviews found no release blockers. Standards raised two optional
smells in previously committed diagnostics: positional container mutation and repeated CLI
preflight handling. Neither shows a current contract failure. The shared patch helper already
owns the consequential identity checks. No extra interface or wrapper is added for this
release. Intent requires the native probe and preservation checks before closeout.

## Remaining qualification

This rollout does not complete ODM quality validation. No new RGB or multispectral processor is
admitted without a durable approval manifest. The existing raster, source-position,
public-metadata, and independent-checkpoint tasks remain open. No new raster or accuracy claim
is made.

## Release identity

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:4ba57f46634f6048c1c7fb63a1e984c242697cc4b58d24da148dbcaeba144caf
```

Build Job: `build-ihv-map-dagster-20261014-odm-plan-path-135454`. Import verifier:
`verify-map-dagster-t6wkt`. Native controls: `verify-odm-plan-old-20261014` and
`verify-odm-plan-new-20261014`.

The first 60-second webserver wait expired during startup. The unchanged replacement then
became ready with zero restarts. Its persisted-run and configured-repository query passed. No
second image or specification change was needed.

Both Deployments are ready with one replica and zero restarts. Their specifications differ only
by image. The instance data differs only by launcher image. UID checks pass. The full results
are in [odm-plan-rollout-2026-10-14.json](odm-plan-rollout-2026-10-14.json). Raw evidence
remains in `/tmp/ihv-odm-rollout-20261014/`.
