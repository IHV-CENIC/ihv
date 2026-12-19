# July 24 P + Q private raster trial

The local trial started at 04:04 UTC on November 27. It uses the pinned ODM 3.6.2 image, the
verified RootDSP-SIFT solution, and all 1,520 spectral inputs. The container mounts the source
images read-only and writes to a separate workspace. ODM loaded the saved reconstruction,
tracks, features, and matches and began aligning the spectral bands.

The trial uses the configured high feature and point-cloud quality, three CPUs, and a 6 GiB
container limit. Its supervisor preserves 35 GiB of host disk space and records the container's
final state. The private raster still needs to finish before review.

The comparison uses the saved Block P extent, 20 cm grid, false-color bands, and display
stretch. Feeding it the original July 24 raster reproduced 463,818 valid cells with zero
change. The July 27 Big 3 control reproduced 473,260 valid cells and filled all 9,442 missing
cells in that crop. The private raster still needs its own coverage measurement and a visual
check of the central rows.

- [Trial receipt](field-local-private-status.json) and
  [container log](field-local-private-container.log)
- [Comparison script](compare-private-field-raster.py)
- [Original control](private-comparison-original-control.json) and
  [Big 3 control](private-comparison-big3-control.json)
