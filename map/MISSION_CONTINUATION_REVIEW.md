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

The first and last May 27 pairs warrant image-overlap and capture-setting review. The
`1416_004` to `1438_005` transition crosses from Big 2 to Big 3 with a 398 m GPS hull gap; it
must not join a processing group through a chain of same-day neighbors. Big 3 to Big 4 has
nearby GPS hulls but no measured hull intersection. The June 22 pair also needs actual image
overlap evidence. July 20 H2 revisits overlapping ground after more than two hours; its two
surveys remain separate unless flight-log and image evidence establishes one continuous
session. These are review dispositions, not final group decisions.

Before approving any joint processing group, inspect native image or flight-log start/end
times, direct image overlap at each proposed member boundary, camera model, dimensions, gimbal
pitch, band completeness, and compatible capture settings. Record each member interval and a
reason for each direct link. Do not infer a transitive group from a chain of weak links. Keep
source folders and full RGB and multispectral mosaics. Boundary-clipped views and final
coverage from valid raster pixels require published COGs; no GPS hull ratio closes those tasks.
