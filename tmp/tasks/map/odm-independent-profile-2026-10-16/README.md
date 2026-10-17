# Independent RGB and spectral profile trials

Both private diagnostic Jobs have started after their native metadata reports passed review.
The current ODM parameters stay unchanged. July 3 repair stays skipped. The user directed that
all RTK solution status and correction age be recorded without an approval hold. Sets can
proceed when other quality checks pass. Absolute accuracy remains unverified. Observed position
conflicts still hold publication.

## Complete source selection

RGB selects all 561 JPEGs from June 1 Big 1, totaling 5,366,784,000 bytes. Spectral selects all
2,204 TIFFs from June 17 Big 1, totaling 22,232,682,496 bytes. Those spectral files form 551
complete four-band families. The two capture dates remain separate. Each same-day Big 1 source
folder has no companion scan. No selected native image was excluded. Isolated home or test
frames remain in both inputs.

All selected native headers pass bounded reads with exact ranges, ETags, lengths, and hashes.
Each read covers the first MiB. These header reads alone do not prove full-file integrity. All
561 RGB headers report fixed RTK. Spectral has 2,196 fixed headers and eight headers with flag
16, classified as unknown by the existing summary contract. RGB has 95 correction ages above
ten seconds, with a 64.4-second maximum. Spectral has 148 band-image correction ages above ten
seconds, with a 32-second maximum. These fields remain quality notes without requiring
source-position approval.

The initial planning check used 561 RGB centers and 549 spectral centers with the current
boundary owner. It predates the eight-file spectral correction and does not qualify all 551
families spatially. Only seven of twenty boundary samples lay inside each camera-center hull.
This result measures neither image footprints nor raster coverage. The retained June 1 Big 1
COG had full valid-pixel coverage in the separate reference check. Actual source overlap and
useful output remain subject to reconstruction and raster review.

## Metadata and source verification

Both native metadata preflights use two CPU, 16 GiB, and a one-day deadline. They use pinned
native ODM 3.6.2, private local inputs, and unique report paths on the existing scratch claim.
Their admitted Pod specifications match the server dry runs.

| Stage                           | Job                                                               | UID                                    |
| ------------------------------- | ----------------------------------------------------------------- | -------------------------------------- |
| RGB metadata                    | `map-odm-metadata-drone-rgb-image-20260601-big1-profile-1206ea91` | `1a7180e5-868d-41f5-8a3c-4f00387fe303` |
| First spectral metadata, failed | `map-odm-metadata-drone-multispectral-20260617-big1-pro-7b1d0426` | `a6510239-9ef3-4a56-8124-579895771bd6` |
| Corrected spectral metadata     | `map-odm-metadata-ms-big1-20260617-full-20261016`                 | `a103782c-443a-45d0-9a07-b4cbfe80f3ea` |

RGB and corrected spectral metadata completed. Two bounded reader Jobs retained their five
native reports through read-only scratch mounts. Counts, cache digests, RTK-summary digests,
and image names and sizes match the complete header inventories. Their native manifests record
561 and 2,204 full-file hashes respectively. Spectral metadata confirms 551 complete four-band
families, with no paired RGB or incomplete families. Both orientation reports have no unknown
pitch or non-nadir image. The readers did not independently hash image bytes. Each processor
verifies re-downloaded bytes against its native manifest.

The first spectral preflight failed in its download container with exit code 1 and no log
output. Its metadata container never started. The initial local audit regex omitted eight
plain-band TIFF names. The native transfer filter includes them, so the expected count of 2,196
was wrong. The failed Pod's actual downloaded count was not observed. Its exact failing shell
assertion remains unproved. The supplemental audit verifies all eight headers and corrects the
full selection to 2,204 files. The failed Job remains unchanged. The corrected metadata Job
uses its own report path. No source images or folders changed.

The first scratch guard received HTTP 403 through the daemon service account. No Job was
created by that check. The corrected guard reads the exact Bound claim through the existing
tenant-user connection. Source and Job checks stay in-cluster. No permissions changed. These
checks precede creation and do not provide atomic source fencing.

## Actual diagnostic admission

Both diagnostic admissions pass independent Standards and Intent reviews. Fresh source
inventories, claim identity, Job identities, private paths, and source concurrency checks pass
before creation. Their admitted Pod specifications match the server dry runs.

| Mode     | Job                            | UID                                    | Resources       |
| -------- | ------------------------------ | -------------------------------------- | --------------- |
| RGB      | `odm-profile-rgb-20261016`     | `747c6491-8b30-4b33-aa3f-64feac55ac40` | 16 CPU, 192 GiB |
| Spectral | `odm-profile-ms-full-20261016` | `c44a7ad3-27d7-48ed-b320-3719cbe6401b` | 32 CPU, 320 GiB |

The standard builders retain high feature quality, dense-cloud settings, calibration, GSD cap,
and other quality options. Each Job has a two-day deadline and a private 256-GiB local
workspace. Outputs remain under private diagnostic prefixes in
`IHV_UPLOAD/_dagster_artifacts/`. No canonical product or catalog write is part of these Jobs.
Process containers retain their standard Secret reference. Metadata containers have no AWS
Secret. No shared service, claim, RBAC, or scheduling policy changed during these admissions.
Native reconstruction, artifacts, row geometry, coverage, and band alignment still require
qualification.

Both Jobs now run native dense reconstruction with zero process restarts. Both actual process
commands, arguments, images, resources, mounts, and Secret references match their admitted
payloads. The only extra Pod environment entry is the cluster's `NVIDIA_VISIBLE_DEVICES=void`
value. Native startup logs verify high feature and cloud quality, the GSD cap, the 0.1-cm
request, and `skip-3dmodel`. RGB uses sixteen-way concurrency. Spectral uses thirty-two-way
concurrency and camera radiometric calibration. Native startup follows the mandatory
source-byte, cache, family, and orientation checks in each exact script. The initial comparison
rejected the extra environment entry. The corrected comparison allows only that exact added
entry. No Job specification changed.

The first later process-log read times out. A bounded retry reads at most 32 KiB per Job and
finds both in dense reconstruction. Native `options.json` is absent during processing. Readback
of the first 64 KiB of each retained startup log verifies the actual options instead. These
stage observations do not qualify final artifacts or raster quality.

Nine fixed sample centers cover the Big 1 boundary before either output finishes. Each has a
forty-metre context window and a ten-metre detail window. The
[sample plan](evidence/output-quality-sample-plan.json) binds the boundary geometry and fixes
the selection method. Missing or invalid areas stay in the comparison. Native whole-boundary
coverage requires a separate measurement. Dates and modalities remain distinct.

## Current RTK policy

The runtime change records fixed, float, unknown, and correction-age evidence without requiring
approval for those fields. New preflights set `position_review_required` to false. Registration
verifies older reports against their original manifest hashes, then applies the current policy.
It retains raw reports, counts, correction ages, and the source-manifest digest. Missing
reports, changed hashes, invalid counts, and observed position conflicts still hold
registration. Standalone registration reads an optional supplied review so an explicit conflict
cannot disappear. Source integrity, family, orientation, shot, extent, GPS-error, coverage, and
visual checks still apply. No absolute accuracy claim follows from source RTK status.

The original RGB report retains its legacy review flag and verified bytes. The corrected
spectral report uses the current record-only flag. Frozen earlier admission packets retain
historical RTK hold text. The supersession receipt records the new user direction. Both shared
services now run approved `6afae641`. Their mounted and loaded launchers match. Native policy,
complete runtime sources, web health, and all seven fresh daemon heartbeats pass. The rollout
preserves all sixty claims and 39 protected Jobs, including these independent trials. These
checks do not qualify the trial outputs. See the
[rollout record](../ODM_RTK_RECORD_ONLY_ROLLOUT_2026-10-16.md).

## Validation and preservation

The focused policy checks pass: seventy tests and one expected root-environment skip. All
eighteen standalone gate tests pass in the isolated Dagster environment. Both policy code
review axes and all three staged admission review pairs pass. All six metadata and diagnostic
specifications pass server dry runs. Their exact container shell blocks pass syntax and
ShellCheck validation. The new spectral test fixture first lacked family fields. Its corrected
form passes the real family gate.

The candidate build, published import check, native policy probe, and all eight rollout dry
runs pass. The first complete gate stops on an unrelated sensor notebook timeout after 4,297
passes and thirty skips. The exact unchanged notebook test passes in a focused control. Its
intermittent issue remains open in the root TODO. A second gate stops on concurrent sensor
vendor prose before tests. The frozen `44e35d26` checkout now runs the complete gate with
unchanged runtime code and tests. That run stops after 3,348 passes and twenty-five skips on
the TLS CLI's ten-second health deadline. A sandbox control denies loopback binding, which is a
different failure. The unchanged normal-access control passes with a 6.46-second test call. The
same full gate passes with normal socket access in the frozen checkout: 5,303 main tests pass
with 38 skips, and all 148 isolated Dagster tests pass. All 620 copied Python targets match the
uploaded build context and both the current and frozen source files. The root TODO retains both
timing issues. A passing rerun does not establish their repair. All 73 prior depth-test
evidence files and thirteen June comparison files retain their recorded hashes. Other writers
added sensor records and root TODO changes during this turn. Those files remain outside this
slice. The evidence folder retains inventories, header records, reports, admitted Jobs, guards,
and exact encoded review packets.

The earlier four-directory audit matches 553 Python sources and 535 AppleDouble metadata files.
Eighteen other metadata files in the archive are excluded by file-specific COPY commands. The
expanded audit covers every copied workspace file, including helpers and fixtures. It separates
620 copied Python files from the empty package file created by the unchanged service startup.
The started runtime has 621 Python files. Only the two RTK files differ from the old runtime.
Fixtures and other functional assets match. One Finder metadata file differs and is recorded.

The first expanded native probe fails because its raw-image expectation includes that startup
file. Its emitted hashes match the corrected raw-image expectation exactly. A corrected native
probe checks the raw image and the exact startup touch separately, then completes successfully.
The deployment guards and postchecks now cover every workspace file and the separately mounted
workspace ConfigMap.
