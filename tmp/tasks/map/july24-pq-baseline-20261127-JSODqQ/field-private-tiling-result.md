# July 24 P and Q private raster trial

The original July 24 raster covers 463,818 of 473,260 Block P cells on the 20 cm comparison
grid. The first private raster covers 156,084 cells. Coverage fell from 98.0% to 33.0%. The
private raster lost 309,699 cells covered by the original and added 1,965 cells. Keep this
raster private.

The surviving central-east rows follow the July 27 control more closely. Within that window,
96.7% of coherent valid samples match its row direction within 20 degrees. The original had
73.1%. Only 19.7% of the window has valid pixels in the private raster. The lower-middle
control has no valid pixels. Block Q coverage fell from 99.1% to 97.3%. The private raster lost
5,241 cells covered by the original and added 807 cells.

OpenMVS exhausted memory during full fusion. It retried with eight subscenes. Two subscenes
failed in fusion and one produced no usable point cloud. The private raster used the five
remaining scenes.

The smaller trial began at 06:09 UTC. It reuses 360 depth maps whose SHA-256 values match the
completed run. It uses a separate workspace, read-only source images, the same image digest and
a six-GiB memory limit. The private stage reduces the OpenMVS tile area from 660,000 to
165,000. OpenMVS split the parent scene into 27 subscenes and merged 26 point clouds. The
remaining scene produced zero points. Statistical filtering of the merged cloud exhausted the
six-GiB limit. The run produced no raster.

The same filter passed on the largest retained tile with a peak of about 770 MiB. Per-tile
filtering passed on all 26 retained clouds. The merged cloud contains 82,134,247 vertices. A
six-GiB render finished meshing and exhausted memory during texturing. The seven-GiB retry
reused the same mesh and produced a four-band raster.

## Seven-GiB raster comparison

The private raster covers 97.78% of Block P and 99.80% of Block Q. The original covers 98.00%
and 99.13%. Block P lost 3,935 previously covered cells and gained 2,848. Its largest connected
loss covers 54.76 m². Block Q lost 481 cells and gained 2,118.

The central-west and central-east rows in Block P now match the July 27 row direction within 20
degrees for 95.1% and 95.9% of coherent samples. The original measured 79.8% and 73.1%. The
south window showed little change. Both visual comparisons show localized smearing and row
bends. The candidate stays private for further visual qualification.

- [Block P cover counts](private-block-p-tiled-comparison.json)
- [Block P comparison image](private-block-p-tiled-comparison.png)
- [Block P row measurements](private-block-p-tiled-row-direction.json)
- [Block Q comparison](block-q-private-comparison.json)
- [Smaller trial status](field-small-tile-status.json)
- [Smaller trial comparison status](small-tile-comparison-status.json)
- [Single-tile filter log](small-tile-plan/filter-pilot/container.log)
- [Per-tile batch log](small-tile-plan/filter-all/container.log)
- [Verified seven-GiB raster](field-texture-retry-status.json)
- [Block P comparison image](texture-retry-block-p-comparison.png)
- [Block Q comparison image](texture-retry-block-q-visual.png)
- [Block P row measurements](texture-retry-block-p-row-direction.json)
- [Coverage loss geometry](texture-retry-coverage-loss-geometry.json)
