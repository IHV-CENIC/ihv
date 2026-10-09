# Orientation screen for failed and active ODM sources

On September 24, 2026, the live September approval contained 62 candidates: 50 completed, 11
failed, and one active processor retry. Nine entries had failed processors or an active
processor and lacked the new versioned orientation preflight. This read-only screen covers
those nine entries. The three existing oblique holds remain separate.

The scan listed each approved source prefix and selected root RGB JPG files by the M3M native
naming rule. It read the first 65,536 bytes of each JPG. An S3 `IfMatch` guard required the
listed ETag for each read. ExifTool read DJI `GimbalPitchDegree` and camera model. DJI pitch
near −90° is nadir. A difference over 10° from −90° fails this RGB header screen. The final
admission rule checks ODM-parsed pitch for every selected image.

All 4,555 selected RGB headers had numeric pitch and an M3M model. For each entry, the RGB
count times five matched the approved native image count. This screen checks RGB orientation
and family counts. A new ODM metadata preflight must still verify every selected image, the
parser cache, and source bytes before a processor retry.

| Approved source                         | RGB headers | Over 10° from nadir | Result                                                           |
| --------------------------------------- | ----------: | ------------------: | ---------------------------------------------------------------- |
| May 27 Big 2 group                      |       1,126 |                 178 | Hold the combined input. Oblique source: `DJI_202605271323_002`. |
| February 8 Cb `DJI_202602081207_002`    |         513 |                 513 | Hold the whole set.                                              |
| February 8 Cb+Cc `DJI_202602081241_003` |         697 |                 298 | Mixed view. The processor was active at this check.              |
| February 8 P `DJI_202602081513_001`     |         303 |                 302 | Hold the whole set.                                              |
| July 24 Ca–Cc `DJI_202607241118_012`    |         480 |                   0 | RGB screen passes. All-image preflight passed below.             |
| July 24 F `DJI_202607241154_013`        |         194 |                   0 | RGB screen passes. All-image preflight passed below.             |
| August 7 B-North `DJI_202608071204_002` |         308 |                   0 | RGB screen passes. All-image preflight passed below.             |
| August 7 P+Q `DJI_202608071222_003`     |         348 |                 123 | Hold the whole set.                                              |
| May 25 Big 1 `DJI_202605251238_002`     |         586 |                   0 | RGB screen passes. All-image preflight passed below.             |

The February 8 Cb set has pitch −65.0° to −64.9°. The active Cb+Cc set has 399 nadir images,
211 near −65°, and 87 near −45°. February 8 P has one nadir image and 302 near −65°. May 27 Big
2 reaches −17°, and August 7 P+Q reaches −70.7°. This audit submitted no processor retry. The
February 8 Job had one active Pod at 18:26 UTC while a checkpoint decision remained pending.
Its upload stage can publish a successful run automatically.

## July 24 F all-image preflight

The September 24 token-specific node-local metadata Job
`map-odm-metadata-drone-multispectral-20260724-f-dji-20-7013d164` completed. It parsed all 970
selected images. Its source-byte record contains 970 SHA-256 entries and names the exact
`images.json` SHA-256 `3aa40efef81bc36bc04d4a791b280dad45ef3cd6b5ec4d1121758d1d0bded697`. The
versioned orientation review reports 970 photos, zero unknown pitches, and zero non-nadir
pitches under the 10° nadir limit. The review file SHA-256 is
`fb9f6f5d1f01b1f4cd1a11fe30e187f3c130d6ec958da3dddb7f459e16b4ce0b`.

This passes orientation and source-byte preflight for token `orientation-audit-20260924-v1`. It
does not resolve July 24 F's texturing failure or approve publication. The failed processor
entry and approval manifest remain unchanged. The cache and review remain on
`map-direct-odm-scratch`; `tmp/orientation-20260924/july24-f-preflight-readback.json` records
the readback.

## August 7 B-North all-image preflight

The September 24 node-local metadata Job
`map-odm-metadata-drone-multispectral-20260807-b-north--91b29594` completed. It parsed all
1,540 selected images. Its source-byte record has 1,540 SHA-256 entries and names the exact
`images.json` SHA-256 `92fccf630bb452bb30bf2caba5c94899cc5feecba39e52d660bd310b898ad019`. The
versioned orientation review reports 1,540 photos, zero unknown pitches, and zero non-nadir
pitches under the 10° nadir limit. The review file SHA-256 is
`a8b6dfd27f5c8f4e504051b7eac02ee2bf8260d783b7b6c6d9a1b83009da71e0`.

This passes orientation and source-byte preflight for token
`orientation-audit-20260924-bnorth-v1`. It does not repair the earlier processor failure or
approve publication. The failed entry and approval manifest remain unchanged. The cache and
review remain on `map-direct-odm-scratch`;
`tmp/orientation-20260924/aug7-bnorth-preflight-readback.json` records the readback.

## July 24 Ca–Cc all-image preflight

The September 24 node-local metadata Job
`map-odm-metadata-drone-multispectral-20260724-dji-2026-07a3ff6b` completed. It parsed all
2,400 selected images. Its source-byte record has 2,400 SHA-256 entries and names the exact
`images.json` SHA-256 `840d1c388706afdb3234638cb7e45725a882c4041ea5c188712cfd839d1c3801`. The
versioned orientation review reports 2,400 photos, zero unknown pitches, and zero non-nadir
pitches under the 10° nadir limit. The review file SHA-256 is
`00cc424e77d6b2bc066eb309591676547ec5cb9d926794dd235925d80a32add6`.

This passes orientation and source-byte preflight for token
`orientation-audit-20260924-cacc-v1`. It does not repair the earlier processor failure or
approve publication. The failed entry and approval manifest remain unchanged. The cache and
review remain on `map-direct-odm-scratch`;
`tmp/orientation-20260924/july24-cacc-preflight-readback.json` records the readback. May 25 Big
1 was the remaining nadir-screened failed entry. Its preflight passed below.

## May 25 Big 1 all-image preflight

The first metadata Job was evicted during source download after kubelet connectivity failed.
The replacement Job excluded that node and completed on `ren-gp-argo-01.madren.org` on
September 24. Job `map-odm-metadata-drone-multispectral-20260525-dji-2026-72df1b4e` parsed all
2,930 selected images. Its source-byte record has 2,930 SHA-256 entries and names the exact
`images.json` SHA-256 `763dee4fd188ce6bdd0ab91bccd0d2bcf781ef26ffdc386a3a636617415d8a67`. The
versioned orientation review reports 2,930 photos, zero unknown pitches, and zero non-nadir
pitches under the 10° nadir limit. The review file SHA-256 is
`4eeffdf0cc6084a0cee161e7f258ffad13f7c44a01d1fb1960438d3daba1e28e`.

This passes orientation and source-byte preflight for token
`orientation-audit-20260924-big1-v2`. It does not repair the earlier processor failure or
approve publication. The failed entry and approval manifest remain unchanged. The cache and
review remain on `map-direct-odm-scratch`;
`tmp/orientation-20260924/may25-big1-preflight-readback.json` records the readback.

## February 8 Cb+Cc processor outcome

The active Job `map-odm-retry-drone-multispectral-20260208-dji-2026020-0f4912d3` failed at
18:27 UTC on September 24. Kubernetes reports that its 512 GiB processor was `OOMKilled` with
exit code 137 during texturing. The last retained stdout lines were loading textured model
materials. Its uploader stayed in `PodInitializing`, so this attempt uploaded neither a
checkpoint nor a product. The live approval records this candidate as `failed` with reason
`local_odm_job_failed` and keeps its eight retry-history entries.

The 656 GiB workspace guard had passed on the audited node, and the run reached texturing
without another disk eviction. The actual peak disk need and memory need remain unknown. The
298 oblique RGB headers independently make this combined source ineligible for another ODM
processor retry. Keep its native source and failed Job evidence. Any separate nadir-only
proposal needs its own source and optical review before admission.

Evidence: `tmp/orientation-20260924/feb8-failed-job-20260924.json`,
`tmp/orientation-20260924/feb8-failed-pod-20260924.json`, and
`tmp/orientation-20260924/feb8-approval-readback-20260924.json`.

Evidence: `tmp/orientation-20260924/processor-source-header-audit.ndjson` has each selected
key, size, ETag, last-modified time, header hash, model, and pitch, plus an inventory hash for
each entry. Its SHA-256 is `5d6b1cfa46d99606eb693fef3fcab6c3eea87cdf9e7a8f84e7c020712fdf6712`.
The scan read the approval at
`ortho-completion-controller-v23-20260923-ltjbf:/work/ortho-completion-20260918/approval.json`.
`tmp/orientation-20260924/feb8-active-job-20260924.json` records the live Job status. Recheck
object identities before any future processor attempt.

## February 8 mixed-view source decision

The September 26 S3 inventory has 3,489 root objects and 35,187,619,491 bytes under
`IHV/SORTED/BLOCKS/Cb+Cc/2026-02-08/m3m/DJI_202602081241_003/`. It contains 697 complete
five-band M3M still-image families and four matching PPK and timestamp sidecars. Family numbers
run from `0001` through `0697` without a gap. No video, nested set, wrong-date media, or
unmatched media file appears in the source prefix. All 697 current RGB keys, sizes, and ETags
match the September 24 header audit. The current inventory SHA-256 is
`6f5acaff4f2b4f591dc701944bb7499448b929116a6130ba367688e8bb691e52`.

The camera pitch and capture order divide this single set into three blocks:

| Family numbers | RGB count | Pitch             | Source decision                         |
| -------------- | --------: | ----------------- | --------------------------------------- |
| `0001`–`0297`  |       297 | Near −65° or −45° | Oblique stills; exclude from nadir ODM. |
| `0298`–`0696`  |       399 | −90.0° or −89.9°  | Candidate nadir-only mosaic input.      |
| `0697`         |         1 | Near −65° or −45° | Oblique still; exclude from nadir ODM.  |

All five bands have the same family number and point label in each family. The 697-line
`Timestamp.MRK` sidecar also runs from 1 through 697. The nadir block spans 12:56:24 through
13:10:55 in the RGB filenames. Its exact selection contains 1,995 native objects and
20,148,658,176 bytes. The selection manifest records each key, size, and ETag. It does not
reclassify or move the oblique stills.

Eight sampled RGB frames cover the beginning, mode boundary, middle, and end of the set. They
show vineyard rows in both modes, a house at oblique frame `0297`, a near-nadir vineyard view
at `0298` and `0696`, and a building at oblique frame `0697`. This visual screen supports the
pitch split. It does not measure full nadir overlap or prove that an orthomosaic will pass
geometry and coverage checks. The continuous family and MRK numbering gives no evidence of a
foreign capture in this folder.

Keep the failed combined processor and its approval on hold. A separate nadir-only attempt must
recheck the exact source identities, parse all selected images, review optical overlap, and
pass the current ODM quality and publication gates. Do not reuse the failed combined processor
as proof for the selected 399 families.

The
[review archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-mixed-view-review-20260926/evidence.tgz)
contains the current S3 listing, prior RGB header rows, timestamp sidecar, exact selection
manifest, review summary, audit script, and inspected contact sheet. Its readback SHA-256 is
`33d4a0552ec0414dbdfead2ac86cb7e7f23dc03694db40d90cf841f515e7bbb9`.

## February 8 separate trial admission

The selected 399 five-band families must enter ODM as two distinct inputs. The RGB trial uses
399 D-camera JPGs totalling 4,049,129,472 bytes. The spectral trial uses 1,596 TIFFs totalling
16,099,528,704 bytes. The deployed multispectral metadata gate holds an input that includes
paired RGB images. Both trials use positive file lists from the exact selection manifest. They
leave all 3,489 source objects in place and write only to separate `odm-trials` or
`odm-checkpoints` paths. The combined approval and failed processor stay on hold.

On September 26, an ETag-guarded read checked the first 65,536 bytes of all 1,995 selected
images. Every image reported M3M, a capture UUID, and pitch −90.0° or −89.9°. Each five-band
family had one capture UUID across its members. No selected header lacked pitch or exceeded the
10° nadir limit. This header screen does not replace ODM's all-image metadata preflight.

The RGB relative-altitude tags range from 9.985 m to 35.099 m. Frames `0458`–`0542` include a
lower flight segment. A flat-ground footprint estimate used the MRK centers, relative altitude,
calibrated focal length, and camera yaw. Under two plausible yaw-axis conventions, the RGB
median best-neighbor overlap was 78.5%–78.8%, with four frames below 60%. The Green-band median
was 76.2%–76.8%, with 10–16 frames below 60%. Terrain height and the yaw convention limit this
estimate. It is not a measure of feature registration or raster coverage.

A separate 1 m grid screen used the current Cb and Cc polygons, the MRK camera centers, the
image altitude and focal length, and two yaw conventions. The Cb and Cc polygon hashes matched
the live PostGIS geometries. Six selected camera centers fell inside Cb, 392 inside Cc, and one
outside both. Estimated RGB footprints covered 49.2%–51.4% of Cb and 100% of Cc. Green
footprints covered 40.1%–42.5% of Cb and at least 99.99% of Cc. This is a flat-ground source
estimate. It does not measure valid orthophoto pixels or pass the 99% COG boundary gate. The
[source boundary screen](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/source-boundary-screen.tgz)
contains its inputs, script, and result. Its S3 readback SHA-256 is
`e6802628880bea8448ef4ce6448a3764d0becfbfd2ba211e6861e02dc5a08355`.

An optical check targeted the low segment and sampled the start, middle, and end. SIFT with a
mutual ratio test and RANSAC found at least 255 inliers in each of 33 checked RGB pairs and at
least 219 inliers in each of 33 checked Green pairs. The inlier hull covered at least 50.0% of
each checked RGB frame and 34.9% of each checked Green frame. These pairs include the estimated
weakest frames. This sample supports an isolated trial, but it does not prove full-set overlap
or acceptable output geometry.

The
[admission evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/evidence.tgz)
contains all 1,995 header rows, the footprint calculation, optical match report, sample images,
scripts, and contact sheet. S3 readback SHA-256 is
`0c8caf06296617d1bdc5b924179fbec6c5403ad0e015f69a3362a9af10602fa2`. The
[Job specifications](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/job-specs.tgz)
passed shell syntax and Kubernetes server checks. Their readback SHA-256 is
`809401cf60d5d20a9f35f14d32e85bafd1bbc362ac5d1c01096e2ce17b78a60f`.

The RGB metadata Job completed on September 26. Its source-copy check matched all 399 files,
and ODM parsed 399 photos with no unknown or non-nadir pitch. Its saved cache and review passed
the readback Job. The
[RGB metadata archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/metadata-rgb.tgz)
has SHA-256 `4bdbcd7e36a2258138b8fa9b0d01537477176479ff7afa407ee7654b9db47322`. The spectral
metadata Job checked 1,596 matching source files. ODM parsed 399 complete four-band families
with no paired RGB, unexpected files, or pitch failures. Its
[spectral metadata archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/metadata-spectral.tgz)
passed readback with SHA-256
`6796a94466c9dab78565fc4b354bd42f9e13a3fcc26ab0d0edd8376283b06831`.

The first RGB processor Job `map-odm-feb8-cbcc-nadir-rgb-trial-20260926` stopped after its
download checked 399 matching files. Its transfer image lacked Python, which the local Job
builder had placed in that stage for metadata verification. ODM did not run. The builder now
copies and verifies the cached metadata in the ODM process container. The corrected RGB Job
`map-odm-feb8-cbcc-nadir-rgb-trial-v2-20260926` passed the source verification and started ODM
feature extraction. The spectral Job `map-odm-feb8-cbcc-nadir-spectral-trial-20260926` was
submitted after its metadata readback. Its stored scripts and resources matched the reviewed
manifest while suspended. Its download checked 1,596 matching files, and it passed metadata
verification before ODM started. The
[corrected Job specifications](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/job-specs-v2.tgz)
include the first RGB failure log and have readback SHA-256
`be6957a0a185b39055ad224dab9b0b825e00e668755b55710c11836761fc7af8`. The spectral result remains
pending. No February 8 nadir trial has passed geometry, valid-pixel, or publication checks.

Both isolated OpenSfM runs retained all 399 shots in one component. The RGB run reported a
negative GSD warning. A repeatable sparse-geometry check found 43 of 399 RGB cameras above
their nine nearest reconstructed points in XY, with a median camera-minus-point height of
−23.45 m. All 399 Green cameras were above nearby points, with a +26.02 m median. Increasing
the RGB neighborhood to 30 or 100 points did not remove the sign failure. The RGB Brown camera
focal parameter moved from 0.667 to 8.961 in normalized image units; the source JPG reports
3,725.15 pixels, or 0.706 of its 5,280-pixel width. The Green focal parameter moved from 0.806
to 0.740. This evidence rejects the RGB sparse geometry despite its full shot count and 2.53 m
average camera-to-GPS error. The calibration cause and a corrected RGB trial remain open. The
[sparse-geometry evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/sparse-geometry-evidence.tgz)
includes the check scripts and both reports. Its S3 readback SHA-256 is
`4f881e0c6789e9dc4f7e8111a7626b55f70b9b98beff94d9567a8b4fcc85ac98`.

The invalid RGB Job stopped during OpenMVS dense processing on September 27. Its uploader
copied the failed workspace to the isolated `odm-checkpoints` prefix and completed its S3
download check before returning the recorded process failure. The public S3 readback of
`operator_quality_hold.json` identifies the geometry failure and the replacement Job;
`local-process.exit` reads `1`. The separate perspective-camera Job
`map-odm-feb8-cbcc-nadir-rgb-perspective-20260926` started on the same 399 verified JPGs. The
[perspective Job review](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/rgb-perspective-review.tgz)
has S3 readback SHA-256 `1dfb21a8b2485c3e1baa8243393b0b5304af76688e75c2b74569ca5497d5e212`.

That Job exposed a metadata-cache override: ODM accepted `--camera-lens perspective`, but its
preflight `images.json` still named Brown for all 399 photos. OpenSfM consequently initialized
a Brown camera. The operator stopped the redundant reconstruction before dense processing; its
S3 checkpoint passed download comparison for 1,616 files. The corrected Job
`map-odm-feb8-cbcc-nadir-rgb-perspective-v2-20260926` preserves the verified preflight cache,
lets ODM reparse the same JPGs with the perspective setting, and checks that only the camera
projection changed. Its new cache names the same 399 photos and OpenSfM initialized a
perspective camera. OpenSfM reconstructed all 399 shots, but ODM warned of a negative GSD. The
optimized focal value reached 8.722 in normalized image units, compared with 0.706 from the
source JPG. Only 67 of 399 cameras were above their nine nearest reconstructed points in XY.
The median camera-minus-point height was −1.88 m. The sparse gate blocked both the focal fit
and inverted geometry before dense processing. The failed Job archived its isolated checkpoint.
Its S3 download check matched 1,638 files. A public readback of
[`sparse_geometry_review.json`](https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/BLOCKS/Cb%2BCc/2026-02-08/m3m/DJI_202602081241_003/derivatives/odm-checkpoints/map-odm-feb8-cbcc-nadir-rgb-perspective-v2-20260926/sparse_geometry_review.json)
matched SHA-256 `92ea0fc5f74acfc80f283fdd64bdc20d0e617f65d146b08ad347de367b0862e7`.

The next isolated Job, `map-odm-feb8-cbcc-nadir-rgb-fixed-perspective-20260927`, uses the same
399 verified JPGs and perspective metadata. It adds ODM's `--use-fixed-camera-params` flag to
hold the initial camera parameters during bundle adjustment. Its sparse gate must pass the
shot, focal, and camera-height checks before dense processing can start. The live OpenSfM
config reads `optimize_camera_parameters: no` and `camera_projection_type: PERSPECTIVE`. The
trial reconstructed all 399 shots in one component with 766,044 sparse points. The optimized
focal value stayed at 0.667, and all 399 cameras were above the median height of their nine
nearest reconstructed points in XY. Their median height difference was +28.12 m. The sparse
gate passed before the Job started OpenMVS dense processing. Its 0.80-pixel mean reprojection
error and 0.305 m average GPS error do not prove pixel quality or absolute accuracy. The
[camera-trial evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/rgb-camera-trials-evidence-20260927.tgz)
contains both Job specifications and the blocked sparse report. Its S3 byte readback matched
SHA-256 `604bb33f380f8451c374a3296dd869846f24c4442e880d9ccba881ff6376aecf`. The
[passing sparse evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/rgb-fixed-sparse-pass-evidence-20260927.tgz)
includes the fixed Job specification, source-byte manifest, OpenSfM config and stats, and the
gate report. Its S3 byte readback matched SHA-256
`e3f93ccf9fa4358be9c317759c2922c3256e277c184db5bff7c3ac015cf8ff21`.

The fixed-camera trial passed its filtered-cloud extent guard before meshing. The cloud spans
256.62 by 380.52 by 35.04 m for 399 source images. Its horizontal limit was 3,404.78 m, and its
vertical limit was 500 m. ODM then finished meshing, texturing, georeferencing, and the
orthophoto. The local RGB orthophoto is 35,187 by 52,509 pixels with red, green, blue, and
alpha bands at about 0.717 cm per pixel. Its byte size is 1,332,564,340. The processor exited
with code zero. Its isolated S3 upload passed full download comparison across 2,100 files. The
boundary and publication results follow below.

The spectral Job kept all 399 Green shots in one component. Its filtered cloud spans about 246
by 372 by 39 m and passed the isolated pre-mesh extent guard. This guard only rejects gross
cloud bounds. The Job finished and its S3 download comparison matched 3,338 uploaded files.

The live catalog now has one record for the physical Cb+Cc source,
`m3m-capture-dji-202602081241-003`, at its exact S3 path. A fresh listing confirmed 3,489
objects and 35,187,619,491 bytes before registration. The record uses `needs_review` and has no
block alias. The live STAC API returned it with HTTP 200. The
[registration payload](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/physical-source-record.json)
has S3 readback SHA-256 `28069b905f31b5749ee9dc668539018f8d99c646113f021bda77140b83b48051`. The
physical source remains on `needs_review` after both separate Cc product publications.

## February 8 Cc spectral publication

The full spectral orthophoto has 89,173,212 valid native pixels inside Cc out of 89,173,212 Cc
pixels. All 28,408 Cc rows have valid pixels, and all four spectral bands have finite, nonzero
values at those pixels. The same raster covers only 47,800,243 of 114,285,112 Cb pixels, or
41.83% of Cb. It has 2,547 Cb rows with no valid pixels. This selection cannot support a Cb or
combined Cb+Cc product.

Seven 512-pixel Cc windows show continuous vine rows. Red and red-edge match Green at zero
integer-pixel shift in all seven windows. NIR differs by one pixel in three windows, without a
consistent direction. The raw orthophoto and review COG have identical values in all five bands
in those windows. The Cc clip retains the same 1,835,008 valid native pixels across the seven
windows. These image checks do not establish absolute ground accuracy.

The published product `derived-odm-cc-202602081241-003-nadir-spectral` uses the current live Cc
polygon and only the selected 1,596 spectral images. Its source lineage points to the one
physical Cb+Cc record and the nadir-selection manifest. The
[Cc-only COG](https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/BLOCKS/Cc/2026-02-08/m3m/DJI_202602081241_003/odm_orthophoto.cog.tif)
is 17,474 by 28,410 pixels at about 1.217 cm per pixel. Its 1,814,896,770 S3 bytes passed full
download comparison with SHA-256
`7f28db4b9934e062e21555099ede3f300df3d189f7b0c230abed4a9fcd9fdb86`. The public file has five
bands, an alpha mask, six overviews, and COG layout. The deployed Cc coverage gate passed with
99.82% sampled valid area; its overview sampling includes clip-edge cells.

The live catalog has the Cc product. The STAC API returns it with HTTP 200, its exact Cc
geometry, and the physical source ID in `ihv:derived_from`. TiTiler returned a nontransparent
NDVI PNG tile from the public COG. The physical source retains `needs_review` and no block
alias. No Cc source alias or February 8 nadir Cb product was registered. The
[Cc publication evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/spectral-cc-publication-evidence.tgz)
contains the raster audit, native windows, band checks, clip report, COG gates, public
metadata, and catalog readbacks. Its S3 readback SHA-256 is
`286bb618389d726eca52746e8dfb2ba2e6c375c4ed67951755033c33cf5021eb`.

## February 8 Cc RGB publication

The fixed-camera RGB trial kept all 399 JPGs in one reconstructed component. Its native raster
has 257,141,393 valid pixels inside Cc out of 257,141,393 boundary pixels, with no empty Cc
rows. It covers 173,137,526 of 329,554,467 Cb pixels, or 52.54%. Cb has 3,362 empty rows, so
the RGB selection does not support a Cb or combined Cb+Cc product. Seven spaced Cc windows have
full alpha and show continuous vine rows. The native TIFF and review COG match in all four
bands across those windows. The visual check does not establish absolute ground accuracy.

The first Cc clip had 6,622 empty pixels inside the boundary and 10,938 valid-alpha pixels
outside it because its cutline mask differed from native boundary-center pixels. The corrected
clip restores those 6,622 values from the review COG and clears outside alpha. A full native
scan confirms all 257,141,393 Cc pixels are valid, no Cc row is empty, and no valid alpha
remains outside Cc. Seven interior RGB windows still match the source values exactly.

The published product `derived-odm-cc-202602081241-003-nadir-rgb` uses only the selected 399
RGB JPGs. Its exact source lineage names the one physical Cb+Cc record and the nadir-selection
manifest. The
[Cc-only RGB COG](https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/BLOCKS/Cc/2026-02-08/m3m/DJI_202602081241_003/odm_orthophoto.rgb.cog.tif)
is 29,671 by 48,243 pixels at about 0.717 cm per pixel. Its 830,849,281 bytes passed S3
download comparison and a full public HTTPS download with SHA-256
`30bc04644edc1efd21cfeef8cc4e060a9b504f7820f1a35892001bef88865038`. It has four bands, alpha,
seven overviews, and COG layout. The Cc coverage gate passed locally against the deployed
boundary geometry with 100% sampled valid area.

The live STAC item returns HTTP 200 with the exact Cc polygon and the physical source ID in
`ihv:derived_from`. TiTiler served a nontransparent RGB tile with coherent vine rows. The
physical source remains on `needs_review` with no block alias. No Cc source alias or February 8
nadir Cb product was registered. The
[RGB publication evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/rgb-cc-publication-evidence-20260927.tgz)
contains the native audit, mask correction, COG checks, visual windows, public readbacks, and
catalog result. Its S3 readback SHA-256 is
`da60e6780c9c5f6e684e027cf3af913b5215d11950849fba183a9177c5f5bca9`.

## Completed-source RGB screen: first five candidates

The September 24 approval has 50 completed candidates. This first batch checks five approved
source groups. It reads up to 65,536 bytes of each root native RGB JPG with the listed S3 ETag
as an `IfMatch` guard. It records each key, size, ETag, last-modified time, and header hash.
The DJI XMP pitch and model match ExifTool on one nadir and one oblique sample. This screen
does not replace an all-image ODM metadata preflight for a new processor run.

| Completed candidate                                        | Native RGB headers | Unknown | Over 10° from nadir | Finding                                           |
| ---------------------------------------------------------- | -----------------: | ------: | ------------------: | ------------------------------------------------- |
| June 26 B-North `DJI_202606261337_008`                     |                590 |       0 |                 230 | The oblique RGB segment has no spectral families. |
| July 3 B-North `DJI_202607031154_002`                      |                354 |       0 |                   0 | RGB screen passes.                                |
| July 3 F `DJI_202607031233_004` and `DJI_202607031255_005` |                373 |       0 |                   0 | RGB screen passes.                                |
| July 20 H2 `DJI_202607201325_004`                          |                153 |       0 |                   0 | RGB screen passes.                                |
| July 20 H2 `DJI_202607201602_006`                          |                224 |       0 |                   0 | RGB screen passes.                                |

June 26 B-North has 360 complete four-band spectral families. All 360 family sequence numbers
match nadir RGB captures. The other 230 native RGB captures are oblique and have no spectral
family. Two extra `_F.JPG` files are outside the native RGB screen. The completed recovery
processed 1,440 spectral files; its input-family check remains open in `TODO.md`. This screen
does not change the published product or approve processing the full mixed source as one set.

Evidence: `tmp/orientation-20260924/completed-header-audit-00-04.ndjson` and
`tmp/orientation-20260924/june26-bnorth-family-crosscheck.json`. The next section records the
remaining 45 completed candidates.

## Completed-source RGB screen: all 50 candidates

The second batch finished the other 45 completed candidates from the same approval snapshot.
Across all 50 candidates, the screen read 33,674 native RGB headers representing 31,647
distinct S3 objects. Repeated source objects had the same ETag, size, modification time, header
hash, model, and pitch. No candidate had zero RGB headers, an unknown pitch or model, or a read
error. The 10° nadir test found 370 non-nadir header reads in two candidates:

| Completed candidate                    | Native RGB headers | Non-nadir | Relationship to processing                                                                        |
| -------------------------------------- | -----------------: | --------: | ------------------------------------------------------------------------------------------------- |
| June 26 B-North `DJI_202606261337_008` |                590 |       230 | Oblique RGB captures have no spectral family; the 360 complete spectral families match nadir RGB. |
| March 25 F `DJI_202603251213_005`      |                141 |       140 | All 141 RGB photos entered the historical completed ODM run.                                      |

The other 48 completed candidates have zero non-nadir RGB headers. March 25 F has one nadir RGB
photo and 140 near −45°. ExifTool agrees with the header parser on one nadir and one oblique
March 25 sample. The present admission rule would reject a new processor run for this mixed
set. This audit does not assess or change its completed product or catalog visibility. Review
that historical product before using it as proof of nadir orthomosaic quality.

This is an RGB-header screen of the approved source prefixes. It does not prove the pitch of
every spectral file or the image quality of completed products. New processor admission still
requires the versioned all-image ODM metadata review and exact source-byte verification. The
three earlier oblique holds and nine previously screened failed or active entries remain
separate from these 50 completed candidates.

Evidence: `tmp/orientation-20260924/completed-header-audit-00-04.ndjson` (SHA-256
`df08e7b85c86b02a8fbd04b017b56d7101cbb21f292fbdcd01ca33ff1304ab70`),
`tmp/orientation-20260924/completed-header-audit-05-49.ndjson` (SHA-256
`2a37e74f5a58a6a99b8d7cd1148227303c79eb67a6227cd27dfdce88bb7b2158`), and
`tmp/orientation-20260924/completed-header-audit-summary.json`. The approval snapshot SHA-256
is `14d7769c26b4425d2cf04b066b58bbfbfa32cfa90f88a375b154033346f78854`.

## Admission and historical product state

The v23 batch controller Job is `Failed`. Its approval has 50 completed and 12 failed
candidates. It has no Pod or queued candidate to admit. The live Dagster webserver and daemon
used orientation-aware image digest
`sha256:669d6505ffac5d3fe28fbbf4d9058e911212e280f643f6490bdfc9c041832a2b` at the September 24
check. On September 27, both deployments used digest
`sha256:6a9e4adce0594075a8128f76f1fb4259f678c43d4f189d8b69b31473554d41fd`. A live daemon
readback showed metadata orientation version `full-image-family-orientation-rtk-v3` and the
metadata admission guard. Any new controller must retain that gate. The v23 Job remains as
historical evidence and must not be restarted to admit another source.

On September 27, the PVC approval and its S3 readback still matched at SHA-256
`14d7769c26b4425d2cf04b066b58bbfbfa32cfa90f88a375b154033346f78854`. Its 62 candidates were 50
completed and 12 failed. Three failed entries have explicit user-requested oblique exclusions,
leaving nine processor failures. No entry was queued or in flight. The retained controller
script exits with code 1 when a terminal batch has unexcluded failures, and v23 has
`backoffLimit: 0`; its `BackoffLimitExceeded` condition does not by itself identify a new
controller fault. The nine entries need these distinct dispositions:

| Source                      | Current disposition                                                                                                                              |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| May 27 Big 2 grouped input  | Original group included the oblique `1323_002` source. A separate corrected two-source batch is in progress; do not restart the old group.       |
| February 8 Cb `1207_002`    | All 513 RGB headers are oblique. Hold the combined processor.                                                                                    |
| February 8 Cb+Cc `1241_003` | 298 of 697 RGB headers are oblique. The separate nadir Cc RGB and spectral products are public; keep the combined Job failed.                    |
| February 8 P `1513_001`     | 302 of 303 RGB headers are oblique. Hold the combined processor.                                                                                 |
| July 24 Ca–Cc `1118_012`    | All-image metadata and orientation preflight passed. Diagnose the failed processor and run a gated, logged retry.                                |
| July 24 F `1154_013`        | Nadir preflight passed, but seam, empty rows, and terrain defects keep publication on hold. Follow [JULY24_F_RECOVERY.md](JULY24_F_RECOVERY.md). |
| August 7 B North `1204_002` | All-image metadata and orientation preflight passed. Diagnose the failed processor and run a gated, logged retry.                                |
| August 7 P+Q `1222_003`     | 123 of 348 RGB headers are oblique. Hold the combined processor.                                                                                 |
| May 25 Big 1 `1238_002`     | All-image metadata and orientation preflight passed. Diagnose the failed processor and run a gated, logged retry.                                |

The original failed Job objects for the three nadir-screened candidates remain in Kubernetes,
but their configured `odm-checkpoints/<job name>/` S3 prefixes contain zero objects. Their old
Pods are unavailable, so this check does not establish why they failed. Reuse the verified
source and metadata evidence, capture logs on the next isolated processor run, and keep each
output outside the public raster path until it passes optical and native-pixel review.

The historical March 25 F plan selected all 141 RGB photos. Its completed registration names
`derived-odm-f-202603251213-005`. Its COG verification reports a public range response, spatial
metadata, and TiTiler information. Those delivery checks do not establish nadir eligibility or
image quality. The subsequent optical and catalog review is in
[MARCH25_F_ORIENTATION_REVIEW.md](MARCH25_F_ORIENTATION_REVIEW.md). The product is now held for
review and omitted from public map imagery while its source and COG remain intact.
