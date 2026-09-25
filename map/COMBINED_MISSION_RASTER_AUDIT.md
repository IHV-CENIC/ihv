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
The standalone catalog item was retired on September 25; both COG objects remain. See
`AUG11_DUPLICATE_PRODUCT_REVIEW.md`.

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
exclusion is in force. The separate processing holds and final move queue remain open.
