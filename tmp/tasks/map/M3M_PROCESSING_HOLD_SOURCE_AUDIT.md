# M3M processing-hold source paths

On September 25, a read-only Mac Studio S3 listing located the 21 processing holds in
`m3m-accept-all-20260920/accepted.json`. Eighteen sources are now under `IHV/SORTED/`. Three
remain under `IHV_UPLOAD/_unsorted/M3M/`. The acceptance file keeps the old unsorted source
prefixes for all 21. Use the current paths below for later review. These processing holds are
separate from the completed September 18 move queue. See
[DEFERRED_M3M_MOVE_RECONCILIATION.md](DEFERRED_M3M_MOVE_RECONCILIATION.md).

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

## July 13 B North video source review

September 28 decision: The paired video is oblique (reported gimbal pitch about −45°). Exclude
it and frames extracted from it from orthomosaic processing under `ODM_QUALITY.md`. The held
ODX rasters below are diagnostic evidence only; do not retry, mask, publish, or count them as
coverage. Keep the original video and its catalog record for context. The historical processing
hold remains recorded until the source-selection state is reconciled; it is not permission to
submit another raster Job.

On September 27, the sorted `DJI_202607131232_005` folder held one paired D/F video and two SRT
files. All four current object sizes matched the saved acceptance inventory. The two current
MP4 ETags differ from their old unsorted ETags after the copy. Both SRT ETags still match. This
comparison does not establish full video byte identity with the old location.

The down-camera SRT has 7,889 GPS samples: 6,784 in B North, 358 in B South, and 747 outside
the blocks. The front-camera SRT has 7,900 samples and agrees on the route. Both match their
video durations within one second. The reported gimbal pitch stays between −45° and −44.9°; no
sample is at or below −80°. Three extracted frames from each MP4 show vineyard footage. The
down camera shows RGB; the front camera shows false color. The nearest SRT aircraft sample for
each requested frame time is within 0.02 seconds. Those links used requested times, not the
selected source-frame times checked below. The extracted JPEGs do not contain GPS tags.

The live source and public STAC item `drone-rgb-video-20260713-mixed-dji-202607131232-005-0001`
now hold both videos, both SRTs, and the reviewed aircraft path. The item has no single block
ID. B North and B South STAC bounding-box searches both find it. This is video context, not a
viewed-ground footprint or an orthomosaic. The processing hold remains open for a bounded
down-camera RGB frame trial with SRT poses, overlap checks, and valid-raster-pixel review. Do
not count this source as a published mosaic.

The
[source review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july13-bnorth-video-scope-20260927/source-evidence.tgz)
has SHA-256 `d3819dc61c95fb90a1dbcf4aa295f622beb35701b10706763ac7b4a56b9af150`. The
[catalog evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july13-bnorth-video-scope-20260927/catalog-evidence.tgz)
has SHA-256 `35ad0755f0159657939bd1599aca005bbb55d531853ce0e794a80e8ad0c869fc`. Both archives
passed S3 readback. The catalog evidence includes the rollback simulation script, live record
and STAC readbacks, public item and searches, and frame-to-SRT sample links.

### Bounded RGB frame preflight

On September 27, an exact-version download of the D video matched the current S3 version
`kSdO9ufxoRYIwzckftO96XqdbRok-22` and its 2,352,331,387-byte size. Its full SHA-256 is
`c02abe76b5a468f5f4b65af4ec16a0c6731b9e15199f61fb49498c7afc9a4826`. This is a hash of the
current D video, not a comparison with the old unsorted copy. The trial extracted five
12-second windows at 1 frame per second and two of those windows at 3 frames per second. All
132 JPEGs have saved hashes. Their post-filter presentation times match the requested times;
the selected source-frame times differ as measured below. The original nearest D SRT links were
within 0.05 seconds of the requested times. The JPEGs themselves remain ungeotagged.

At 1 fps, the first and fifth windows have median adjacent-pair inlier counts of 4 and 0. The
second and fourth windows each have a median of 17. This spacing is not reliable across the
route. At 3 fps, the second and fourth windows have at least 181 and 173 RANSAC inliers per
adjacent pair. Their minimum projected image overlap is 61.0% and 60.9%. Their maximum median
inlier reprojection errors are 0.61 and 0.64 pixels. These are local image matches, not map
coverage.

An isolated COLMAP sparse trial on the second 3 fps window registered all 36 frames. It has
6,501 sparse points and 0.348-pixel mean reprojection error. After a free scale and rotation
fit, its camera path agrees with the nominal-time SRT aircraft path at 0.278 m horizontal RMS.
All sparse points fall below the median camera altitude, with a 9.73 m median separation. The
path fit is a diagnostic on the same SRT data, not an independent accuracy check. The fitted
focal length is 917 pixels from a 640-pixel prior, so camera calibration needs review before a
dense or mapped product.

The
[raster preflight evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july13-bnorth-video-scope-20260927/raster-preflight-evidence.tgz)
has SHA-256 `bcf6f8393e0b95aad2d7bd13ea5e738c216acb3c884a03c6459fc0724a208a14`; S3 readback
matched. It includes the sampled JPEGs, SRT, frame links, feature and sparse-model reports,
scripts, and COLMAP model. This preflight admitted only an isolated local dense trial. The July
13 processing hold remained open.

### Held dense RGB trial

An isolated local ODX 3.7.4 trial used 36 JPEG copies from the second 3 fps window. EXIF
positions and altitudes match the original nominal-time SRT links. The derived
`DateTimeOriginal` tags use the SRT local clock without a verified UTC offset; they cannot
support an absolute time claim. The trial used image digest
`sha256:4df28671ca791e6867bfbf3fae2510268dbffe2112fce55958f0047b52dc9f6a` and kept its output
outside the public catalog.

ODX reconstructed all 36 frames and 19,738 sparse points, with 0.182-pixel mean reprojection
error. Its dense and 2.5D stages completed. The held 1,245 × 3,602 RGBA COG is in EPSG:32610
and has an explicit alpha mask. At its native grid, 2,896,819 valid pixels lie inside B North;
none lie outside. This is 2,606.44 m², or 9.10% of the B North boundary area. The COG SHA-256
is `f84772c77b81163150f248fbb8e09270771de63d2d5852906e6ed275d2ce210e`. These pixel counts
describe the held trial, not accepted coverage.

The preview shows recognizable central vine rows but torn, stretched margins and warped lower
texture. A 3 m ODX crop retry could not calculate crop bounds and produced the same COG hash.
Separate 2 m and 3 m alpha-edge previews keep 2,149,719 and 1,841,680 pixels, respectively;
they remove many edge fragments but leave lower texture warp. The two previews are inspection
artifacts, not replacement rasters. The ODX camera fit also differs from the separate COLMAP
fit, and neither has an independent surveyed check. Keep this partial product unpublished.

The
[held raster trial evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july13-bnorth-video-scope-20260927/raster-trial-evidence.tgz)
has SHA-256 `7dfa5633fde304386b39c6ceb2fea66ed2c86ab204a3f24dff0379ec5974a380`; S3 readback
matched. It contains the geotagged trial inputs and manifest, COG, report, mesh, point cloud,
previews, logs, and native-pixel review.

### Native-resolution trial and independent-image comparison

A second isolated trial used the same 36 D-video presentation times at the source's native
1,920 × 1,080 resolution. Its EXIF positions and altitudes again came from nominal-time SRT
aircraft samples. The same ODX image and processing options reconstructed all 36 frames, with
19,773 sparse points and 0.348-pixel mean reprojection error. Dense and 2.5D processing
completed. Its held 1,138 × 3,602 RGBA COG in EPSG:32610 has SHA-256
`2a232cbe0bee6b90e5efe50c0740348c3d02d277bbf8abc085e9a3cae9e53e31`. At its native grid,
2,883,603 valid pixels lie inside B North and none outside: 2,595.24 m², or 9.06% of the block
area. These counts do not establish accepted coverage.

The native-resolution preview still shows torn margins and lower texture warp, though central
vine rows are visible. More source pixels did not clear the publication hold. A July 24 public
B North multispectral COG was rendered on the same map grid for an independent visual
comparison. Cross-date feature matching produced only seven RANSAC inliers, too few to measure
row placement or absolute alignment reliably. Neither trial has surveyed accuracy evidence.

The
[native-resolution trial evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july13-bnorth-video-scope-20260927/fullres-trial-evidence.tgz)
has SHA-256 `9f73361393a4c5982b9bcb9e90fadbdd227bc23f914179eb0b81759f7a784953`; S3 readback
matched. It contains the geotagged inputs, manifest, COG, report, point cloud, mesh, logs,
pixel audit, and cross-date preview and match report. The original MP4 remains at its recorded
source location, with its full hash above. Review camera calibration and geometry against
independent control or a capture with better overlap. Test a bounded quality mask only after
row placement is verified, and remeasure native valid pixels. Keep the July 13 processing hold
open and both trials unpublished.

### Adjacent-pass geometry screen

The 36-frame native-resolution trial follows a 93.47 m line with a maximum 0.067 m cross-line
deviation in the linked SRT aircraft positions. Its travel bearing is about 186°, and the
gimbal yaw is about 186° with a −45° pitch. All trial cameras therefore look roughly along the
same flight line. This geometry gives no cross-track camera baseline within the trial. It is a
reason to test other views, not proof of the cause of the torn raster.

Two adjacent return intervals, 13–25 and 82–94 seconds, put aircraft positions about 11 m from
that trial line and face roughly the opposite way. We sampled each interval at 3 fps and 960 ×
540 pixels. For each trial frame, we tested up to five nearest return frames within 15 m after
rotating the return view by 180°. Among 174 and 176 tested pairs, the strongest homographies
have five and four inliers. The sampled views show vineyard rows, but neither interval supplies
a reliable shared-point link to the trial. Aircraft distance does not measure optical overlap,
and this screen does not rule out other video intervals.

Keep both partial rasters unpublished. Find a return or crossing view with verified shared
points, or obtain a capture with better cross-track overlap. Verify camera calibration and row
placement against independent control before testing a quality mask and remeasuring native
valid pixels. The
[adjacent-pass evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july13-bnorth-video-scope-20260927/adjacent-pass-evidence.tgz)
contains the 72 new frames, their hashes, SRT-linked match reports, scripts, and geometry
report. Its SHA-256 is `da4c6c9dee211da94eebfac9f1bda5ea1a627a1b068737e41523df101ff5b516`.
Direct S3 readback matched its 22,367,578-byte size and SHA-256. The earlier raster preflight
archive holds the outbound frames and source SRT.

### Selected source-frame timing correction

On September 28, we reran FFmpeg with checksums before and after the frame-rate filter. All 132
saved preflight frames and all 36 native-resolution frames matched the rerun post-filter pixel
checksums in order. The 72 return-screen JPEGs matched the rerun files byte for byte. The
pre-filter checksums identify the source frame selected for each saved image. All 240 saved
frame records now have source PTS and revised nearest D SRT links.

The five 1 fps windows selected frames 0.468–0.500 seconds after their requested times. The two
3 fps preflight windows, native-resolution repeat, and two 3 fps return windows selected frames
0.142–0.160 seconds later. Every frame moved to a different SRT row. The largest horizontal
aircraft-position change is 4.25 m at 1 fps and 1.68 m at 3 fps. The SRT's local clock still
has no independently verified UTC offset.

Reusing the unchanged 36-frame sparse model with the selected-frame SRT poses changes its
horizontal path-fit RMS from 0.278 m to 0.271 m. The outbound SRT path is 93.48 m, and its
maximum deviation from the endpoint line is 0.121 m, versus 0.067 m under nominal links. The
trial still lacks a cross-track baseline. The corrected return screens test 177 and 174 nearby
pairs, versus 174 and 176 before correction. The strongest homographies still have only five
and four inliers; no reliable cross-pass link emerged.

Both September 27 ODX input sets retain the old nominal-time EXIF poses. Their COGs and
valid-pixel counts measure those original trials, not a corrected dense reconstruction. A
per-frame correction plan records selected poses for both input sets. The next section records
a separate trial on corrected native-resolution inputs. The original COGs remain unpublished;
camera calibration, row placement, and independent control remain unverified.

The
[selected-frame timing evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july13-bnorth-selected-pts-20260928/evidence.tgz)
contains the FFmpeg logs, source SRT, scripts, exact frame links, revised sparse and cross-pass
reports, the dense input correction plan, and per-file hashes. It has 466,699 bytes and SHA-256
`2cd54de01befc83619f4f42578e672bf96065cbdb88f59ddc8236e0bdafe3927`. Mounted S3 readback
matched. The source video remains at its recorded location and has the hash listed above.

### Held dense trial with corrected SRT poses

We copied the same 36 native-resolution source frames into a new private ODX dataset and set
their EXIF GPS, altitude, and local time from the selected-frame SRT rows. All source-frame
hashes match the earlier native trial. ODX 3.7.4 used the same image digest and processing
options, including a 0 m crop; only the dataset name and path differ. An initial corrected run
used ODX's default 3 m crop, so its raster is retained only as a diagnostic and is not the
matched-settings comparison.

The matched-settings trial reconstructed all 36 frames and 19,570 sparse points, with 0.345 px
mean reprojection error. Its held 1,236 × 3,608 RGBA orthophoto has SHA-256
`d87144d0d4c527009f2fa1758699b69b2b1357345ed4d7b710e37ae63a5ce9b5`. At its native EPSG:32610
grid, 2,911,963 valid pixels lie inside B North and none outside. This is 2,618.87 m², or 9.14%
of the block area. The original nominal-pose trial had 2,883,603 valid B North pixels and
2,595.24 m². The corrected trial adds 28,360 valid pixels and 23.63 m², but its raster grid
differs. That count change is not proof of better optical quality or placement.

The corrected preview still shows torn margins and warped lower-row texture. Central vine rows
are recognizable, but camera calibration and row placement against independent control remain
unverified. Keep this partial raster unpublished. The September 28 oblique-capture exclusion
ends this source's orthomosaic trial path; a quality mask or another pose correction does not
change its eligibility.

The
[corrected-pose trial evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july13-bnorth-corrected-poses-20260928/evidence.tgz)
contains the 36 geotagged inputs, manifest, ODX logs and options, orthophoto, point cloud,
mesh, previews, native-pixel audit, crop diagnostic, and matched-settings comparison. It has
114,472,227 bytes and SHA-256
`adc82d0b657ab799ddd9f29f1b0922492aa0e19ee103368f6684fa765b8f7ce7`. Mounted S3 readback
matched.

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
