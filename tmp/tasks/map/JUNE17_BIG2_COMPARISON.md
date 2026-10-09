# June 17 Big 2 Relative Registration

The June 17 joint and separate Big 2 orthomosaics remain public. This comparison checks their
relative alignment against each other and against other published Big 2 dates. It does not
measure absolute position accuracy or justify replacing either product.

## Products and method

The live STAC catalog supplied the June 17 joint product
`derived-odm-20260617-mission-2026-06-17-big-2-big-3-big-4-contribution-repair` and the
separate product `derived-odm-big-2-20260617-m3m-2026-06-17-big-2-still-boundary`. HTTP HEAD
requests on September 23 returned 200 for both COGs. Their S3 version IDs were
`bWaOgZcNiwMdnJ7j1pqDKVjtjk7O-m1` and `Hsai2qd5MIL2H6T3FUBiUHX8Ua7azDm`, respectively. The
comparison also read the May 25, June 1, June 8, June 22, and August 17 published COGs. The
product URLs, object metadata, image windows, and full measurements are in
`tmp/june17-comparison-20260923/`.

Five 40 m square windows use the same EPSG:32610 grid at 0.1 m per pixel. The windows cover a
northern shed and road, an eastern track, a central storage pad and road, a southeast vineyard
edge, and a southern road. A contact sheet was inspected before matching. Each Red-band window
was stretched independently between its 2nd and 98th valid-pixel percentiles for feature
detection. SIFT descriptor matches used a 0.7 nearest-neighbor ratio. A partial affine fit used
RANSAC with a three-pixel tolerance. A measurement passes the local screen with at least 12
inliers, at least half of ratio matches inliers, and a 90th-percentile fit residual no more
than 0.25 m. This is a repeatability screen, not a survey accuracy threshold.

Offsets below point from the first raster to the second at the same mapped landmark. East and
north are positive. A shift can belong to either raster or to both. Seasonal scene changes,
moving equipment, tree shadows, and repeated vine rows can reduce match reliability.

## June 17 joint to separate

| Landmark                     | East (m) | North (m) | Median distance (m) | Inliers | Inlier share |
| ---------------------------- | -------: | --------: | ------------------: | ------: | -----------: |
| Northern shed and road       |    -0.08 |     +0.09 |                0.15 |   1,884 |        99.2% |
| Eastern track                |    -0.36 |     -0.07 |                0.38 |     167 |        77.7% |
| Central storage pad and road |    -0.03 |     +0.03 |                0.05 |   1,591 |        99.4% |
| Southeast vineyard edge      |    +0.01 |     +0.02 |                0.03 |   1,721 |        99.8% |
| Southern road and row ends   |    +0.49 |     +0.47 |                0.69 |   1,077 |        92.7% |

All five windows pass the local match screen. The offset changes in size and direction across
Big 2. A single translation cannot align both June 17 rasters at all five landmarks. The
southern road shows the largest measured difference. Its 90th-percentile affine-fit residual is
0.214 m, so some local variation remains even inside that 40 m window.

## June 17 joint to other dates

| Reference product      | Shared landmark              | East (m) | North (m) | Inliers | Inlier share |
| ---------------------- | ---------------------------- | -------: | --------: | ------: | -----------: |
| May 25 Big 2           | Central storage pad and road |    -0.76 |     -0.07 |      25 |        86.2% |
| June 1 Big 2           | Northern shed and road       |    -0.24 |     +0.14 |     366 |        95.6% |
| June 8 Big 2           | Central storage pad and road |    +0.07 |     +0.11 |      60 |        93.8% |
| June 22 Big 2          | Central storage pad and road |    +0.00 |     +0.24 |      69 |        94.5% |
| June 22 Big 2          | Southern road and row ends   |    +0.21 |     +0.50 |     174 |        84.1% |
| August 17 joint mosaic | Northern shed and road       |    +3.91 |     -0.13 |     217 |        94.4% |

These matches pass the same local screen. The June 22 offsets also vary by location. The August
17 offset is a relative result at the shed, where the structure and road are visible in both
windows. Most other August 17 windows lack enough stable matches, so this result does not
describe the whole August raster. The May 25 match uses fewer features near the storage pad. It
remains a screening result.

The five-window comparison does not measure every row, band, or ground point. The earlier June
17 review found inconclusive cross-band matches and visible row distortion. Keep the joint and
separate products available. Use surveyed control points and independent checkpoints before an
absolute accuracy claim or a product replacement decision.
