# ODM results across sets

Date: October 16, 2026. Compare completed reference captures while July 3 repair stays skipped.

The user directed us to prioritize the wider processing results and skip the July 3 geometry
experiments. Preserve the current parameters, failed output, and release holds. This review
reads saved reports and raster windows. It makes no new ODM reconstruction, source selection,
catalog write, or deployment.

## What has passed

| Capture and modality              | Retained result                                                                                                                      | Settings comparison                                                                                                           |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------- |
| February 8 Cc RGB                 | All 399 shots reconstructed. Complete native Cc coverage and seven visual windows passed. Published for visual use.                  | Current core quality options, plus an explicit perspective and fixed-camera trial. This is not an identical standard RGB run. |
| February 8 Cc spectral            | All 399 shots reconstructed. Complete native Cc coverage, seven row windows, and local band checks passed. Published for visual use. | Current spectral quality options in an isolated trial.                                                                        |
| June 1 Big 1 spectral             | Native processing and COG completed. Shot retention was 560/561.                                                                     | Fresh saved-option comparison differs from Big 2 only in `skip_3dmodel: true`.                                                |
| June 1 Big 2 spectral             | Completed. Shot retention was 1,384/1,387.                                                                                           | Matches the other two Big 2 captures across all 89 normalized saved options. Uses `skip_3dmodel: false`.                      |
| June 8 and June 17 Big 2 spectral | Shot retention was 1,257/1,258 and 1,288/1,288.                                                                                      | Fresh saved options match June 1 Big 2. Whole-product visual approval is not established here.                                |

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

## Fresh June reference comparison

Twelve complete S3 reads retrieve the actual options, statistics, and timing files for four
completed June captures. Each read checks length, ETag, version when present, full SHA-256, and
unchanged identity afterward. All four statistics match the retained September hashes. Both
June 1 option files also match their earlier full hashes. The
[source receipts](odm-cross-set-2026-10-16/evidence/june-reference-objects.json) retain every
returned byte.

Each options file contains 91 fields. Excluding only the job name and workspace path leaves 89
fields. All three Big 2 captures match exactly across those fields. June 1 Big 1 differs only
in `skip_3dmodel: true`, which matches the current policy. The Big 2 files retain `false`.
Shared fields include high feature and cloud quality, SIFT, camera radiometric calibration,
automatic primary band, normal GSD handling, and a 0.1 cm resolution request. This establishes
saved-option equality. It does not prove identical native image builds or source eligibility.
See the [full comparison](odm-cross-set-2026-10-16/evidence/june-option-comparison.json).

Fresh checks use version-addressed COG reads and current live PostGIS boundaries. The actual
deployed coverage function retains its 2,048-square grid and full-boundary denominator. Nine
fixed boundary locations per capture supply native 512-square Green and alpha windows. Site
selection uses boundary geometry, not valid output pixels. Each check has a 90-second deadline.
All four checks complete within that limit.

| Capture       |  Kept shots | Sampled boundary coverage | Native samples                                                      |
| ------------- | ----------: | ------------------------: | ------------------------------------------------------------------- |
| June 1 Big 1  |     560/561 |                 100.0000% | Nine valid windows; continuous rows in the sampled vineyard areas.  |
| June 1 Big 2  | 1,384/1,387 |                  99.9992% | Nine valid windows; continuous rows with visible canopy distortion. |
| June 8 Big 2  | 1,257/1,258 |                  99.9974% | Nine valid windows; continuous rows with visible canopy distortion. |
| June 17 Big 2 | 1,288/1,288 |                  99.9979% | Nine valid windows; continuous rows with visible canopy distortion. |

All four pass the existing shot, component, and GPS-error screens. All 36 windows have valid
alpha and finite Green values at every sampled boundary pixel. Valid alpha does not prove
correct texture geometry. Visual review finds stretched or folded texture around tall trees in
the Big 2 samples. The vineyard rows generally remain continuous. These observations do not
identify a common cause or qualify every row, band, or canopy surface.

The retained sheets show
[June 1 Big 1](odm-cross-set-2026-10-16/evidence/raster/june1_big1.png),
[June 1 Big 2](odm-cross-set-2026-10-16/evidence/raster/june1_big2.png),
[June 8 Big 2](odm-cross-set-2026-10-16/evidence/raster/june8_big2.png), and
[June 17 Big 2](odm-cross-set-2026-10-16/evidence/raster/june17_big2.png). Each sheet uses the
native Green pixels with a separate 2nd-to-98th-percentile contrast stretch per window. It does
not show RGB color or cross-band registration. Each receipt retains source versions, exact
window coordinates, raw-array hashes, and numerical measures.

These four captures were selected as completed reference outputs. They are not a random sample
of every attempted set. Their passing screens support keeping the core parameters. They do not
establish a majority visual pass rate or approve the current profile on new eligible inputs. No
new per-case repair is started.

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

The bounded completed-reference comparison is finished. Verify the unchanged current profile on
the next independent eligible RGB and multispectral captures. Check source eligibility, spatial
overlap, and complementary same-day scans before calling a capture incomplete. Preserve
separate folders and never combine capture dates. Assess useful vineyard detail and band
alignment without assuming that valid alpha proves correct texture.

Prioritize sets that can already produce useful maps. July 3 repair is skipped at the user's
direction. Resume it only if the user requests it.

## Evidence and validation scope

This review refreshes twelve saved files and four COGs. It uses current live boundaries but
does not make a complete catalog or S3 census. Source records are the
[quality policy](../../../map/ODM_QUALITY.md), [shot screen](ODM_SHOT_COMPLETENESS_GATE.md),
[June options and timing](ODM_DELAY_REVIEW.md),
[February trials and visual publication](ORIENTATION_SOURCE_AUDIT.md),
[native qualification](ODM_NATIVE_QUALIFICATION_2026-10-14.md), and
[July 3 raster review](ODM_RGB_RASTER_REVIEW_2026-10-15.md).

Only task records and evidence change. Incident tools remain outside the maintained tree.
Existing depth-test evidence stays intact. Markdown, links, formatting, prose, whitespace, and
repository lint cover the records. Read-only native checks cover the measurements. No
maintained runtime source changes, so no runtime test, build, restart, or ODM Job is required.

The first sandboxed Kubernetes read fails DNS authentication discovery. The same read succeeds
with normal host network access. No TLS or credential setting changes. Exact scripts and
validation results appear in the
[audit](odm-cross-set-2026-10-16/evidence/june-validation.json).
