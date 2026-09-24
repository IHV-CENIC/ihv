# July 3 P ODM geometry hold

## Saved reconstruction

The September 19 ODM Job `map-odm-drone-multispectral-20260703-p-m3m-2026-07-03--7270f32b` was
killed while rendering its orthophoto with a 160 GiB memory limit. Its checkpoint remains on
the `map-direct-odm-scratch` volume. That attempt published no July 3 P orthophoto.

The checkpoint has 381 reconstructed camera positions and 312,118 sparse points. The source has
1,905 native images: 381 complete five-band families with known ODM pitch of 0 or 0.1 degrees.
The four other source objects are flight logs. The current unsorted S3 source still has all
1,905 images, totaling 18,982,330,368 bytes, which matches the approved batch record.

The cameras span about 268 × 231 m. The sparse points reach 730 km horizontally from the median
camera position and 643 km below local zero; 186 lie more than 1 km away, including 23 more
than 10 km away. The saved 2.5D terrain mesh spans about 2,162 × 665 m and reaches 719 m below
local zero. The isolated check in `tmp/july3-p-20260924/mesh_gate.py` fails twice because
127,418 of 200,585 terrain vertices (63.52%) lie outside a box extending 100 m beyond every
saved camera position. That geometry can explain the large render memory demand. It does not
prove that geometry was the only cause of the OOM.

## Trial boundary and review

The candidate box in UTM zone 10N is `[508552.783, 4256860.434, 509020.582, 4257291.448]`. It
contains every saved camera position. The current PostGIS `vineyard_block:p` polygon has a
projected extent of `[508775.292, 4256992.012, 508927.005, 4257192.203]`, fully within the
candidate box. A trial with this bound would omit 912 of 312,118 saved sparse points. Those
counts describe old outputs; they do not establish a safe universal outlier threshold.

Run a separate ODM trial with all 1,905 native images, the pinned parser and camera
calibration, `--skip-3dmodel`, and the reviewed boundary. Keep trial output outside the
published ODM path. Compare camera retention, terrain extent, valid P-block pixels, row shape,
and band alignment before any COG or catalog update. Preserve the original checkpoint and
source files.

## Bounded trial launch

Job `map-odm-july3-p-boundary-trial-20260924` started on September 24. It reads all 1,905
source images into local disk. It uses ODM 3.6.2, the reviewed bound, and `--skip-3dmodel`. The
GeoJSON SHA-256 is `3ef73f2f0260f56eceb8d5f695bb567057dc439c1c1186c5bcdbbc3d272d5b42`.

The Job asks for 32 CPUs, 320 GiB of memory, and 177 GiB of local disk. Before the copy, it
checks for 256 GiB of free space on the node. It has its own batch label. The controller does
not manage it. On success, it sends output only to
`IHV/PUBLISHED/BLOCKS/P/2026-07-03/m3m/m3m-2026-07-03-p/derivatives/odm-trials/map-odm-july3-p-boundary-trial-20260924/`.
On failure, it sends output to the matching `odm-checkpoints/` trial path. The Job was first
stored with `suspend: true`. It was then started after checks of the source count, bound, and
output path.

## Bounded trial result

The Job completed on September 24 and verified its isolated S3 upload. Its 3,237 objects total
51,782,782,400 bytes. The five-band float32 orthophoto is 33,863 by 29,848 pixels. Its UTM zone
10N pixel size is about 8.416 mm. S3 reports 7,826,367,286 bytes for that TIFF. Its ETag is
`"6981bc981b9964a2374fed29ac4ef296-1493"`, and its LastModified time is `2026-09-24T12:15:42Z`.
These values identify the isolated trial.

OpenSfM kept 380 of 381 camera positions in one component. Its mean reprojection error is 0.662
pixel. The new terrain mesh has 199,824 vertices and 399,007 faces. The point cloud spans about
292 by 257 m. The old terrain mesh spanned 2,162 by 665 m. The new height range is -17.672 to
30.312 m. The trial removed the old large outliers. This range alone does not prove elevation
accuracy.

The full raster audit Job `map-odm-july3-p-raster-audit-20260924` used the live P boundary. It
found 266,551,793 valid pixels out of 267,259,247 P pixels, or **99.735% valid P area**. Every
valid P pixel has finite, nonzero values in all four spectral bands. All 23,787 rows crossing P
have valid pixels. The tenth-percentile and median row coverage are both 100%. All nine review
objects passed the S3 download check. The audit code, output, and band previews are under
`tmp/july3-p-20260924/trial-audit/` and the separate `derivatives/odm-reviews/` S3 prefix.

The four previews show continuous vineyard rows across P. They show none of the broad internal
smear seen in the July 24 F trial. In 32 interior preview patches, all three band pairs match
green best at zero shift within a two-pixel search. Each patch measures 128 pixels square.

We read five 512-pixel native GeoTIFF windows from the tiled S3 object. All pixels in these
windows have valid band data. Red edges match green at zero shift. The NIR and red-edge best
shifts are at most one native pixel in either direction within a 12-pixel search. These checks
found no large band offset in the sampled P regions. They cannot prove alignment at every
pixel. The scripts and JSON results are in `tmp/july3-p-20260924/trial-audit/`.

## Publication and lineage

The canonical COG Job `map-cog-drone-multispectral-20260703-p-m3m-2026-07-03--7270f32b`
completed on September 24. It converted the isolated trial TIFF to a 10,477,766,985-byte COG at
`s3://ihv-cenic/IHV/PUBLISHED/COG/BLOCKS/P/2026-07-03/m3m/m3m-2026-07-03-p/odm_orthophoto.cog.tif`.
A public range request returned 206 and `bytes 0-16383/10477766985`. TiTiler and GDAL read the
public COG, and a rendered preview still shows continuous rows. The original checkpoint and
trial output remain separate.

The original batch plan incorrectly used the GPS coverage of `DJI_202607031323_006` for the
actual 1,905-image source `DJI_202607031213_003`. It also described an empty sorted parent as
the source. All 1,909 objects of the actual unsorted source matched the reviewed names, sizes,
and ETags. The corrected plan records its individual 98.714% GPS track estimate and points the
product at that source. It removes the empty sorted alias and planned vegetation links. The
corrected plan SHA-256 is `892a88ec43ba8e34b759773723d9176ec38110a8b99f6080fd420b372f97a81d`.
Its plan, source readback, COG verification, raster and band reviews, and catalog registration
are under
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/ortho-completion-20260918/corrections/`
with stem `p-coverage-lineage-20260924-v2`.

The live catalog now has one record for the actual unsorted source and one derived P COG
record. Their storage prefixes point to the actual source and public COG parent. The batch
manifest marks P completed, keeps the original plan and quality hold in its recovery history,
and links the corrected plan and quality review. Local and S3 approval files matched after the
controller advanced another cycle. The catalog source count and size describe the 1,905
selected images; four flight logs also remain under its storage prefix. No source files were
moved or duplicated.

The corrected product plan omits `ihv_storage_prefix`. Catalog registration now derives that
field from the published COG's S3 parent when a product omits it. This keeps later
registrations from inventing a sorted storage prefix for the derived COG. Registration also
rejects a declared prefix that does not contain the COG before it writes a source record.
