# July 3 B-North RGB raster review

The native RGB process, complete upload check, and COG conversion succeeded. Catalog
registration remains held at `source_position_review_required`. Nine native detail windows
reveal northeast texture stretching. The affected window is byte-identical in native ODM output
and the COG. The quality-focused policy is not qualified by this result.

## Actual output and gate results

The processor exited with code zero at `2026-10-15T09:25:06Z`. Its upload exited with code zero
at `09:37:30Z`. The full rclone check reports 2,261 matching files and zero differences. The
controller, processor, and COG Jobs all succeeded. Their identities are:

| Job                                                               | UID                                    |
| ----------------------------------------------------------------- | -------------------------------------- |
| `odm-quality-rgb-mount-retry-20261015`                            | `7dbd4f54-1676-4812-a9a7-db42af1cec61` |
| `map-odm-retry-drone-rgb-image-20260703-b-north-dji-202-6270707b` | `76e900c0-dcdb-4575-8835-cc3a11b7aa95` |
| `map-cog-drone-rgb-image-20260703-b-north-dji-202607031-a73563a9` | `66adc12f-c3aa-4116-88df-b95cf2c0bf45` |

All 354 shots reconstructed in one component. The filtered cloud passed its extent guard. The
public range-read, COG metadata, and sampled full-boundary gates pass. The sampled B-North
valid fraction is `0.9999250984157619`, or 99.9925%. The complete assigned boundary remains the
denominator. No crop or smaller boundary was substituted.

The exhaustive alpha scan reads all 1,913,912,628 native pixels through 117 windows. It finds
1,159,286,325 valid pixels within the full assigned B-North boundary. Valid pixel area covers
99.9916% of the complete 28,637.44-square-metre boundary. No entirely empty interior raster row
occurs. This stronger gap check still does not detect or approve the texture defect.

The public COG has 36,011 columns, 53,148 rows, and RGB plus alpha bands in EPSG:32610. Its
measured pixel spacing is about 4.97 mm. This matches the native GSD cap. It does not establish
1 mm detail or ground accuracy. No surveyed checkpoints are available.

The COG object has 4,520,513,955 bytes:

```text
ETag: f41377223a1658e624b5834b68f05c01-863
Version: O3LKUJrXvixSWa86py62kttkBDUJwNK
```

The COG is publicly readable. Its existence does not mean catalog registration or visual-use
approval passed. The held derived dataset remains absent from the live catalog.

## Native detail and source comparison

The overview shows continuous scene coverage and rows. Nine fixed native windows cover
northwest, north, northeast, west, center, east, southwest, south, and southeast locations.
Each window has 1,536 by 1,536 pixels and spans about 7.63 metres. Their exact locations and
hashes are in `windows.json`. Preview scaling affects only local review images.

The northeast window shows sharp texture seams and stretched patches. It starts at column
27,321 and row 16,239. Its bounds are 509252.9107 to 509260.5445 metres east and 4257189.3497
to 4257196.9836 metres north. The native TIFF and COG have identical grids. All 7,077,888 RGB
channel samples in this window are equal. Conversion did not introduce this observed defect.
This comparison does not identify the earlier native stage that caused it.

The native TIFF has 3,226,730,688 bytes:

```text
ETag: 8d3dafdc0c69eb828fd7de06d8e2d258-616
Version: V9BCVhbWHLScNYDBKMLDVRX7ZmFelc4
Window PNG SHA-256: 7dbcf8d5ba550403947e6df7294f01ba31cb9b2b1ebf99ff752f9f32612f1575
```

Four full source JPEG reads match the preflight file sizes and SHA-256 values. Three support
north, center, and south context views. The fourth is the closest camera GPS position to the
northeast window, about 5.85 metres away. Its filename is
`DJI_20260703115947_0057_D_point55.JPG`. The source preview has recognizable rows and ground
detail. Camera proximity does not prove exact source-to-raster correspondence.

The local SIFT comparison finds 23 ratio matches and 19 homography inliers. It does not meet
the preselected 20-inlier condition for a source-location overlay. No overlay or exact source
projection is claimed. This fit is not independent position control.

A reliable automated texture-defect verdict remains unavailable. The retained native window
provides a repeatable visual failure fixture. Establish a fast defect-sensitive comparison
before testing repair hypotheses. The later
[comparison record](rgb-texture-comparison-2026-10-15/README.md) fixes six diagnostic crops and
relates visible seams to steep native mesh faces. It does not approve a repair. No native
option, source image, point, or output pixel changed in this review. No repair or additional
full reconstruction was attempted.

## Source evidence and preservation

The published source summary binds to manifest SHA-256:

```text
4adfba29398f0925a24ba1759d96ccd4a2109bfa0c653feb80152ef3fcee7d51
```

The summary reports 338 fixed and 16 float solutions. Correction ages exceed ten seconds for
213 images and reach 204.8 seconds. These are source reports, not measured ground errors. The
exact published summary and manifest pass the canonical binding check. A fresh hold check still
returns `source_position_review_required`. No position review was added.

The controller's final journal contains 14 hash-verified objects. All three retry histories
remain. Fresh reads preserve all 1,774 source inventory entries, including exact sizes, ETags,
and modification times. Both prior catalog records and their related assets and products match
the retained baseline. No new derived record was registered. All 60 original claims and 14
original RGB ODM/COG Jobs retain their UIDs and specifications. Sixteen unrelated Jobs are
absent between namespace snapshots. Their deletion cause is not established. No review command
deleted a Job. Global Job preservation is not claimed.

## Validation and remaining work

`verify_gates.py` passes against the actual retained journal, published report bytes, catalog
readback, and exact native-to-COG window comparison. All raster reads use fixed object identity
checks. Four source JPEGs pass full-file SHA-256 checks. Visual inspection covers the overview,
nine native windows, and four source previews. The exhaustive native alpha check passes. The
source-match limitation is retained.

This slice changes task records only. Markdown, whitespace, prose, and owned-file preservation
checks cover those edits. Runtime code and the image candidate are unchanged. The existing full
gate passed 5,316 main tests and 148 Dagster tests, with eight expected main skips. No
additional full gate, coverage test, rebuild, or shared-service restart is needed for these
record changes. Semantic code review is unnecessary because this slice changes no runtime or
publication state.

The parent quality task remains open. Resolve the northeast native artifact before visual
release. Retain the source-position hold and require actual raster and public-metadata evidence
before registration. The later approved [shared rollout](ODM_IDENTITY_ROLLOUT_2026-10-15.md) is
complete. It preserves this product's registration hold.

Evidence root: `/tmp/ihv-odm-rgb-quality-20261015/`. The diagnostic scripts are local evidence,
not production processors. All source images, output, previous failures, and original claims
remain available.
