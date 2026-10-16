# ODM results across sets

Date: October 16, 2026. Review retained records before further July 3 repair work.

The user directed us to prioritize the wider processing results and skip the July 3 geometry
experiments. Preserve the current parameters, failed output, and release holds. No new
processing, source selection, catalog write, or deployment occurs in this review.

## What has passed

| Capture and modality              | Retained result                                                                                                                      | Settings comparison                                                                                                                                |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| February 8 Cc RGB                 | All 399 shots reconstructed. Complete native Cc coverage and seven visual windows passed. Published for visual use.                  | Current core quality options, plus an explicit perspective and fixed-camera trial. This is not an identical standard RGB run.                      |
| February 8 Cc spectral            | All 399 shots reconstructed. Complete native Cc coverage, seven row windows, and local band checks passed. Published for visual use. | Current spectral quality options in an isolated trial.                                                                                             |
| June 1 Big 1 spectral             | Native processing and COG completed. Shot retention was 560/561.                                                                     | High feature and cloud quality, camera calibration, and `skip_3dmodel: true` are recorded. Exact equality of every option is not established here. |
| June 1 Big 2 spectral             | Completed. Shot retention was 1,384/1,387.                                                                                           | High feature and cloud quality are recorded, but `skip_3dmodel: false` differs.                                                                    |
| June 8 and June 17 Big 2 spectral | Shot retention was 1,257/1,258 and 1,288/1,288.                                                                                      | Historical passing reconstruction screens. Full option equality and whole-product visual approval are not established here.                        |

The February RGB and spectral products share one physical capture. Count them as two modality
results, not two independent capture sets. Their Cc result does not qualify Cb. The same
selected photographs cover only 52.54% of Cb in RGB and 41.83% in spectral output. This is an
existing example where target coverage matters despite successful reconstruction.

The current production options specify high feature and point-cloud quality, DEFLATE, and
`skip-3dmodel`. Spectral processing adds camera radiometric calibration and automatic primary
band selection. The core options can produce useful products. These records do not establish a
majority visual pass rate under one identical configuration.

The first command comparison checks the hash-verified February RGB trial archive against the
actual successful July processor specification. Both use high feature and cloud quality, SIFT,
DEFLATE, and `skip-3dmodel`. Neither enables `fast-orthophoto` or `ignore-gsd`. February
explicitly adds `camera-lens perspective` and `use-fixed-camera-params`; July does not. Keep
those results in separate configuration groups. The
[configuration receipt](odm-cross-set-2026-10-16/evidence/options.json) retains the commands
and hashes. This comparison starts the broader task without another reconstruction of the
skipped case.

## Recent cases with holds

July 3 B-North RGB reconstructs all 354 shots and covers 99.9916% of its assigned boundary. Its
northeast texture defect remains. The source audit found complete capture families, and the
processor checked all selected source bytes. This rules out missing selected family files as
the recorded admission problem. It does not establish complete flight coverage, enough local
overlap, or every intended photograph's presence.

June 22 Big 2 spectral completes native processing but reconstructs only 83/94 positions. It
fails the 90% shot gate and covers 13.60% of the full assigned boundary. August 7 B-North
spectral fails the point-cloud extent guard. Neither case qualifies a general parameter change.

Incomplete spatial coverage remains a plausible source issue. It is not a proved cause of the
July 3 artifact. Retain that distinction without further single-case experiments now.

## Next priority

Compare actual options and outcomes across a representative group of eligible captures.
Separate processing failures, missing reconstruction shots, spatial coverage, and visible
defects. Check complementary same-day scans for each assigned boundary before calling a capture
incomplete. Preserve separate folders and never combine capture dates.

Prioritize sets that can already produce useful maps. July 3 repair is skipped at the user's
direction. Resume it only if the user requests it.

## Evidence and validation scope

This is a review of retained evidence, not a new live catalog or S3 census. Source records are
the [quality policy](../../../map/ODM_QUALITY.md),
[shot screen](ODM_SHOT_COMPLETENESS_GATE.md), [June options and timing](ODM_DELAY_REVIEW.md),
[February trials and visual publication](ORIENTATION_SOURCE_AUDIT.md),
[native qualification](ODM_NATIVE_QUALIFICATION_2026-10-14.md), and
[July 3 raster review](ODM_RGB_RASTER_REVIEW_2026-10-15.md).

Only task records change. Existing depth-test evidence stays intact. Markdown, links,
formatting, prose, whitespace, and repository lint cover this change. No runtime test, image
build, service restart, or new ODM Job is required.
