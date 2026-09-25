# Same-day M3M mission-continuation review

This is a source review, not an ODM processing approval. The September 17 coverage groups
measure a union within a boundary. They do not establish that the member folders form one
reconstruction session or that photographs overlap across folders.

The review uses
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/m3m-coverage-evidence-20260917.zip`
(SHA-256 `632da04f98e7b8f0bd101e8fa962f819c8f169fe8d7b1e5e13017be3006e3cfc`). Its
`coverage-input.json` lists native RGB image keys and segmented GPS convex hulls. For each
source, the first and last `D.JPG` filename timestamps define its observed image interval. Each
gap below is the next source's first image time minus the prior source's last image time. The
hull comparison uses UTM zone 10 north. It is GPS track evidence, not an optical footprint or a
valid-raster-pixel measurement.

| Date    | Consecutive source suffixes |  Image gap | GPS hull gap | GPS hull intersection |
| ------- | --------------------------- | ---------: | -----------: | --------------------: |
| May 27  | `1323_002` → `1338_003`     |     4m 26s |          0 m |             64,356 m² |
| May 27  | `1338_003` → `1416_004`     |    19m 49s |          0 m |              3,296 m² |
| May 27  | `1416_004` → `1438_005`     |     6m 53s |        398 m |                  0 m² |
| May 27  | `1438_005` → `1502_006`     |    11m 08s |        5.6 m |                  0 m² |
| May 27  | `1502_006` → `1529_007`     |     6m 41s |          0 m |             45,432 m² |
| June 22 | `1324_003` → `1353_004`     |     5m 17s |        0.6 m |                  0 m² |
| July 20 | `1325_004` → `1602_006`     | 2h 18m 28s |          0 m |             10,784 m² |

This first pass left optical overlap and capture settings unresolved. The `1416_004` to
`1438_005` transition crosses from Big 2 to Big 3 with a 398 m GPS hull gap. Big 3 to Big 4 has
nearby GPS hulls but no measured hull intersection. July 20 H2 revisits overlapping ground
after more than two hours. The native frame check below resolves these questions for the
sampled pairs.

## Native frame check on September 25

The current sorted copies supplied ten `Timestamp.MRK` files and 16 native RGB frames. Each
sampled frame has the same MD5 as its saved source inventory. A sorted S3 copy can have a new
multipart ETag, so the review compared the downloaded bytes with the original MD5. The saved
inventory also has all five bands for every indexed family in these ten sets.

| Date    | Set suffix | First and last RGB image time | Complete families |
| ------- | ---------- | ----------------------------- | ----------------: |
| May 27  | `1323_002` | 13:25:51–13:36:24             |           197/197 |
| May 27  | `1338_003` | 13:40:50–14:08:50             |           750/750 |
| May 27  | `1416_004` | 14:28:39–14:34:57             |           179/179 |
| May 27  | `1438_005` | 14:41:50–14:58:43             |           459/459 |
| May 27  | `1502_006` | 15:09:51–15:27:03             |           466/466 |
| May 27  | `1529_007` | 15:33:44–15:48:02             |           302/302 |
| June 22 | `1324_003` | 13:26:07–13:51:06             |           675/675 |
| June 22 | `1353_004` | 13:56:23–13:59:42             |             94/94 |
| July 20 | `1325_004` | 13:47:13–13:52:45             |           153/153 |
| July 20 | `1602_006` | 16:11:13–16:21:31             |           224/224 |

The optical check resized each sampled RGB frame to 1,320 by 989 pixels. It used SIFT features,
a 0.75 nearest-neighbor ratio, and a 4-pixel RANSAC homography threshold. The table gives
geometrically consistent matches, not a reconstruction or coverage result.

| Direct source link           | Inliers in sampled pair | Finding                                                                                                                                                                                                |
| ---------------------------- | ----------------------: | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| May `1323_002` → `1338_003`  |   7 and 10 in two pairs | Sampled first-set RGB pitch is −17°, versus about −90° in the second set. The near-identical GPS positions do not establish usable nadir overlap. Keep `1323_002` out of a joint nadir reconstruction. |
| May `1338_003` → `1416_004`  |                     609 | Strong direct image overlap at the source boundary. Keep the two-set joint review open for a complete native-header check.                                                                             |
| May `1416_004` → `1438_005`  |            None sampled | The closest retained camera positions are 414 m apart. Keep the Big 2 and Big 3 sessions separate.                                                                                                     |
| May `1438_005` → `1502_006`  | 132 and 43 in two pairs | Direct cross-boundary overlap exists, but it covers a narrow part of the frames. Sampled absolute camera heights differ by about 33 m. Keep joint processing on review hold.                           |
| May `1502_006` → `1529_007`  |                     645 | Strong direct Big 4 overlap. Keep the two-set joint review open for a complete native-header check.                                                                                                    |
| June `1324_003` → `1353_004` |                   1,393 | Strong direct overlap and close sampled camera heights. Keep the two-set joint review open for a complete native-header check.                                                                         |
| July `1325_004` → `1602_006` |                     278 | The images share ground, but the 2h 18m image gap separates survey sessions. Do not merge them.                                                                                                        |

The older May Big 2 coverage group includes `1323_002`. That group is an area estimate in the
move approval, not an approval for joint ODM processing. Recomputing its saved GPS footprints
without the oblique set gives 98.6153% estimated Big 2 coverage for `1338_003` plus `1416_004`;
the three-set estimate is 98.6193%. Neither figure is valid-raster-pixel coverage. Keep the
source folders distinct. Do not turn the old three-set label into a derived source or
processing group.

The
[native review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/mission-continuation-native-review-20260925/evidence.tgz)
has the sorted source keys, sample checksums, EXIF readings, marker files, optical scripts, and
results. Its SHA-256 is `3e79346b5cd08a3b51b8f8c72a82449c7c67f2da36cdcfd251009ff1d4ff788e`; an
S3 readback matched it. The sampled overlap supports the candidate links above. It does not
satisfy the repository's complete native-header and MRK registration gate for a new joint ODM
approval.

Before approving any new joint processing group, complete the inventory-bound native-header and
MRK registration review for each member. Record each member interval and a reason for each
direct link. Check reconstruction geometry where image overlap is narrow or camera height
changes. Do not infer a transitive group from a chain of weak links. Keep source folders and
full RGB and multispectral mosaics. Boundary-clipped views and final coverage from valid raster
pixels require published COGs; no GPS hull ratio closes those tasks.
