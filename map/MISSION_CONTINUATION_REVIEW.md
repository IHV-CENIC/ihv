# Same-day M3M mission-continuation review

This is a source review, not an ODM processing approval. The September 17 coverage groups
measure a union within a boundary. They do not establish that the member folders form one
reconstruction session or that photographs overlap across folders.

The review uses
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/m3m-coverage-evidence-20260917.zip`
(SHA-256 `632da04f98e7b8f0bd101e8fa962f819c8f169fe8d7b1e5e13017be3006e3cfc`). Its
`coverage-input.json` lists native RGB image keys and segmented GPS convex hulls. For each
source, the first and last `D.JPG` filename timestamps define its observed image interval. Each
gap below is the next source's first image time minus the prior source's last image time. The
hull comparison uses UTM zone 10 north. It is GPS track evidence, not an optical footprint or a
valid-raster-pixel measurement.

| Date    | Consecutive source suffixes |  Image gap | GPS hull gap | GPS hull intersection |
| ------- | --------------------------- | ---------: | -----------: | --------------------: |
| May 27  | `1323_002` → `1338_003`     |     4m 26s |          0 m |             64,356 m² |
| May 27  | `1338_003` → `1416_004`     |    19m 49s |          0 m |              3,296 m² |
| May 27  | `1416_004` → `1438_005`     |     6m 53s |        398 m |                  0 m² |
| May 27  | `1438_005` → `1502_006`     |    11m 08s |        5.6 m |                  0 m² |
| May 27  | `1502_006` → `1529_007`     |     6m 41s |          0 m |             45,432 m² |
| June 22 | `1324_003` → `1353_004`     |     5m 17s |        0.6 m |                  0 m² |
| July 20 | `1325_004` → `1602_006`     | 2h 18m 28s |          0 m |             10,784 m² |

This first pass left optical overlap and capture settings unresolved. The `1416_004` to
`1438_005` transition crosses from Big 2 to Big 3 with a 398 m GPS hull gap. Big 3 to Big 4 has
nearby GPS hulls but no measured hull intersection. July 20 H2 revisits overlapping ground
after more than two hours. The native frame check below resolves these questions for the
sampled pairs.

## Native frame check on September 25

The current sorted copies supplied ten `Timestamp.MRK` files and 16 native RGB frames. Each
sampled frame has the same MD5 as its saved source inventory. A sorted S3 copy can have a new
multipart ETag, so the review compared the downloaded bytes with the original MD5. The saved
inventory also has all five bands for every indexed family in these ten sets.

| Date    | Set suffix | First and last RGB image time | Complete families |
| ------- | ---------- | ----------------------------- | ----------------: |
| May 27  | `1323_002` | 13:25:51–13:36:24             |           197/197 |
| May 27  | `1338_003` | 13:40:50–14:08:50             |           750/750 |
| May 27  | `1416_004` | 14:28:39–14:34:57             |           179/179 |
| May 27  | `1438_005` | 14:41:50–14:58:43             |           459/459 |
| May 27  | `1502_006` | 15:09:51–15:27:03             |           466/466 |
| May 27  | `1529_007` | 15:33:44–15:48:02             |           302/302 |
| June 22 | `1324_003` | 13:26:07–13:51:06             |           675/675 |
| June 22 | `1353_004` | 13:56:23–13:59:42             |             94/94 |
| July 20 | `1325_004` | 13:47:13–13:52:45             |           153/153 |
| July 20 | `1602_006` | 16:11:13–16:21:31             |           224/224 |

The optical check resized each sampled RGB frame to 1,320 by 989 pixels. It used SIFT features,
a 0.75 nearest-neighbor ratio, and a 4-pixel RANSAC homography threshold. The table gives
geometrically consistent matches, not a reconstruction or coverage result.

| Direct source link           | Inliers in sampled pair | Finding                                                                                                                                                                                                |
| ---------------------------- | ----------------------: | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| May `1323_002` → `1338_003`  |   7 and 10 in two pairs | Sampled first-set RGB pitch is −17°, versus about −90° in the second set. The near-identical GPS positions do not establish usable nadir overlap. Keep `1323_002` out of a joint nadir reconstruction. |
| May `1338_003` → `1416_004`  |                     609 | Strong direct image overlap at the source boundary. The full native review below now passes for both sets.                                                                                             |
| May `1416_004` → `1438_005`  |            None sampled | The closest retained camera positions are 414 m apart. Keep the Big 2 and Big 3 sessions separate.                                                                                                     |
| May `1438_005` → `1502_006`  | 132 and 43 in two pairs | Direct cross-boundary overlap exists, but it covers a narrow part of the frames. Sampled absolute camera heights differ by about 33 m. Keep joint processing on review hold.                           |
| May `1502_006` → `1529_007`  |                     645 | Strong direct Big 4 overlap. The full native review below now passes for both sets.                                                                                                                    |
| June `1324_003` → `1353_004` |                   1,393 | Strong direct overlap and close sampled camera heights. The full native review below now passes for both sets.                                                                                         |
| July `1325_004` → `1602_006` |                     278 | The images share ground, but the 2h 18m image gap separates survey sessions. Do not merge them.                                                                                                        |

The older May Big 2 coverage group includes `1323_002`. That group is an area estimate in the
move approval, not an approval for joint ODM processing. Recomputing its saved GPS footprints
without the oblique set gives 98.6153% estimated Big 2 coverage for `1338_003` plus `1416_004`;
the three-set estimate is 98.6193%. Neither figure is valid-raster-pixel coverage. Keep the
source folders distinct. Do not turn the old three-set label into a derived source or
processing group.

The
[native review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/mission-continuation-native-review-20260925/evidence.tgz)
has the sorted source keys, sample checksums, EXIF readings, marker files, optical scripts, and
results. Its SHA-256 is `3e79346b5cd08a3b51b8f8c72a82449c7c67f2da36cdcfd251009ff1d4ff788e`; an
S3 readback matched it. This sampled pass alone did not satisfy the complete native-header and
MRK gate. The full review below adds that evidence for six sets.

For any further joint processing group, complete the inventory-bound native-header and MRK
registration review for each member. Record each member interval and a reason for each direct
link. Check reconstruction geometry where image overlap is narrow or camera height changes. Do
not infer a transitive group from a chain of weak links. Keep source folders and full RGB and
multispectral mosaics. Boundary-clipped views and final coverage from valid raster pixels
require published COGs; no GPS hull ratio closes those tasks.

## Complete native review on September 25

The current sorted S3 inventory has 12,354 objects in the six candidate sets: 12,330 native
images and 24 sidecars, or 122,744,548,277 bytes. The Studio copies had the same names and
sizes. A whole-file MD5 or 8 MiB multipart ETag check matched every Studio file to its current
S3 object. A second S3 listing found the same keys, sizes, and ETags after the review. The
original sampled bundle above remains at its original key and SHA-256. The
[full native evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/mission-continuation-native-review-20260925/full-native-evidence.tgz)
has SHA-256 `0392099f1184b14347b15b263a085c75589b5cfb350003c0a23257ec641176f4`. The
[review JSON](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/mission-continuation-native-review-20260925/review-final.json)
has SHA-256 `f6ebd8639a93c44267c890dc6ce52070da0a6c8820c6fe5ecdf339940f31fc19`. S3 readback
matched both files.

| Date and source suffix | Native headers | RGB headers |    Pitch range | Max photo-to-MRK gap |
| ---------------------- | -------------: | ----------: | -------------: | -------------------: |
| May 27 `1338_003`      |          3,750 |         750 | −90° to −86.6° |             0.0045 m |
| May 27 `1416_004`      |            895 |         179 | −90° to −89.9° |             0.0041 m |
| May 27 `1502_006`      |          2,330 |         466 | −90° to −89.9° |             0.0040 m |
| May 27 `1529_007`      |          1,510 |         302 | −90° to −89.9° |             0.0042 m |
| June 22 `1324_003`     |          3,375 |         675 | −90° to −89.9° |             0.0044 m |
| June 22 `1353_004`     |            470 |          94 | −90° to −89.9° |             0.0042 m |

Every selected image header matched its filename clock and M3M model. Each set has complete
five-band families. All 2,466 RGB images have 5,280 × 3,956 dimensions and distinct capture
UUIDs, including across sets. Every RGB image matched a `Timestamp.MRK` line by capture ID and
time, not by array position. The camera clocks were one hour ahead of the MRK-derived local
time; the largest residual after that offset was 4.33 seconds. The largest photo-to-MRK
position difference was below 0.0045 m. No header, family, clock, MRK, or byte check failed.

The May `1338_003` → `1416_004` link has a 19m 49s image gap and 609 sampled optical inliers.
Its corrected two-source Big 2 candidate selects 4,645 native images. The
[two-source gate evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/mission-continuation-native-review-20260925/may27-big2-native-evidence.json)
has SHA-256 `f1632f8e493dec34a0d4aced68f32e1d7054de67482f459c6db5e1b770a5bb85`. The current
approval builder loaded those S3 bytes and admitted the corrected candidate in a read-only dry
run. The older failed Big 2 job included oblique `1323_002`; it has no derived public STAC
item. The corrected candidate now has a separate durable
[metadata report](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/batch-metadata.json),
[one-candidate approval](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/batch-approval.json),
and
[planned product](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/planned-product.json).
Their SHA-256 digests, in that order, are
`8efb98ddb7ac19ca9625c02095a74e19d5cb0c82da191772cf2a740ba80f5430`,
`03e35bea87948ff1a06f2959783d1c07830db4379752ccb4c745014dca461791`, and
`afbc1c9e2d3531696cb34e753c6acdd56183abda3df193e0bf51eaec52e84bd8`. Exact S3 readback passed.
The September 18 controller's last saved state, from September 24 at 18:27 UTC, has 50
completed, 3 excluded, and 9 failed candidates with none active. The old Big 2 entry is among
the failures. NRP first rejected a read-only scratch inspection Job, but a later inspection Job
was admitted and confirmed that saved state. The corrected candidate's first controller was
admitted, then failed when its node stopped responding. A second retry was suspended before it
started on that node. A third retry found an empty local approval file and was suspended. Its
S3 mirror was valid and still marked the candidate `queued`. The fourth controller restored
that file from the mirror and started on a different node. It had a one-hour wait for the
shared S3 operation lock, which a Dagster media-report run held then. The two earlier retry
Jobs remain suspended. The fourth controller and Job manifest are saved under the
[corrected candidate's report prefix](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/)
as `controller-v4.py` and `controller-v4-job.json`, with SHA-256
`288a841b071bba9da2274226afc6c82a90a70e0795faad4a3142d3fa88ffe764` and
`56c2c38603312d2589fedc86fa8000e248333a2b72a2b2645cc8a666d084f7d2`. No corrected ODM child Job
has run yet. Its saved GPS footprints estimate 98.6153% Big 2 coverage, which cannot replace a
valid-raster-pixel result.

At the September 26 04:50 UTC check, the media-report run had completed, but the fourth
controller Job had failed without submitting an ODM child. Pod events show its node became
`NotReady`, then lost its ConfigMap and CephFS mounts before the Pod was removed. The mirrored
approval still has `execution.state=queued`. The failed Job left its queued S3 ticket behind;
after confirming that no Pod or child Job remained, the exact ticket
`5260844c-4946-4fc6-8821-08985ea982cf` was released. The shared lock queue was empty on
readback. This failure did not establish an ODM or image-quality result.

On September 27, the live approval mirror still showed the corrected candidate as `queued`. The
old controller Job was terminal, the scratch claim was bound, and the shared lock queue was
empty. Controller Job `may27-big2-controller-v5-20260927` started on
`ry-gpu-10.sdsc.optiputer.net` with the verified Dagster image digest
`sha256:6a9e4adce0594075a8128f76f1fb4259f678c43d4f189d8b69b31473554d41fd`. It kept the two
approved source inputs and the prior controller script. The mirror then changed to
`odm_download_submitted`, and transfer Job
`map-download-drone-multispectral-20260527-big-2-missio-021c2061` started. The
[v5 admission evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/v5-admission-evidence.tgz)
has SHA-256 `f487ba261f22ca1bbfb34a71cef2990c1e19c3f7be60985f58b37d89ef2c9636`. S3 readback
matched the local archive. The transfer, ODM processor, raster, and public catalog checks
remain open.

Controller v5 later failed while its transfer Job remained active on
`node-2-10.sdsc.optiputer.net`. Its Pod had `NodeNotReady` and `DeletionByTaintManager` events
on `ry-gpu-10.sdsc.optiputer.net`, followed by CephFS, ConfigMap, and service-account mount
errors. Its log showed repeated `odm_download_submitted` waits without an application
traceback. The durable approval still named the same transfer Job and had no ODM child.
Controller v6 used the same script SHA-256 and image digest, excluded `ry-gpu-10` in its Job
affinity, and passed a server-side dry run before admission.

At the September 27 13:00 UTC check, v6 ran on `igrok-la.cenic.net`. The original transfer Job
was still running. V6 logged the existing `odm_download_submitted` state. No second transfer
started. Transfer completion and processor and product checks remain open.

The original transfer completed and v6 submitted metadata Job
`map-odm-metadata-drone-multispectral-20260527-big-2-mi-5875468c`. ODM parsed all 4,645 images,
but the input-family gate held 929 paired RGB JPGs beside 3,716 spectral TIFFs. It reported 929
complete four-band families, no incomplete families, and no orientation failures. The
controller recorded `odm_metadata_job_failed`; no corrected processor or COG ran. The failed
approval, Job, Pod, and log are in the
[v6 control archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/failure-v6-control-evidence.tgz)
(SHA-256 `863a4b7171500834aec6310165dc47abf19803bc21d385cf4834989d873611b7`). The ODM metadata
cache, source hashes, family and orientation reviews, and RTK summary are in the
[v6 metadata archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/failure-v6-metadata-evidence.tgz)
(SHA-256 `aabf7f58fe1282d7e33df89496eef05e0353d2773db36244de52d9ce8238759b`). Both archives
passed exact S3 readback. The failed metadata Job was then removed so its deterministic name
can be reused after the new transfer; its evidence remains in those archives.

Commit `1059fe28` adds an explicit `m3m_four_band` source selection and an exact selected-file
count to the direct-ODM transfer renderer. A real rclone check copied four spectral TIFFs and
left the paired RGB JPG at its source. The
[retry approval](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/retry-v7-approval.json)
(SHA-256 `00fc1bf1287dfcafd27ba8c8e9a111acbb2f083c2c8359f093ccdceaafa3ae50`) preserves the same
source dataset ID and the two approved folders. It selects root native spectral TIFFs, with
3,716 expected files derived from the two complete five-image family counts. S3 readback
matched. Download Job `map-download-drone-multispectral-20260527-big-2-missio-d2c55f65` started
after server-side dry-run admission. The retry has no metadata, raster, or publication result
yet.

The Dagster image build `build-ihv-map-dagster-20260927-may27-spectral-1059fe2-130839`
finished. Verification Job `verify-map-dagster-9g89r` passed. Controller v7 uses image digest
`sha256:99ad4e0930c072ee4c4400312da799734b0529dc8d2876f8ed1e40e19de37d95`. Its script,
ConfigMap, and Job manifest are in the
[v7 controller archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/v7-controller-evidence.tgz)
(SHA-256 `950852b5e05a64dd89688ad20952853de3d5a61eab308cdbd4f5c6b4487b68c2`). S3 readback and
server-side Job admission passed. Controller Job `may27-big2-controller-v7-20260927` loaded the
retry approval. It reported `odm_download_submitted`. The S3 approval mirror matches the retry
approval SHA-256 and names the new download Job and 3,716-file selection.

The spectral-only download Job reached terminal success at 21:01:18 UTC on September 27. V7
then submitted the deterministic metadata Job
`map-odm-metadata-drone-multispectral-20260527-big-2-mi-5875468c`. Its live ODM dataset stage
reported `Loading 3716 images`, matching the selected-file count. The metadata Job completed at
03:35:43 UTC on September 28 and reported 3,716 usable images in four spectral bands. The
controller then submitted local processor Job
`map-local-odm-drone-multispectral-20260527-big-2-missi-021c2061` (UID
`17dedb7d-0e51-47f9-b4b3-8befc2d600d7`). The live approval selects `m3m_four_band`, records
3,716 processing files, and has state `local_odm_submitted`. Its SHA-256 is
`5720a98b16eefeb17523d8680ea286e817b195610b92eee5519dc8d2f7173c55`. The
[processor start evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/processor-start-evidence.tgz)
has 20,755 bytes and SHA-256
`b33b17a67f140f876e5f51ac31c2106aff5d802b6cffab0d7a2223a1c03e3ad1`. S3 readback matched. The
processor was active when the evidence was saved. Its source-byte check, orientation and RTK
reports, raster, and public output still need review.

On September 28, the spectral-only local ODM Job completed at 07:23:31 UTC. Its upload check
found 11,294 matching files and no differences. The COG Job completed at 07:30:23 UTC. The
7,171,775,940-byte public COG has four spectral bands and alpha. TiTiler verified its range
read, band order, and overviews. The geometry report passed with one component and 924 of 929
Green shots reconstructed. The sampled Big 2 coverage report passed at 99.99994%. These checks
do not establish full native boundary coverage or optical and band quality.

Controller v7 reached `awaiting_public_cog` but failed at 07:34:38 UTC. Its log shows
`AttributeError: 'str' object has no attribute 'parent'` while it saved the plan with its RTK
summary. The durable `report_paths.plan` field is a string, but the JSON writer requires a
`Path`. Three consecutive controller ticks hit this error. The approval remains at
`awaiting_public_cog`; no derived STAC registration is proved. The
[terminal evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/v7-terminal-evidence-20260928.tgz)
has 576,717 bytes and SHA-256
`a255607eee0e6172af95c43f9dd88a096c4e0b7f0a3466745565a1aecf6b5900`; S3 readback matched. It
includes the four child Jobs, controller, logs, durable approval, and COG reports. The
registration handoff now converts the saved string to a `Path`; deploy and resume only after
code validation, source RTK review, and raster quality checks.

### Corrected Big 2 quality review on September 28

The source manifest has SHA-256 values for all 3,716 selected TIFFs. They form 929 complete
four-band families. A fresh S3 list has the same TIFF names and sizes. No current S3 byte
hashes were recomputed. The paired RGB JPGs remain at source.

All 3,716 TIFF headers report fixed RTK. Sixteen images in four families have correction ages
above 10 seconds. The maximum age is 13.8 seconds. All four affected Green shots appear in the
reconstruction. Their camera-to-source GPS error is 0.47–0.59 m horizontally. The maximum for
all 924 reconstructed Green shots is 0.64 m. This is an internal check. Absolute accuracy
remains unverified.

The full alpha scan found 276,271,803 valid native pixels out of 276,272,387 inside the Big 2
boundary (99.99979%). The 584 empty pixels occur in two blocks. Four landmark windows and three
source-overlap windows have complete alpha coverage. Rows and stable structures in those
windows show no clear tear against the June 1 product. Red and Green match within 0.02 m median
in all seven windows. NIR and RedEdge match within 0.04 m median where enough features exist.
Several crop-row windows lack enough matches to assess those bands. Native frames from one
flagged family and mosaic areas near the flagged shots and source join were also viewed. The
visual sample supports use of this mosaic. It cannot prove full-area quality or ground
accuracy.

The
[quality evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/quality-evidence-20260928.tgz)
contains the source list and manifest, RTK and geometry reports, pixel scan, window results,
and visual contacts. It is 5,690,641 bytes. Its SHA-256 is
`3891affddadb067baf139b14f81e56d9cb2b2b7323fe6d83c3150bdabfbbdf3b`. S3 readback matched. The
visual position review and deployment were required before controller resume. The COG is still
outside the catalog.

The stopped controller's approval and scratch copies had the same SHA-256. Job
`may27-big2-position-review-20260928` checked both copies and the selected source manifest. It
then saved a visual position review for the four older-correction families. The review binds
source digest `abbe05349c4137e858484521a52cf877d37a6581a84c4b5669444d2d8413f873` and keeps
absolute accuracy unverified. The approval now has SHA-256
`51183bec6493d14418441e6624d9e414b8fc11eb6074dd09c4d11b50ace7e2d4` at S3 version
`I8UnQ36YVWrT1.M5nBGVBjhq6uIlLz8`. The prior version remains available. The bound plan now
passes the position-review hold check. The
[review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/position-review-evidence-20260928.tgz)
has 6,332 bytes and SHA-256 `3e9aacae7651cf92a48ea399bae8ff488bc82b2fda0c0adaf22e1eb5c9795e04`;
S3 readback matched. Registration still awaits a new controller run.

### Physical source registration on September 28

The fixed image build and isolated check passed. Controller v8 used image digest
`e7ace8af96d0f1643dad19f80886cd3a73a07bd18289caaaecbfba53ae086fbc` and reached catalog
registration. It stopped because the first physical Big 2 source prefix had zero catalog
records. The planned report has only a virtual mission row. The registration guard correctly
refused to use that row as a source alias. The durable approval remains at
`awaiting_public_cog`.

A fresh S3 list found 3,754 objects and 37,226,514,245 bytes in `1338_003`. It found 899
objects and 8,885,208,270 bytes in `1416_004`. Each folder has its expected JPGs, four-band
TIFFs, and four navigation sidecars. The
[physical source report](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/physical-sources-20260928.json)
uses these exact folder paths. Its capture times and camera tracks come from all 929 native
Green headers. The tracks describe camera positions, not image footprints. The report has
99,435 bytes and SHA-256 `ab69134221a9b516dc4f938702336316a8c4b93c6b5c180a578af231ac959017`; S3
readback matched.

An isolated local catalog check registered both physical source rows and then linked the Big 2
mosaic to them. Job `may27-big2-physical-sources-20260928` registered the same two rows in the
live catalog. Public STAC search returned both exact source IDs and no mission alias. The
[registration evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/physical-source-registration-evidence-20260928.tgz)
has 85,046 bytes and SHA-256
`5dc18eb3d69cc081f853899d38d5b0f8e5dffbb9820a0a917b106e53d33c4b60`; S3 readback matched. A new
controller run was still needed to register the derived mosaic.

Controller v9 completed with the same verified image. Its registration report names one derived
item, `derived-odm-big-2-20260527-mission-2026-05-27-big-2-1338-1416`, and skips the virtual
mission source row. Public STAC returns that item with lineage to the two physical source IDs.
The `data` asset answered a 16-byte range request with HTTP 206. Its RTK source digest matches
the reviewed manifest, and its absolute accuracy status is `unverified`. The approval is
`completed` with no controller error. The
[v9 terminal evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may27-big2-corrected-20260925/run/v9-terminal-evidence-20260928.tgz)
has 18,478 bytes and SHA-256
`5ce771fc533a6d31e6bcc44cf3976d29cdb5a0a03c54f19e035bef3953bdb9cf`; S3 readback matched. The
native-pixel and sampled visual limits above still apply.

The May `1502_006` → `1529_007` and June `1324_003` → `1353_004` links also pass the full
review. Each already has one derived public STAC item with a full `data` mosaic. Do not create
duplicate mosaics for those links. The narrow May Big 3 to Big 4 cross-boundary link still
needs geometry review; the oblique May set and the separate July H2 sessions remain outside
these groups. Processing and image quality outcomes remain separate from this source review.
