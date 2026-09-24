# July 3 P ODM geometry hold

## Saved reconstruction

The September 19 ODM Job `map-odm-drone-multispectral-20260703-p-m3m-2026-07-03--7270f32b` was
killed while rendering its orthophoto with a 160 GiB memory limit. Its checkpoint remains on
the `map-direct-odm-scratch` volume. No July 3 P orthophoto was published.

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

## Bounded trial in progress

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

The trial is running. Its geometry and image quality still need review.
