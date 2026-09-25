# M3M processing-hold source paths

On September 25, a read-only Mac Studio S3 listing located the 21 processing holds in
`m3m-accept-all-20260920/accepted.json`. Eighteen sources are now under `IHV/SORTED/`. Three
remain under `IHV_UPLOAD/_unsorted/M3M/`. The acceptance file keeps the old unsorted source
prefixes for all 21. Use the current paths below for later review. These processing holds are
separate from the 21-set deferred final move queue.

The audit compared each current relative filename and size with the saved acceptance inventory.
At the time of that scan, all 13,217 objects and 485,759,944,153 bytes matched. This includes
the 12,632 nested extracted frames in the May 25 Big 3 source. The check did not compare ETags
or full file bytes. It does not approve a move or an ODM run.

Append each set name to its listed location to get the current source prefix.

| Set                    | Location before set name                   | State    | Objects |
| ---------------------- | ------------------------------------------ | -------- | ------: |
| `DJI_202603251241_001` | `IHV_UPLOAD/_unsorted/M3M`                 | Unsorted |     153 |
| `DJI_202603251254_002` | `IHV_UPLOAD/_unsorted/M3M`                 | Unsorted |     155 |
| `DJI_202605251334_004` | `IHV/SORTED/UGCS/Big-3/2026-05-25/m3m`     | Sorted   |  12,647 |
| `DJI_202605291338_005` | `IHV_UPLOAD/_unsorted/M3M`                 | Unsorted |      16 |
| `DJI_202605291411_006` | `IHV/SORTED/BLOCKS/Cb/2026-05-29/m3m`      | Sorted   |      12 |
| `DJI_202606021411_001` | `IHV/SORTED/BLOCKS/Cb/2026-06-02/m3m`      | Sorted   |      16 |
| `DJI_202606031141_001` | `IHV/SORTED/BLOCKS/Ca/2026-06-03/m3m`      | Sorted   |      14 |
| `DJI_202606031209_002` | `IHV/SORTED/BLOCKS/B-North/2026-06-03/m3m` | Sorted   |      10 |
| `DJI_202607131232_005` | `IHV/SORTED/BLOCKS/B-North/2026-07-13/m3m` | Sorted   |       4 |
| `DJI_202607141110_001` | `IHV/SORTED/UGCS/Ca-Cc/2026-07-14/m3m`     | Sorted   |      20 |
| `DJI_202607141141_002` | `IHV/SORTED/UGCS/Ca-Cc/2026-07-14/m3m`     | Sorted   |      16 |
| `DJI_202607141211_003` | `IHV/SORTED/BLOCKS/B-North/2026-07-14/m3m` | Sorted   |      16 |
| `DJI_202607141241_004` | `IHV/SORTED/BLOCKS/P/2026-07-14/m3m`       | Sorted   |      12 |
| `DJI_202607141301_005` | `IHV/SORTED/BLOCKS/F/2026-07-14/m3m`       | Sorted   |      12 |
| `DJI_202607231342_008` | `IHV/SORTED/BLOCKS/B-North/2026-07-23/m3m` | Sorted   |      20 |
| `DJI_202607231420_009` | `IHV/SORTED/BLOCKS/B-North/2026-07-23/m3m` | Sorted   |      12 |
| `DJI_202607231448_010` | `IHV/SORTED/BLOCKS/Ca/2026-07-23/m3m`      | Sorted   |      20 |
| `DJI_202607231521_011` | `IHV/SORTED/BLOCKS/Ca/2026-07-23/m3m`      | Sorted   |       4 |
| `DJI_202607301208_001` | `IHV/SORTED/UGCS/Ca-Cc/2026-07-30/m3m`     | Sorted   |      20 |
| `DJI_202607301248_002` | `IHV/SORTED/UGCS/Ca-Cc/2026-07-30/m3m`     | Sorted   |      20 |
| `DJI_202607301322_003` | `IHV/SORTED/UGCS/Ca-Cc/2026-07-30/m3m`     | Sorted   |      16 |

## July 30 transfer-fragment cleanup

Two sorted July 30 sets each contained an exact Nextcloud `-chunking-...-4-0` transport
fragment beside a complete F video with the same base name. On September 25, the Mac Studio
compared every byte of each 1,073,741,824-byte fragment against the beginning of its complete
video. `ffprobe` reads the complete videos as 421.588 and 421.321 seconds, respectively. Local
full-file MD5 digests matched the current S3 object hashes for both the fragments and complete
videos. S3 bucket versioning was enabled. The fragments were removed from both the Studio and
current S3 inventory under the local media-tree lock and shared S3 inventory lock. An
independent S3 HEAD and local path check then found both complete videos present and both
fragments absent.

| Set                    | Fragment MD5                       | Complete video MD5                 |
| ---------------------- | ---------------------------------- | ---------------------------------- |
| `DJI_202607301208_001` | `18f71263d57c50c66fe2ae6890c9e148` | `161ed88dafeae82b0b601fddc2f69f59` |
| `DJI_202607301322_003` | `93248585ebc9975fd5a9d170411ca681` | `79844e1ac1fc2bff37f2daa3ef5ffcb5` |

Accounting for these two removals, the current inventory has 13,215 objects and 483,612,460,505
bytes. The saved acceptance inventory and local audit record below describe the earlier state;
they are historical evidence, not aliases for the deleted fragments. Both sets remain on their
video frame-extraction holds.

The local audit record is `tmp/processing-hold-source-audit-20260925.json` (SHA-256
`968bfe39927078de76cbf5fbe325e3d8bca643d33ce7b4d4c3074a85094771c6`). Its comparison input is
`tmp/sorting-accept-all-20260920/accepted.json` (SHA-256
`d32ffeb527d944d20c75f1a4d155267b2419e8373b17c2564ffde75432a064ea`).

Before a held source enters processing or a future move batch, recheck its exact current keys,
sizes, and ETags under the shared inventory lock. Resolve its recorded source or
frame-extraction hold independently. Do not reuse an old unsorted prefix as an alias.
