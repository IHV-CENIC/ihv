# Record-only RTK policy rollout plan

The candidate records RTK solution status and correction age without requiring approval for
those fields. Fixed, float, and unknown solutions can proceed when other quality checks pass.
Observed position conflicts, missing evidence, invalid counts, changed source hashes, and other
quality failures still hold publication. Absolute accuracy remains unverified. The shared
services still use their prior image.

## Built and checked candidate

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:6afae641ef3b2dbdce30465a1d2aa142c444ff820fec3c2a1ed887b8bbe24f64
```

The canonical native build and published-image import check pass. A packaged native probe
passes six RGB and spectral producer cases for fixed, float, and unknown RTK. It also passes
twelve bindings of current and older source reports. The probe checks exact source hashes,
recorded correction ages, preserved accuracy status, and observed-conflict holds. It makes no
source or catalog writes.

The candidate context matches all 553 executable runtime sources. Only
`ingestion/direct_odm_rtk_summary.py` and `ingestion/sorted_odm_rtk_gate.py` differ from the
shared runtime. The policy code reviews pass on both axes. The
[independent-capture record](odm-independent-profile-2026-10-16/README.md) covers actual source
trials and preserved evidence.

## Concrete change and availability

The proposed final change updates exactly three image references:

- The webserver container image.
- The daemon container image.
- The mounted Dagster run launcher image.

Both live Deployments use `Recreate` with one replica. The update requires a brief UI and
scheduling interruption, about one to three minutes per service. Standalone RGB and spectral
Jobs continue independently. No shared-service mutation has run for this candidate. This plan
still requires outage approval.

## Guarded sequence

1. Refresh exact object identities, complete specifications, source hashes, loaded launchers,
   and active-run checks.
2. Pause the daemon and wait for its Pods to stop.
3. Update the launcher ConfigMap with UID, resource-version, and exact prior-value tests.
4. Update the webserver image and verify readiness and its loaded launcher.
5. Update the paused daemon image and restore its one replica.

Both services then require native policy, image identity, mounted and loaded launcher,
application, and heartbeat checks. Claims, protected Jobs, prior runs, schedules, sensors,
source evidence, and held products require preservation checks. Fresh checks must include the
independent trial Jobs admitted after the first rollout snapshot. The shared approval and
metadata files were absent at the snapshot. No active Dagster run existed. The original
snapshot covers 60 claims, 737 Jobs, twenty recent runs, and five schedule or sensor states.
Namespace-wide Job retention is not claimed because unrelated Jobs have their own lifecycle.

## Rollback

The rollback restores the exact old launcher YAML and both prior service images. It restores
the daemon replica count to one. UID, complete-specification, exact prior-value, and fresh
ConfigMap resource-version checks protect the rollback. A concurrent change stops execution
instead of being overwritten. Eight API server dry runs verify the forward patches and complete
rollback round trips. Both independent preparation reviews pass. No production patch ran during
these checks.

## Validation status

The focused policy tests pass: seventy tests and one expected root-environment skip. All
eighteen standalone gate tests also pass in the isolated Dagster environment. The complete
repository gate remains in progress. Native build, import, policy probes, exact source
comparison, and all eight server dry runs pass.

The source audit includes 553 executable files and 535 AppleDouble metadata files. The uploaded
Dockerfile excludes eighteen other metadata files through file-specific COPY commands. The
initial audit included those excluded files. The corrected audit matches the uploaded archive,
exact COPY selections, and independent native summary hashes.

The first complete gate fails on an intermittent sensor notebook timeout. The unchanged focused
test passes. A second gate stops on concurrent sensor vendor prose before tests. The complete
gate now runs in the frozen `44e35d26` checkout. Runtime code and tests match the candidate
sources. Neither failure is reported as repaired.

The first local plan helper lacked the repository import path and stopped before producing
patches. The corrected invocation supplies `PYTHONPATH=.` and passes all dependent server dry
runs. The first build launch hit an automatic approval-review timeout. The permitted single
retry completed the build. Neither event changed a running service.

The evidence folder retains the guarded plan, patches, dry-run results, native policy receipt,
and exact reviews. The next step is to finish validation, obtain outage approval, then repeat
live guards before any patch.
