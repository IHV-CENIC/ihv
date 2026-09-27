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
matched. The separate G source review below resolves the source-coverage question.

## Other March 3 G source coverage

The sorted G folders `DJI_202603031411_002` and `DJI_202603031447_003` are other native sources
from the same day. Their standalone public COGs do not cover the full G boundary. The already
published three-source `mission-2026-03-03-g-n-contribution-repair` COG includes those two sets
and `DJI_202603031519_004`. It supplies the missing G alpha coverage. The deployed boundary
GeoJSON matched the repo copy at SHA-256
`8fb667c3aed4cbfaa329d1cc36045107500e3764e6722354528176d31889ea65` during this review.

| March 3 raster        | Boundary | Native boundary pixels | Valid alpha pixels | Valid fraction |
| --------------------- | -------- | ---------------------: | -----------------: | -------------: |
| `1411_002` standalone | G        |            220,209,625 |        201,152,179 |         91.35% |
| `1447_003` standalone | G        |            231,399,697 |        216,378,326 |         93.51% |
| Three-source repair   | G        |            234,058,889 |        234,058,889 |           100% |
| Three-source repair   | N        |            101,857,215 |        101,188,445 |         99.34% |

Each count uses pixel centers on that COG's native grid. The grids differ, so the raw pixel
totals are not interchangeable. The two standalone G fractions fail the current 99% boundary
gate. Their catalog records were held without `data` assets during review, then retired as
described below. The source records and COG objects remain. The earlier held `1519_004` G+N
item's reason now states that its N-only visual product is published and its G scope remains
incomplete.

The three-source repair item remains published with its `data` asset. Its source metadata lists
2,465, 3,290, and 2,305 selected native images from `1411_002`, `1447_003`, and `1519_004`,
respectively. A public G NDVI tile returned HTTP 200 with 65,536 nontransparent pixels. Its
native alpha counts prove boundary coverage only. Cross-source row geometry, spectral
alignment, and absolute accuracy still need independent review before calling the repair a
verified quality improvement. The
[G source review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/march3-g-source-review-20260927/evidence.tgz)
has SHA-256 `b099a255d2150c26e4e81a8c2b0061cc359a09d5230691bcc51bbee969bfd252`; S3 readback
matched.

## Three-source visual review

The ODM report lists one component and 1,612 reconstructed spectral shots. It lists no ground
control points. Seven native RGB photos from five sites show vine rows that match the repair
COG after camera yaw is taken into account. The G overview and eight native patches show no
major row break at the sampled sites. A brighter area appears in eastern G. This screen does
not explain the color change or check every row.

All eight 1,024-pixel patches support matches from Red to each other spectral band. Each match
has at least 12 geometric inliers, with at least half of ratio matches inliers.

| Band pair   | Supported patches | Median matched distance |
| ----------- | ----------------: | ----------------------: |
| Red–Green   |               8/8 |           0.003–0.006 m |
| Red–NIR     |               8/8 |           0.008–0.016 m |
| Red–RedEdge |               8/8 |           0.007–0.027 m |

These band matches do not measure ground position. Four G windows also show differences between
Red pixels in the repair COG and the two G COGs:

| Other COG  | G windows | Median matched distance |
| ---------- | --------: | ----------------------: |
| `1411_002` |         4 |             0.25–0.51 m |
| `1447_003` |         4 |             0.08–0.15 m |

The western `1447_003` window has only 64.5% valid alpha. Three N windows differ by 0.15–0.24 m
between the N-only and repair COGs. The western N-only window is 90.1% valid; the repair window
is fully valid. The sampled G RGB photos report RTK fixed. Neither G COG has surveyed control,
so these differences cannot select the correct map position.

The live repair record and public STAC item now state `absolute_accuracy_status=unverified`.
They link the review and flag the relative position conflict. The full repair `data` asset
remains available for visual use. The N-only and repair views have distinct source and coverage
scopes. The
[optical review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/march3-repair-optical-20260927/evidence.tgz)
has SHA-256 `689db79007c2caadddedde661b55cc5f05441dcbd5a42777ca58f1bb8a932f88`; S3 readback
matched.

## Eastern G brightness check

Four 10 m G patches at one northing were sampled from the two standalone COGs and the repair
COG. All twelve patches have full valid alpha. The contact sheet uses one color stretch. It
shows the brighter eastern patch in all three products. The median NDVI values also show the
same local drop:

| COG        | Center NDVI | Bright east NDVI | Far east NDVI |
| ---------- | ----------: | ---------------: | ------------: |
| `1411_002` |        0.56 |             0.32 |          0.51 |
| `1447_003` |        0.57 |             0.32 |          0.52 |
| Repair     |        0.55 |             0.30 |          0.51 |

Median Red reflectance rises from 0.0085–0.0090 at the center to 0.0148–0.0149 at the bright
patch in all three COGs. The sampled change is not unique to the combined repair. These COGs
share camera sources and processing software, so this result does not identify a field,
lighting, or calibration cause. The
[brightness evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/march3-g-brightness-20260927/evidence.tgz)
has SHA-256 `546b5c1a343f7142880f9d7e6880e7fed54f2b5be8a6179561185569f2392b0d`; S3 readback
matched.

## Visual scope and partial G catalog retirement

The public G view is the three-source repair mosaic. It covers all native G boundary pixels and
has sampled row and band support. The N-only clip is the primary N view because it uses only
the physical `1519_004` source and keeps its northwest alpha gap visible. The repair mosaic
also covers N, but its N pixels differ from the N-only clip by 0.15–0.24 m at three sampled
sites. Both views are for visual use. Neither gives a verified ground position, and the
difference is not resolved by this scope decision. Surveyed control or another independent
position check is still needed before either view supports precise placement.

The `1411_002` and `1447_003` standalone G rasters cover only 91.35% and 93.51% of G. A guarded
retirement removed their held dataset records, public STAC items, and review rows. Neither had
dependent catalog assets, products, capture paths, or footprint rows. Their two physical source
records remain registered. All four checked COG objects, including the two retired views, had
the expected S3 size, ETag, and version before retirement. No COG object was deleted. Fresh
database readback has no retired view or review row. Public item requests return 404 for both;
public search returns the repair and N-only views with `data` assets. Retain the two standalone
COGs only while they are needed for the open position audit, then review their object
retention. The
[retirement evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/march3-g-view-retirement-20260927/evidence.tgz)
has SHA-256 `ca1df91befcb9c5219954803126c4a3b7cf53ced691fedbc50722dba38cecbea`; S3 readback
matched.
