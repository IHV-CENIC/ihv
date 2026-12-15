# Media sidecar findings

The Mac archive watchdog's `media-sidecars` check reads this file. The table lists each sidecar
that we know has no media in its own folder. The check fails on a finding that the table does
not list, so a new loss never hides behind an old one.

A sidecar is a DJI `.SRT` track, an Insta360 `.lrv` preview, or an `.xmp` file. A `missing`
sidecar has no media in any of the three trees that Nextcloud syncs: the NVMe and external
`IHV-UPLOAD` trees and the external `IHV` tree. A `split` sidecar has its media in another
folder. Each path starts with its tree name, and both `IHV-UPLOAD` trees use the same paths.

To record a new finding, add a row with the finding, the path in backticks, and a note. When a
finding is resolved, remove its row. The check reports rows whose finding it no longer sees.

The first audit found these 11 on December 14.
[Loss record](../../tmp/tasks/dev/pass6-followups-1213/mac/nextcloud-originals-1214.md)

| Finding | Sidecar                                                                                            | Note                                                                  |
| ------- | -------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| missing | `IHV-UPLOAD/_unsorted/M3M/DJI_202603251241_001/DJI_20260325124259_0001_D_point0.SRT`               | March 25 DJI video, lost.                                             |
| missing | `IHV-UPLOAD/_unsorted/M3M/DJI_202603251254_002/DJI_20260325125705_0001_D_point0.SRT`               | March 25 DJI video, lost. Only Nextcloud chunks remain.               |
| missing | `IHV-UPLOAD/_unsorted/M3M/DJI_202606261243_006/DJI_20260626130340_0003_F_point218.SRT`             | June 26 DJI video, lost. Only Nextcloud chunks remain.                |
| missing | `IHV/SORTED/UGCS/Ca-Cc/2026-06-26/m3m/DJI_202606261026_001/DJI_20260626104359_0003_F_point182.SRT` | June 26 DJI video, lost. Only Nextcloud chunks remain.                |
| missing | `IHV/SORTED/UGCS/Ca-Cc/2026-06-26/m3m/DJI_202606261057_002/DJI_20260626112237_0004_F_point533.SRT` | June 26 DJI video, lost. Only Nextcloud chunks remain.                |
| missing | `IHV-UPLOAD/_unsorted/NO_GPS/2026-08-18/glasses/video-6388_singular_display.xmp`                   | August 18 glasses video, lost.                                        |
| missing | `IHV-UPLOAD/_unsorted/NO_GPS/2026-08-18/glasses/od_photo-5630_singular_display_fullPicture.xmp`    | August 18 glasses photo. Not yet investigated.                        |
| missing | `IHV-UPLOAD/_misc/pics/IMG_2701.xmp`                                                               | Phone photo. Not yet investigated.                                    |
| split   | `IHV-UPLOAD/_quarantine/I360/LRV_20260107_120100_01_022.lrv`                                       | Video in `IHV/SORTED/BLOCKS/H5/2026-01-07/i360/20260107_120100_022/`. |
| split   | `IHV-UPLOAD/_quarantine/I360/LRV_20260107_120100_01_023.lrv`                                       | Video in `IHV/SORTED/BLOCKS/H5/2026-01-07/i360/20260107_120100_023/`. |
| split   | `IHV-UPLOAD/_quarantine/I360/LRV_20260314_162009_01_007.lrv`                                       | Video in `IHV/SORTED/BLOCKS/H5/2026-03-14/i360/20260314_162009_007/`. |
