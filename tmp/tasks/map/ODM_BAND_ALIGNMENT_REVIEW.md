# June multispectral band alignment screen

On September 25, a read-only screen compared each spectral band with Red inside two public
orthomosaics: the June 17 joint Big 2–4 product and the June 1 separate Big 2 product. It used
the saved Big 2 landmark coordinates from `tmp/june17-comparison-20260923/anchor-centers.json`.
The contact sheet shows a structure and vineyard edges in the checked windows. HEAD requests
identified both current COG versions:

| Product       |   Size (bytes) | ETag                                      | Version                           |
| ------------- | -------------: | ----------------------------------------- | --------------------------------- |
| June 17 joint | 15,729,088,746 | `"3199fb11649bb92fe1b3a94bef832c54-3001"` | `bWaOgZcNiwMdnJ7j1pqDKVjtjk7O-m1` |
| June 1 Big 2  | 11,165,695,795 | `"7f7548669d82755ec625fc087cdc8226-2130"` | `7iJwTlL4rmpktZX9B83TG447.0US3sR` |

## Method

The first screen read five 40 m square windows at a 0.1 m grid. A second screen read 24 m
windows at a 0.04 m grid around the central structure and southeast vineyard edge. Both grids
used Red, Green, NIR, and RedEdge from each COG, plus the alpha mask. All checked windows had
full valid area. Spectral samples used bilinear resampling. Each valid band was stretched from
its 2nd to 98th percentile and locally contrast-adjusted. SIFT used a 0.7 nearest-neighbor
ratio. A partial affine fit used RANSAC with a three-pixel tolerance. A patch has enough
consistent matches when it has at least 12 inliers. At least half of its ratio matches must be
inliers. This rule does not set a publication accuracy threshold.

The table gives the number of supported patches and the range of their median matched-feature
distances. The distances compare bands inside one COG. They are not absolute map errors.

| Grid and product      | Red–Green           | Red–NIR             | Red–RedEdge         |
| --------------------- | ------------------- | ------------------- | ------------------- |
| 0.1 m, June 17 joint  | 5/5 (0.032–0.041 m) | 2/5 (0.047–0.073 m) | 5/5 (0.038–0.065 m) |
| 0.1 m, June 1 Big 2   | 5/5 (0.032–0.038 m) | 3/5 (0.037–0.049 m) | 5/5 (0.033–0.045 m) |
| 0.04 m, June 17 joint | 2/2 (0.016–0.020 m) | 1/2 (0.047 m)       | 2/2 (0.024–0.034 m) |
| 0.04 m, June 1 Big 2  | 2/2 (0.010–0.013 m) | 2/2 (0.029–0.041 m) | 2/2 (0.016–0.019 m) |

The central June 17 NIR patch had too few stable matches at 0.04 m. At the southeast edge, the
0.1 m June 17 Red-to-NIR screen gave a median east displacement of -0.047 m. The closer 0.04 m
screen gave +0.006 m in the same area. Window size, scale, and spectral scene differences can
change the selected features. This disagreement does not establish a persistent 5 cm shift.

The sampled structure and vineyard edges show local cross-band correspondence where the match
screen has support. They do not establish alignment across every row or all of Big 2–4. The two
products use different source captures and dates, so their comparison cannot isolate an ODM
setting or prove a quality improvement. Repeated vine rows can also produce ambiguous feature
matches. NIR remains unmeasured at several landmarks. Keep the quality-policy task open and
review native-resolution row geometry and more stable NIR targets before using band alignment
as a publication gate.

The
[evidence archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-band-alignment-20260925/evidence.tgz)
has SHA-256 `233cef7834021c53b98b168161554f489ebb92dd41a0ac24c57c91485f2368bd`. It contains the
scripts, input URLs and coordinates, complete measurements, COG identities, environment
versions, and contact sheet. S3 readback matched the local archive. The first incomplete upload
version and a superseded archive were removed; only the complete version remains at this key.
