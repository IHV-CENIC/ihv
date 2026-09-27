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

## N-only visual product

The N clip passed a source-photo and native-band review. Three RGB source photos near the
northwest, center, and southeast match the row layout in the mosaic. Six native COG patches
show continuous rows. Red–Green and Red–NIR feature matches have support in all six patches;
Red–RedEdge has support in five. The remaining north RedEdge patch has too few stable matches
for a numeric result. No N row is empty. The 516,023 missing N pixels lie mainly near the
northwest edge; the gap remains visible in the product.

The 461 source RGB headers match the saved ODM RGB filename list. They report 299 RTK fixed and
162 RTK float solutions. Correction age exceeds 10 seconds in 249 photos and reaches 500.6
seconds. The fixed-to-float change starts at photo `0300`; adjacent camera steps remain
continuous and the reviewed rows show no gross break. This supports visual use only. There are
no surveyed checkpoints, so absolute accuracy remains unverified.

The new product `derived-odm-n-202603031519-004` uses the live N boundary and links to the one
physical `DJI_202603031519_004` source. Its
[N-only COG](https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/BLOCKS/N/2026-03-03/m3m/DJI_202603031519_004/odm_orthophoto.cog.tif)
has 89,823,137 valid alpha pixels among 90,339,160 N pixels, or 99.43%. It has five bands,
their Red, Green, NIR, and RedEdge names, alpha, and COG layout. Its 1,834,808,634 S3 bytes
passed a full readback SHA-256 match at
`b494ad31540cb03e351b5781b00f7be53be6c921bef9189a90a3894ddb8346a9`. Six native patches match
all five source bands, and no valid alpha lies outside N. A public NDVI tile has 37,858
nontransparent pixels.

The live database and public STAC item show the N product with one `data` asset, N geometry,
the physical source ID, and `absolute_accuracy_status=unverified`. Public item and search
requests both returned it. The combined G+N item still has no raster asset. The
[N publication evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/march3-n-publication-20260927/evidence.tgz)
has SHA-256 `de2342ea2568249f368c0c644b97bd3d71bd70c745ef03ada24fa30656fb89eb`; S3 readback
matched. G remains open for another source or a new capture.
