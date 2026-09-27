# August 11 Big 4 product overlap

The August 11 `DJI_202608111232_006` capture had two public orthomosaics. The standalone item
`derived-odm-202608111232-006` uses that capture alone. The combined Big 1–4 item uses it with
`DJI_202608111132_004` and `DJI_202608111202_005`. A fresh public STAC search returned both
items and their COG data assets before retirement. The standalone is a second view of the same
Big 4 capture, not a second source assignment.

## Coverage and relative image checks

At 1 m sample spacing, both alpha bands cover all 238,878 sampled cells inside the Big 4 route
boundary. Across the standalone COG's full rectangle, 441,455 standalone cells are valid:
437,093 are also valid in the combined COG, and 4,362 are valid only in the standalone COG. The
combined COG has 357,257 additional valid cells in that same rectangle. Its Big 1–4 boundaries
all have full sampled coverage. The standalone-only cells therefore add no sampled coverage
inside those four route boundaries. This does not rule out submeter edge differences.

Five paired 40 m Red-band windows were read from the public COGs on a common 0.1 m grid. A
phase-correlation screen of horizontal image edges found that the combined raster must shift
0.2–0.3 m east and 0.1–0.2 m south to align with the standalone raster at these sites. After
applying each local shift, Red-band correlations were 0.9224, 0.9355, 0.9576, and 0.9609 in
four windows. The vegetation-heavy fifth window reached 0.6996. The combined edge score was
0.9474–1.0150 times the standalone score. We inspected three paired windows. Neither product
showed a clear detail advantage there.

We also checked band alignment at the five sites. A 0.1 m screen compared Green, NIR, and
RedEdge against Red within each COG. All fifteen combined comparisons peaked at zero shift.
Standalone Green and RedEdge also peaked at zero; standalone NIR peaked within 0.1 m of zero.
This is a local screen. It does not prove alignment at native pixel size. The NIR result at one
standalone window has a weak peak. Do not use it as a precise offset.

## Catalog retirement

Use the combined orthomosaic as the public August 11 Big 4 product. On September 25, a guarded
transaction retired the standalone dataset, its public STAC item, and its one stale review row.
It preserved their audit history. The script checked both live records and STAC items, the
standalone's dependent rows, the physical source record, and both COG identities before the
write. No other dataset referred to the standalone derived item.

The first apply rolled back before deleting a row. The installed `pgstac.delete_item` function
used an unqualified `items` table, while the session search path omitted `pgstac`. A missing-ID
probe with a transaction-local search path reached the table. The corrected transaction scoped
that search path to the delete call and restored it. The second apply committed and wrote STAC,
review, and dataset retirement audits.

Fresh database readback has no standalone dataset, STAC item, or review row. The public item
URL returns 404, and public search returns only the combined item with its `data` asset. The
physical source record and both COGs remained at retirement. The combined dataset and STAC item
retain their reviewed hashes.

Public HEAD requests returned 200 for both COGs. The combined object is 19,625,581,205 bytes
with version `vuuZCk0p19jKWu4CJuF4Cz-UALMprQh`. The standalone object is 4,686,642,839 bytes
with version `Iixw0bSvh6Mjx1.do8w-PxkXZxvi2ut`. The retirement transaction checked size, ETag,
and version for both. Public HEAD readback found both versions unchanged.

The
[retirement evidence archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/aug11-standalone-retirement-20260925/evidence.tgz)
has SHA-256 `e1d40842131c049bb84588b93bb9e5bbf93f99e0cd07ce7239938ca651f13ff4`. It includes the
guarded script, failed first apply, database diagnosis, successful apply, before and after
catalog states, public STAC readback, and both COG identities. S3 readback matched the local
archive.

The local evidence is under `tmp/combined-mission-audit-20260925/`. The pre-retirement public
STAC readback has SHA-256 `ddebf429b8919b49af0c5b806331cafa8cd5db4c825f56b1d91e5b3ad9842aeb`.
The paired Red comparison script has SHA-256
`c240802856e9196dd1e0fd12c4fc0f125c19650d7715e8a852451c42f761f8f3`; its output has SHA-256
`db0566f8be2e32d7c43760f1ec7f38d796e0323046404e42b59c2824dee3ce47`. The cross-band script and
output have SHA-256 `ce5d2e5c1c28056edcea4b505af0cc4b13b4e84a7522b5f80af1bd603c26648a` and
`d3942facc57c8ed02f65f06a8b7dbe5bf54a0c96c8d0286fa22f61118cc07de5`. The three-window contact
sheet has SHA-256 `6da3c91fd9936f139e52872742e443ebae4d187973ac60dd0031acfd410da11e`.

## Standalone COG retention review

On September 27, a fresh live search found no reference to the standalone COG key or retired
dataset ID in catalog records or STAC items. The standalone public item still returned 404. The
combined item returned a `data` asset and four boundary clips. Its COG still had 19,625,581,205
bytes and version `vuuZCk0p19jKWu4CJuF4Cz-UALMprQh`. The standalone ODM output TIFF still had
3,498,720,714 bytes and version `.cCeBILh37G-IHT9W1zfJAgp.bQoqxj`. All four August 11
processing jobs had completed. These checks found no live use for the retired COG.

The standalone COG had one S3 version, with 4,686,642,839 bytes. That exact version was
deleted. A fresh S3 HEAD returned 404 and the object had no remaining versions or delete
markers. The combined COG and standalone ODM output TIFF kept their checked identities. The
physical source, processing derivatives, catalog audits, and sampled comparison evidence
remain. The
[retention evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/aug11-cog-retention-20260927/evidence.tgz)
has SHA-256 `799ceff5d0bc714429e139834049ae5c3c3e93a39089607bdba31c7a96012db7`; S3 readback
matched.
