# July 24 P and Q private raster trial

The original July 24 raster covers 463,818 of 473,260 Block P cells on the
20 cm comparison grid. The first private raster covers 156,084 cells.
Coverage fell from 98.0% to 33.0%. The private raster lost 309,699 cells
covered by the original and added 1,965 cells. Keep this raster private.

The surviving central-east rows follow the July 27 control more closely.
Within that window, 96.7% of coherent valid samples match its row direction
within 20 degrees. The original had 73.1%. Only 19.7% of the window has
valid pixels in the private raster. The lower-middle control has no valid
pixels. Block Q coverage fell from 99.1% to 97.3%. The private raster lost
5,241 cells covered by the original and added 807 cells.

OpenMVS exhausted memory during full fusion. It retried with eight
subscenes. Two subscenes failed in fusion and one produced no usable point
cloud. The private raster used the five remaining scenes.

The smaller trial began at 06:09 UTC. It reuses 360 depth maps whose
SHA-256 values match the completed run. It uses a separate workspace,
read-only source images, the same image digest and a six-GiB memory limit.
The private stage reduces the OpenMVS tile area from 660,000 to 165,000.
OpenMVS split the parent scene into 27 subscenes and merged 26 point clouds.
The remaining scene produced zero points. Statistical filtering of the
merged cloud exhausted the six-GiB limit. The run produced no raster.

The same filter passed on the largest retained tile with a peak of about
770 MiB. A private trial applies it to all 26 tiles and checks the merged
vertex count. The source tiles are read-only. The next raster still needs
the P and Q coverage and row checks.

- [Block P cover counts](private-block-p-tiled-comparison.json)
- [Block P comparison image](private-block-p-tiled-comparison.png)
- [Block P row measurements](private-block-p-tiled-row-direction.json)
- [Block Q comparison](block-q-private-comparison.json)
- [Smaller trial status](field-small-tile-status.json)
- [Smaller trial comparison status](small-tile-comparison-status.json)
- [Single-tile filter log](small-tile-plan/filter-pilot/container.log)
- [Per-tile batch log](small-tile-plan/filter-all/container.log)
