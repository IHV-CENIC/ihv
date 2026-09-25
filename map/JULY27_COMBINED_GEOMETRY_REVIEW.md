# July 27 Big-route geometry review

The published July 27 combined Big 1–4 orthomosaic has valid raster pixels across most route
boundaries. Its image geometry fails review near the join of `DJI_202607271233_002` and
`DJI_202607271308_003`. Rows in a 120 m Red-band window bend and tear around UTM zone 10N
`(508780, 4257228)`. The same mapped area has stable building, road, tree, and row shapes in
the July 20, August 4, August 11, and August 17 COGs. The visual difference does not identify
which processing step caused the defect.

The retained ODM `odm_orthophoto.tif` has the same geotransform as the public COG. A direct
GDAL window read shows the same torn rows in that source TIFF. The COG conversion did not
introduce the visible shape defect. The source TIFF is 19,281,234,414 bytes and its public ETag
is `"ecd8be833d23ae98811604da5efecc27-3678"`.

## Ten source joins

The current approval names five published Big-route groups, with three physical captures in
each. For each adjacent source pair, the saved MRK points identified its nearest two flight
positions. Their distances range from 0.469 to 7.113 m. A 120 m square Red-band window was read
from each public COG at those ten positions. Valid alpha covers 93.32–100% of the sampled
windows. The July 27 second join shows a clear row distortion. The other nine windows do not
show an equally clear defect at this scale; that visual screen does not establish precise
cross-source registration.

A 500 m square phase-correlation screen around the July 27 join compared each published date
with August 11 on the same 0.5 m grid. The July 20, August 4, and August 17 responses were
0.62918, 0.63868, and 0.59036. July 27 gave 0.00415. The weak July 27 response means the screen
found no reliable single translation. Its reported shift must **not** be treated as a measured
offset. The paired date images show a larger shape difference, not merely a shifted image.

## ODM camera evidence

The retained ODM report names one reconstruction component. It reconstructed 1,927 of 1,937
selected Green camera shots. Its average GPS error is 26.104 m and its horizontal CE90 is
44.871 m. The same fields for the other published combined groups are:

| Capture date | Average GPS error (m) | Horizontal CE90 (m) |
| ------------ | --------------------: | ------------------: |
| July 20      |                 0.268 |               0.434 |
| July 27      |                26.104 |              44.871 |
| August 4     |                 0.874 |               1.369 |
| August 11    |                 0.350 |               0.536 |
| August 17    |                 3.648 |               5.077 |

The July 27 ODM run requested `gps_accuracy: 3` and did not force GPS positions. We joined all
1,927 reconstructed shots to the source folder and input photo GPS. The table measures the
horizontal distance between each input geotag and ODM's optimized camera position. It is a
reconstruction consistency check, not surveyed absolute accuracy.

| Source suffix | Shots | Median distance (m) | 90th percentile (m) | Over 10 m | Maximum (m) |
| ------------- | ----: | ------------------: | ------------------: | --------: | ----------: |
| `1158_001`    |   684 |               0.678 |              32.928 |       182 |      55.489 |
| `1233_002`    |   728 |              24.945 |              44.573 |       594 |      77.190 |
| `1308_003`    |   515 |               6.744 |             227.359 |       235 |     490.950 |

The large differences span all three sources. The worst five cameras in `1308_003` occur in a
short sequence around 13:22 and differ from their input GPS by 462–491 m. These values, the
weak cross-date match, and the visible torn rows support a reconstruction geometry failure.
They do not prove whether false feature matches, input geotags, camera calibration, or another
step caused it.

## Disposition and evidence

Hold the July 27 combined orthomosaic from quality acceptance and public measurement use.
Preserve its source media, ODM workspace, COG, and catalog history. A guarded catalog update
should remove its raster data asset from the public map while leaving the record available for
review. That live update has **not** run because Kubernetes OIDC access has not recovered.
Inspect the matching graph and camera trajectories by source before a bounded reconstruction
trial. Compare any trial with the current COG and other dates at fixed landmarks and across all
four route boundaries before replacing a public asset.

The report data are under the July 27 published `derivatives/odm/` prefix. Its
`odm_report/stats.json` has SHA-256
`7ef8cfdd252e16fe8044a9cee58dde28336ef3e9987877bef81bc96a3984ec04`, and its `images.json` has
SHA-256 `5fd8761ca62ef5bb4dc3ec78f9921aa5f1b972385852e65716f59e9c02cb2022`. The
`odm_report/shots.geojson` SHA-256 is
`c6a26733b03a6dcc7bae44db8634489108902fc0ac1433a0874083cf7f9746f5`. The local
camera-displacement summary has SHA-256
`08e28a4bfbaf329be615b59ac293bdece39ef48521749ad42d63becfa52c9a55`; the script has SHA-256
`71558fa0f4731cd969f63468dbc74ce32da61c594a363d46c69cc65e2d70b3b1`. The ten-join contact sheet
has SHA-256 `0c9b203d9e04624bcbcd4877f6287c5c0e7034ecc594711c222c9afe5d2e83a8`. The five-date
comparison sheet has SHA-256
`975bde3621e49c7ae2a30b7d1f25931ddabde95afa29e1ff64c138b61045dc89`. The phase-screen JSON has
SHA-256 `d578d1bc56e6dae13b556cd742f233c29700c62f22a1c727ee2183c28eb054de`. All local evidence
is under `tmp/combined-mission-audit-20260925/`.
