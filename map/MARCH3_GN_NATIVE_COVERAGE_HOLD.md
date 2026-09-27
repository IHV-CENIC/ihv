# March 3 G+N raster coverage hold

The September 27 screen found few valid pixels in `derived-odm-202603031519-004`. The audit
read the COG alpha band. It counted pixel centers inside the live G and N boundaries. The live
boundaries matched the repo copy at SHA-256
`8fb667c3aed4cbfaa329d1cc36045107500e3764e6722354528176d31889ea65`. The COG ETag was
`"9fab1db8420acbb091d3af9d87431a16-628"`.

| Boundary | Native boundary pixels | Valid alpha pixels | Valid fraction |
| -------- | ---------------------: | -----------------: | -------------: |
| G        |            207,591,362 |         33,191,472 |         15.99% |
| N        |             90,339,160 |         89,823,137 |         99.43% |

The G count includes 39,040,115 pixels outside the COG grid. The first pass counted only G
pixels inside the grid and gave 19.69%. The full G boundary has 15.99% valid pixels. The pixel
counts give areas of about 48,619 m² for G and 21,158 m² for N. These agree with the polygon
areas. The counts show alpha coverage. They do not show row shape, band alignment, or ground
accuracy. The
[native audit evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/march3-gn-native-coverage-20260927/evidence.tgz)
has SHA-256 `0c32e993100a3bc90379de0b213261117eb94bb3c1144831927cdbceb2224be4`; S3 readback
matched.

The public item offered a G+N raster despite the large G gap. A guarded catalog update set the
dataset to `needs_review`, added a STAC quality hold, and removed the `data` asset. The public
item and search now show no raster asset. The source record and COG URL remain. The COG ETag is
unchanged. A second live check of the 50 completed entries found 46 public data assets, three
held items, one retired item, and 50 reachable COG URLs. The
[public hold evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/march3-gn-native-coverage-20260927/public-hold.tgz)
has SHA-256 `0f745e2a83cdb675d165273b82717779b7335e9acbe6c87b1e75ce3cb9845b6d`; S3 readback
matched.

Review N's rows and band alignment against its source images. If they pass, make an N clip with
its own identity and a native valid-pixel report. Keep G open for other source recovery or a
new capture.
