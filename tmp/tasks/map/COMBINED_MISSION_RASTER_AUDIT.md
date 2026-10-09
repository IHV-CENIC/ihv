# Combined mission raster coverage audit

On September 25, the current completion approval listed six approved combined M3M missions. The
January 17 Cd group remains excluded because both captures contain oblique views. The five
Big-route groups from July 20, July 27, August 4, August 11, and August 17 completed
processing. Their registration reports each name one derived mosaic. A fresh public STAC search
found all five items with a data asset. Anonymous HTTP range reads returned 206 for all five
COGs. GDAL opened each public COG and read its georeference, bands, and overviews.

The August 11 approval was corrected before processing. The final group includes
`DJI_202608111132_004`, `DJI_202608111202_005`, and `DJI_202608111232_006`. The earlier
two-source group was superseded while queued. The final group is the published Big 1–4 product.

## Valid raster sample

The table counts 1 m sample cells whose centers fall in each current route boundary. A cell is
covered when the public COG's alpha band is positive at that cell. This reads the published
raster, rather than a photo GPS footprint. Each boundary has the same sample-cell denominator
across dates: Big 1 has 259,002, Big 2 has 368,152, Big 3 has 189,867, and Big 4 has 238,878.

| Capture date | Big 1 valid | Big 2 valid | Big 3 valid | Big 4 valid |
| ------------ | ----------: | ----------: | ----------: | ----------: |
| July 20      |     259,000 |     368,152 |     189,867 |     238,878 |
| July 27      |     259,002 |     368,152 |     189,867 |     233,453 |
| August 4     |     259,002 |     368,152 |     189,867 |     234,878 |
| August 11    |     259,002 |     368,152 |     189,867 |     238,878 |
| August 17    |     259,002 |     368,152 |     189,867 |     238,878 |

The July 27 Big 4 sample is 97.729% covered, and August 4 is 98.3255%. The other sampled
fractions are at least 99.9992%. These are 1 m sampling results. Edge cells and gaps smaller
than 1 m need a finer or native-pixel audit before any final coverage claim. The saved
`*-pixels.json` reports measure previews of the whole raster rectangle. Their 55–65% valid
fractions do not measure route-boundary coverage.

August 11 also had a public standalone product for `DJI_202608111232_006`. It uses a capture
that is also in the three-source group. A separate 1 m alpha sample found all 238,878 Big 4
cells covered by that standalone COG, the same count as the combined COG. This gives no Big 4
coverage reason to keep both products public. The image review selected the combined product.
The standalone catalog item was retired on September 25. Its unreferenced COG object was
removed on September 27; the combined COG and standalone ODM output TIFF remain. See
[AUG11_DUPLICATE_PRODUCT_REVIEW.md](AUG11_DUPLICATE_PRODUCT_REVIEW.md).

## Evidence and remaining checks

The current S3 approval is
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/ortho-completion-20260918/approval.json`
(SHA-256 `14d7769c26b4425d2cf04b066b58bbfbfa32cfa90f88a375b154033346f78854`). Its
`direct-odm-batch/` directory holds the five registration and COG verification reports. The
parent reports directory holds their pixel summaries. Local report copies and the sampling
script are under `tmp/combined-mission-audit-20260925/`. The script SHA-256 is
`d467b7b68aefa2ab72b194428ddef8ae71e6deec92db19d0802bf7adcd09c135`; the 20-row result SHA-256
is `aaaf0a2f3624389abfb11963612ceec992b56a90e146efe244d6b0a327f5ce8a`.

Processing, publication, and boundary sample coverage do not prove optical alignment. Inspect
cross-source seams and cross-band registration for all five Big-route mosaics before accepting
their image quality. The January 17 Cd group needs no processing retry while its oblique-source
exclusion is in force. The separate processing holds remain open; the September 18 M3M move
queue was applied and is reconciled in
[DEFERRED_M3M_MOVE_RECONCILIATION.md](DEFERRED_M3M_MOVE_RECONCILIATION.md).

## Native Big 1 clip pilot on September 25

The published August 17 Big 1–4 multispectral COG retained its 21,459,622,248-byte source
identity (ETag `"22961d0974b62923f9ffeab9736f6233-4094"`, last modified September 23 at
15:10:57 UTC) throughout clipping. The four live Big-route boundary records still matched the
saved snapshot with SHA-256 `796442465276c8a2b460999c8e21e97c2994019d5f727e57bc3ecb8ddb813b85`
before catalog attachment. The Big 1 clip kept the source's five float32 bands, alpha band,
EPSG:32610 grid resolution, and six overview levels. It has 187,120,372 valid native alpha
pixels among 187,128,405 boundary-center pixels, or 99.995707% coverage. This denominator
includes boundary pixels outside the source raster.

The 3,781,406,166-byte clip is
`s3://ihv-cenic/IHV/PUBLISHED/UGCS/Big-1+Big-2+Big-3+Big-4/2026-08-17/m3m/mission-2026-08-17-big-1-still-boundary-big-2-still-boundary-big-3-still-boundary-big-4-still-boundary/clips/aug17-big1-1cf0b7fd7a9c41de.cog.tif`.
Its local SHA-256 is `1cf0b7fd7a9c41dee3bdaf3926e0cf75e358d29b9d1fe33730652f4544f94250`. The S3
ETag `"62601bdafe3f215395526b2b923dd43f-451"` matches the MD5 digest of the 451 local 8 MiB
parts. Anonymous HEAD and range requests succeeded. GDAL opened the public COG, and a TiTiler
NDVI tile inside Big 1 returned a PNG with 28,344 opaque pixels.

The live August 17 derived item remains one catalog product. Its STAC assets are the unchanged
full `data` mosaic and `clip-big-1-1cf0b7fd7a9c41de`, attached to the typed
`ugcs_route_boundary:big-1-still-boundary` record. The live map listed 89 imagery products
before and after attachment. Its view selector offered `All` and `UgCS - Big 1`; selecting the
clip changed the active layer, survived a page reload, and rendered the clipped raster with
other imagery and boundary overlays hidden. The frontend runs image digest
`sha256:6ff3f33a7fecbd99ab93a43a37db8f06e50864a2e14bec8c023241e116846619`. Both Dagster
services and the run launcher use digest
`sha256:763e4c2d809caed3e74b3a4793f3161083b90dc5f99543f88b33cf8c7b111644`.

The August 17 Big 2 clip kept the same pinned source and boundary snapshot. It has 265,991,418
valid alpha pixels among 265,991,418 boundary-center pixels, or 100% native coverage. The
5,379,105,364-byte COG has SHA-256
`979ed025bf8a66b54cf07eb0e63879ed9ab19994a6da9986fe28dde70d73a65e` and S3 ETag
`"c96afb73f205385a0c7fad546e08082e-642"`. The ETag matches the local 642-part upload. Public
HEAD and range reads and GDAL COG checks passed. A TiTiler NDVI tile inside Big 2 returned
42,066 opaque pixels. The same STAC item now has `data`, the Big 1 clip, and
`clip-big-2-979ed025bf8a66b5`; its previous assets did not change. The live map still has 89
imagery products. Its Big 2 view rendered, and selection survived a page reload.

The August 17 Big 3 clip also has 100% native valid coverage: 137,181,987 of 137,181,987
boundary-center pixels. Its 2,763,115,658-byte COG has SHA-256
`c65893fac04d824b41787f3a74aa219fca4550090266358601e05fd56a27333d` and S3 ETag
`"648dc47df0f6748164ccd3493af186d6-330"`, which matches the local 330-part upload. Public COG
checks passed, and an in-boundary TiTiler tile returned 23,450 opaque pixels. The same STAC
item has `clip-big-3-c65893fac04d824b` beside the prior assets. The public map still lists 89
imagery products; its Big 3 view rendered and survived reload.

The August 17 Big 4 clip has 172,603,044 valid alpha pixels among 172,603,894 boundary-center
pixels, or 99.9995075% native coverage. Its 3,510,099,645-byte COG has SHA-256
`687f63435c78674c72d92c47654a12c4f43930159f87b7894294d8e23492a73c` and S3 ETag
`"40e449c5192bda006748e5d8615cd80e-419"`. The ETag matches the local 419-part upload. Public
HEAD and range reads and GDAL COG checks passed. A TiTiler NDVI tile inside Big 4 returned
31,946 opaque pixels. The same STAC item retains `data` and all four typed clip assets. The
public map still lists 89 imagery products. Its `All` and Big 4 views were selectable, and the
Big 4 choice survived reload. With the control panels closed, the clipped raster also rendered
in the browser viewport.

The other published combined missions need boundary views before their native coverage can be
called final. The August 17 clips do not resolve optical seams or the separate native-header
gate for new joint-processing candidates.

## July 20 boundary clips

The July 20 full COG retained its 19,818,083,999-byte source identity (ETag
`"937d2a7ea227a954e71a629c2f5f66bd-3780"`, last modified September 24 at 00:51:01 UTC). The
four live Big-route boundaries matched the saved snapshot with SHA-256
`796442465276c8a2b460999c8e21e97c2994019d5f727e57bc3ecb8ddb813b85` at attachment. Big 1 has
172,065,189 valid native alpha pixels among 172,069,695 boundary-center pixels, or 99.9973813%
coverage. The 3,454,575,504-byte clip has SHA-256
`c496725a228a72e9cc71b7053411f86abb43fbc3075d2b550fa9b0faa0e0b487` and S3 ETag
`"bd40a55edf55b017b1030927db6f1f10-412"`, which matches the local 412-part upload. Public HEAD
and range reads and GDAL COG checks passed. An in-boundary TiTiler NDVI tile returned 28,327
opaque pixels.

The July 20 derived item retains one full `data` mosaic and adds `clip-big-1-c496725a228a72e9`
under the typed Big 1 route. The live map still lists 89 imagery products. It offered `All` and
Big 1 views; Big 1 survived reload and rendered in the browser.

The other three clips used the same pinned source and boundary snapshot. Big 2 has 244,585,912
valid pixels among 244,586,373 boundary-center pixels (99.9998115%). Its 4,950,201,410-byte COG
has SHA-256 `a2bc3b6ba13b2ea119c2c8e0f79b1a33bf74a3729f1412ec5dc6cadbc2abb6e3` and S3 ETag
`"48f1767e76fbb5dd9e84952f37189f58-591"`. An in-boundary NDVI tile returned 42,095 opaque
pixels. Big 3 has 126,142,593 valid pixels among 126,142,593 inside. Its 2,551,993,106-byte COG
has SHA-256 `61a4abd2ebc587b5c0ea63d61cb8fddb09a9c96dc6ec910bd8c9a01388a9b2b6` and S3 ETag
`"2eb3c484d48430eac094c6f70c207121-305"`. Its tile returned 19,163 opaque pixels. Big 4 has
158,713,956 valid pixels among 158,713,956 inside. Its 3,219,868,224-byte COG has SHA-256
`f689278f540c11416b1e788acb01fd4540b1eda408ffc280c1e6ddb2f3cb3099` and S3 ETag
`"cb1a8f03d783882c14a675e446c80132-384"`. Its tile returned 31,981 opaque pixels. Each
multipart ETag matched its local COG; public HEAD, range, and GDAL checks passed.

The same July 20 STAC item now retains `data` and four typed clip assets. Prior assets did not
change during each attachment. The public map still lists 89 imagery products and offers `All`
and all four Big-route views. The Big 4 choice survived reload and rendered in the browser.
These pixel counts do not establish optical seam quality.

## August 11 boundary clips

The three-source August 11 mosaic retained its 19,625,581,205-byte public COG identity (ETag
`"556367f8a77f156d7ee4cf6cb8f709c8-3744"`, last modified September 23 at 07:10:34 UTC) before
and after each clip. The four live Big-route boundaries matched the saved snapshot with SHA-256
`796442465276c8a2b460999c8e21e97c2994019d5f727e57bc3ecb8ddb813b85` at attachment. Counts
include boundary-center pixels outside the source raster.

| View  | Valid / inside native pixels | Valid fraction |     COG bytes | Public tile opaque pixels |
| ----- | ---------------------------: | -------------: | ------------: | ------------------------: |
| Big 1 |    167,391,884 / 167,394,172 |    99.9986332% | 3,420,885,449 |                    28,379 |
| Big 2 |    237,940,420 / 237,940,420 |           100% | 4,863,428,030 |                    42,073 |
| Big 3 |    122,714,952 / 122,715,021 |    99.9999438% | 2,490,741,967 |                    19,167 |
| Big 4 |    154,400,152 / 154,401,257 |    99.9992843% | 3,156,311,656 |                    31,957 |

The Big 1 through Big 4 clip SHA-256 digests are, in order,
`d5290e17cb639bdc2ee19d560afc34f364e0e609d177562f88358d572c5dd56f`,
`fbe59c5095277fd1ce68535e224559610374ac0749bc8e4e1d1fadf3e1646fa0`,
`2a39b56dc1ef62a5cfce93484968977bd3c2142916828ea299b36239f2a61dde`, and
`83a67ecc0adb2b8187e4909a5df6f4ab9b18d9e732d668162eff52e9a70b1485`. Their S3 ETags are
`"4e959e8fcb9cbff58fa8842eb2f25db1-408"`, `"bbdcd5c8aefc4b84e8a2acc3fae722cc-580"`,
`"7957c5bd8bf23b932043a1c16d5bb328-297"`, and `"2a4182be4295f0e13a0b884a94d9d406-377"`. Each
ETag matched the local 8 MiB multipart upload. Anonymous HEAD and range reads, GDAL COG checks,
and one in-boundary TiTiler PNG per clip passed.

The existing August 11 derived item retains its full `data` mosaic and now has four typed clip
assets. The public map still lists 89 imagery products. It offers `All` and Big 1 through Big 4
views within the one item. Big 2 and Big 4 selections survived page reloads. The Big 4 view
also rendered in the browser viewport with the Imagery panel closed.

The first full Big 4 clipping attempt stopped on a short public source-tile read. A focused
repeat read of each suspect tile succeeded 20 times, and a fresh full Big 4 clip completed with
the pinned source identity. This supports an intermittent read failure; its cause was not
established. The clip publication checks passed after the retry. Native coverage does not
establish optical seam quality.

## August 4 boundary views and Big 4 hold

The August 4 mosaic contains the three August 4 capture sets `DJI_202608041120_004`,
`DJI_202608041157_005`, and `DJI_202608041242_006`. The separate August 7 capture is not a
member. The full COG retained its 18,131,725,145-byte public identity (ETag
`"6b1c40ba6c3c1edf5284014983d9b08d-3459"`, last modified September 24 at 01:08:41 UTC) through
all four clip builds. The live Big-route boundaries matched the saved snapshot with SHA-256
`796442465276c8a2b460999c8e21e97c2994019d5f727e57bc3ecb8ddb813b85` before each catalog
attachment. Counts include boundary-center pixels outside the source raster.

| View  | Valid / inside native pixels | Valid fraction |     COG bytes | Public tile opaque pixels |
| ----- | ---------------------------: | -------------: | ------------: | ------------------------: |
| Big 1 |    154,244,316 / 154,244,316 |           100% | 3,151,937,308 |                    28,303 |
| Big 2 |    219,248,596 / 219,248,719 |    99.9999439% | 4,476,991,175 |                    42,055 |
| Big 3 |    113,074,998 / 113,074,998 |           100% | 2,285,195,856 |                    19,134 |
| Big 4 |    139,799,810 / 142,272,107 |    98.2622757% | 2,848,405,689 |                      Held |

The Big 1, Big 2, and Big 3 clip SHA-256 digests are
`b80ec0d5f2c85d5090931aa96268808d5e4354157862671e70148ff554953844`,
`37b9a6cd0dc386719d363f5b8964ab6cfadbf19e62040d5f9e5923d179ce7585`, and
`725a267123b8e1d31a3b19b3f403ead6bae3c149b727bad0b7009de1f33caf24`. Their S3 ETags are
`"fc58e3d0a40d7865643b3145aed75b7c-376"`, `"393d3bdabc3262554ee83a33edd18a79-534"`, and
`"ef548b723133bbd971ff3a9c0f508fe7-273"`. Each ETag matched the local 8 MiB multipart upload.
Anonymous HEAD and range reads, GDAL COG checks, and in-boundary TiTiler PNGs passed. The
existing derived item retains the unchanged full `data` mosaic and adds three typed clips. The
public map still lists 89 imagery products. It offers `All` and Big 1 through Big 3 views for
August 4. Big 3 survived reload and rendered in the browser viewport.

The Big 4 clip has 2,472,297 boundary-center pixels without valid source alpha. Its local COG
has SHA-256 `25729bedc0d76c1cc9248ccec7062090c4acdb58c5a8191d7acf3aa4c19623c2`. The native
98.2622757% coverage corroborates the earlier 1 m sample of 98.3255%. It is below the 99%
registration screen, so the clip was not uploaded or attached to the live item. The full mosaic
and the local Big 4 clip remain for diagnosis. No Big 4 coverage or optical quality acceptance
is claimed.

A native-grid gap check found no missing boundary pixels outside the source raster grid. All
2,472,297 missing pixels lie within it. On a 32 × 32 map of the clip, the missing pixels occupy
18 cells along the bottom edge (rows 30–31, columns 0–8). This locates the gap but does not
establish why the source alpha is empty there. The check output is
`/tmp/ihv-boundary-clip-20260804-20260925/20260804-big4-gap-map.json`.

### Big 4 source-track edge screen

The retained ODM
[`images.json`](s3://ihv-cenic/IHV/PUBLISHED/UGCS/Big-1+Big-2+Big-3+Big-4/2026-08-04/m3m/mission-2026-08-04-big-1-still-boundary-big-2-still-boundary-big-3-still-boundary-big-4-still-boundary/derivatives/odm/images.json)
has 1,954 RGB shot records across the three August 4 source sets. Its S3 object is 11,833,491
bytes with ETag `"045faf1b4d5aa4fd046543d303c68473"`. Projecting their GPS centers onto the
native Big 4 grid puts 264 centers inside the live Big 4 boundary. In western columns 0–8 of
the 32 × 32 grid, the median distance to the nearest source center is 5.2 m in row 27, 23.2 m
in row 28, and 42.6 m in row 29. The two bottom gap rows are 62.7 m and 82.8 m from the nearest
center. Their nearest source frames are the final August 4 `1242_006` shots `0607`–`0615` near
points 179–180. This is consistent with insufficient source reach at the southern edge, but a
center distance is not an image footprint or an explanation of ODM's empty alpha.

The native `0615` RGB frame is 9,146,368 bytes (ETag `"e3e2aa1edf4fd72537d7075ad284f1b4-2"`).
It looks sharp over rows, trees, and buildings near the edge. That single frame does not
establish overlap, native valid pixels, or optical quality across the missing strip. Keep Big 4
unpublished. Obtain a complete source that covers the strip or demonstrate a verified alternate
reconstruction, then repeat native valid-pixel and visual checks against the full boundary
before attaching the clip.

### August 4 source selection recheck

On September 28, the live sorted August 4 prefixes held three sets: `1120_004` in Big 1+2,
`1157_005` in Big 2+3, and `1242_006` in Big 3+4. They held 691, 648, and 615 RGB frames. The
retained ODM `images.json` has 9,770 distinct image names, including 1,954 RGB frames. Every
RGB name in the three sorted sets appears in that list. No sorted August 4 RGB frame was left
out of this reconstruction. The live `images.json` version is
`ufsaIcICd-ke8raHu4DTcU0kN7AkvlS`; the full COG still has the recorded ETag above at version
`f3txY2i2l-MByVJS22ltLzE6s-a0As2`.

The live sorted UGCS tree has no fourth August 4 set. The unsorted M3M top level has no folder
named for August 4. The published UGCS tree has one August 4 group and no separate Big 4
raster. The combined group's derivative tree has its one ODM output, with no alternate trial at
that prefix. These checks do not rule out an original card or other backup, or a new
reconstruction from the same photos. They do rule out an overlooked sorted RGB frame as the
simple cause of this gap. The August 7 capture remains a separate survey session. Big 4 stays
unpublished until a source or alternate raster passes native coverage and visual checks.
