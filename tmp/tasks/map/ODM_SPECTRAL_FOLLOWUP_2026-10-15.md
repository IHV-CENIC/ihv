# Additional native spectral qualification

The August 7 B-North processor stopped at the extent guard. Its failed Job and fully verified
checkpoint remain. The June 22 Big 2 capture provides a separate positive-path policy trial.
Its source review does not resolve the August 7 geometry hold.

## Source review

The source is `IHV/SORTED/UGCS/Big-2/2026-06-22/m3m/DJI_202606221353_004`. The original pinned
metadata report marks it ready, with 94 capture positions. Its saved screening record supplies
the unchanged planning metadata. A fresh audit reads the first MiB of every original photo with
its recorded ETag. All 94 families contain one RGB image and all four spectral bands. There are
no nested folders or existing published objects.

The selected native spectral input contains 376 images and 3,792,871,424 bytes. All source
images report nadir pitch, RTK fixed, and correction ages from 1.6 to 2.8 seconds. Three full
RGB samples were read, hashed, and rendered for visual source review. Rows, trees, and field
edges are visible. Those samples do not establish full-scene overlap or absolute accuracy.

The same audit rejects the June 3 H4 capture. Eighty of its 440 native photos have non-nadir
pitch. Its source also includes 85 RTK float photos and correction ages above 400 seconds. The
source remains intact. No image exclusions or pitch overrides are applied.

Audit Job: `odm-quality-followup-source-audit-20261015`. The exact report passed independent
readback at:

```text
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/source-followup-audit-20261015/dc46f5c4f5348aefd6d780aa40bc5aee5ad9cdfb476c987343c2a8d3529c0796.json
```

The header audit does not verify every source byte. The normal metadata stage must hash the
complete selected input. The processor must verify those hashes and its matching metadata cache
after its second download. Its family, orientation, and RTK checks remain required.

## Isolated controller

The prepared dataset ID is
`drone-multispectral-20260622-dji-202606221353-004-quality-20261015`. The controller uses a new
single-use root at `/work/odm-quality-followup-ms-20261015`. It refuses an existing approval
file, locks that root, and pins all input artifacts by SHA-256. Before admission, it rechecks
the source inventory, empty output prefix, and absence of another active source Job.

The canonical entry lifecycle owns download, metadata, processing, COG, and catalog steps. The
controller retains the existing publication lock and append-only journal functions. It verifies
each content object before writing a snapshot. Content-derived keys and one local owner
preserve the journal. The S3 conditional request header does not establish server fencing. The
controller stops at failure, completion, or a source-position hold. It records no position
approval in advance.

The trial uses the deployed runtime:

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:1d57a5f9bd68bcdf1b604c3fa606e1a916ae4b4a1ef205697f3d83dafe5e2f94
```

The native policy keeps high feature and point-cloud quality, camera calibration, normal GSD
handling, 256 GiB local storage, and a 48-hour deadline. The existing size tier selects 8 CPU
and 96 GiB memory for this smaller input. Shot, GPS-error, extent, coverage, public-asset, and
source-position gates remain. Absolute accuracy remains unverified without surveyed
checkpoints.

Raw preparation and review evidence is in `/tmp/ihv-odm-followup-ms-20261015/`. The initial
controller started as Job `odm-quality-followup-ms-20261015`, UID
`40c8cb4f-3cbb-4d40-981e-8a7757a07c51`. It passed startup checks and submitted the source
download. It is now suspended at the retained checkpoint described below. The native factory
probe verifies the exact selected-image count, source filters, byte checks, deadline, resource
tier, and both loaded source hashes. The actual S3 journal regression preserves both state
versions, rejects a wrong readback, and rejects a second local lock owner. Server validation
and both independent reviews pass. Standards suggested a clearer private admission-check name.
The correction changes only that declaration and its call. Its body and lifecycle behavior
remain byte-equivalent.

The final controller SHA-256 is:

```text
12fc9f7c17361f479d6b1bec088b70d07de2f480ffb9ae2171b2d951eede41c9
```

Pinned inputs and review evidence passed exact readback at:

```text
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/followup-ms-20261015/snapshots/8abf1de2d66d8b85a6e80b219d3b92c6c9738c51bf806b991bb9be946178d7f5.json
```

The append-only state journal is under `followup-ms-20261015/journal/` in the same
qualification prefix. Final processor, raster, band alignment, and public metadata checks
remain open.

## Canonical source and metadata recovery

The catalog check found one existing source for the physical June 22 folder. Its ID is
`drone-multispectral-20260622-big-2-dji-202606221353-004`. The retained June 22 grouped product
already uses that ID. The cached routing report renders a different ID because its path fields
now describe the route boundary. Registering that unbound plan would create a second source
record at the same physical URI.

The operator held only the new controller before registration. The old controller Job remains
suspended. A read-only PVC worker acquired its released file lock and saved the exact approval
bytes and stage Job identities. The saved approval SHA-256 is
`1f377a7bfcdb79d372a211f8c994533628c72492fa615a379ea047eadace4ebc`. The original source fields
and downloaded images remain.

The corrected planning metadata adds one real `source_inputs` binding to the unique catalog
source at that URI and asset class. The existing public registration contract then skips the
logical wrapper and preserves the physical source. An isolated filesystem catalog reproduces
the original duplicate and proves the corrected mapping. Both original dataset records and all
related records remain equal. The same public-contract check passes in the deployed runtime,
with four loaded source hashes equal to the checkout. Its COG probe and footprint are injected
only for this bookkeeping check. It proves no native processing or publication.

The retained source-download Job succeeded with UID `09f64a0f-965f-49dd-a371-15972223f028`. The
metadata Job, UID `f3afb36f-a690-4555-9981-1c5c7ae9950e`, then stalled on
`k8s-haosu-23.sdsc.optiputer.net`. Its native worker waited in `ceph_mdsc_wait_request` for
nearly 15 minutes, used 0.3 percent CPU, and produced no reports. The operator shortened only
that attempt's deadline from 86,400 to 900 seconds. Kubernetes recorded a real
`DeadlineExceeded` failure at `2026-10-15T01:54:13Z`. The failed Job and original download
remain. This action does not repair Ceph or change the processor's 48-hour policy.

The prepared resume uses a new root and journal. It requires the old controller to remain
suspended and holds both workspace locks. Startup checks exact checkpoint bytes, retained stage
UIDs, the actual failed metadata Job, current source inventory, empty output prefix, and
unchanged canonical catalog records. The source approval fields remain equal. Only the planning
metadata gains the canonical physical-source binding.

The resume uses packaged retry image `e20521ad`, whose full digest is recorded in the
[retry-helper record](ODM_METADATA_STAGE_RETRY_2026-10-14.md). The canonical transition first
records the actual failed metadata state in the new manifest. The public retry owner then
submits a distinct local preflight with token `ceph-mds-wait-20261015`. That preflight
preserves the failed approval bytes and excludes the stalled host.

Processor admission requires the exact successful preflight UID and all five retained reports.
The controller verifies cache and RTK digests, all 376 source names and sizes, full-file hash
records, 94 complete families, nadir orientation, and fixed RTK counts. The public retry owner
then admits the processor and records its matching cache token. A scoped API adapter narrows
only that processor's node affinity. It creates the real Job before the retry owner records
submission. All other rendered Pod fields remain equal. The shared publication lock protects
admission. The canonical lifecycle owns all later gates and registration.

The native read-only resume check passes in the packaged retry image. It verifies the actual
failed-state transition and blocks the expected preflight creation boundary. It preserves the
failed approval bytes and makes zero Job mutations. Both independent reviews pass for frozen
patch SHA-256 `b84dc8f42302aa79cc4234ff789ec7173b014274ce0d36011669c11210bbbbf1`. Standards
suggests a shared lease scope if this one-off controller is maintained or reused. That optional
change is deferred because this bounded recovery has one owner and reviewed release checks. No
current blocker remains. Native raster, band alignment, coverage, and public metadata
qualification remain open.

The final prepared controller SHA-256 is:

```text
f4b168d69440d3a86490c5e49ece6bca251548b794413bf69c79fd3bebdfa316
```

Server validation passes. Automatic approval review first rejected the final upload because
this payload and destination lacked explicit authorization. The user then explicitly approved
the 14-file upload and guarded recovery. Every uploaded byte passed readback verification at:

```text
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/followup-ms-20261015/lineage-recovery/snapshots/85ae6950ed02235447d6a8a3a00bec4669c6fcc45be08eb2e69f41af5b30d7d7.json
```

The recovery controller started at `2026-10-15T05:41:47Z` as Job
`odm-quality-followup-ms-lineage-20261015`, UID `e8ce6ad7-5f4c-458f-b8ad-b191b92be236`. Its
running image matches the pinned retry image. Startup preserved both retained catalog records,
old approval bytes, source fields, and original Job identities. The old controller remains
suspended.

The new local metadata Job is
`map-odm-metadata-drone-multispectral-20260622-dji-2026-50dc7f65`, UID
`aacf0eaf-589b-40a6-ae13-52b8f5a42df1`. It completed at `2026-10-15T05:44:31Z` on
`prp-gpu-2.t2.ucsd.edu`. Its full-source manifest verifies 376 files and 3,792,871,424 bytes.
All 94 families are complete. Nadir, fixed RTK, and correction-age checks pass. The controller
verifies all five report hashes again before admission.

The public retry owner created processor
`map-odm-retry-drone-multispectral-20260622-dji-2026062-d9285045`, UID
`9ef21ceb-0ef4-4002-8e83-5c96bd2f44b7`. Its retry history records the real prior metadata
failure, matching token `ceph-mds-wait-20261015`, and new preflight cache. Original source
approval fields remain equal. The processor runs on `node-2-3.sdsc.optiputer.net`. Its second
native download completed at `05:45:50Z`, and its process container started at `05:45:53Z`. The
actual Job keeps 8 CPU, 96 GiB memory, 256 GiB local storage, and a 172,800-second deadline. It
uses the pinned native ODM and rclone digests from the main qualification record.

Independent journal readback verifies all 16 content objects, including five preflight reports,
retry history, the rendered processor manifest, and actual processor identity:

```text
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/followup-ms-20261015/lineage-recovery/journal/snapshots/1792043110505009857-1a74d2566b01717f116020e4901346f13a64698c337571b05eeaee64e43ad748.json
```

This proves actual metadata-stage retry and processor admission. It does not repair Ceph or
establish raster quality. Native processing, coverage, band alignment, and public metadata
checks remain open. The original failed metadata Job and source download remain.

The actual processor Pod fields match every reviewed manifest field. Its cache token and prior
metadata-stage history match the retained approval. Independent checks confirm high feature
quality, high point-cloud quality, camera radiometric calibration, normal GSD handling, and
`--skip-3dmodel`. OpenSfM completed and native dense reconstruction started at
`2026-10-15T05:54:15Z`. These startup and sparse-stage results do not establish final quality.

## Terminal quality hold and native raster review

The process container exited zero at `2026-10-15T06:24:21Z`. The unchanged extent guard passed
266.30 by 404.51 by 45.58 m. The one-way upload check completed at `06:28:56Z` with 1,202
matching files and zero differences. The processor Job succeeded.

The canonical lifecycle then raised `odm_reconstruction_incomplete`. It counted 83 of 94 Green
shots in one component, or 88.30%, below the unchanged 90% threshold. The controller saved the
quality failure and exited. No COG Job or catalog write followed. A read-only catalog control
verifies both retained dataset records and all related records against the original snapshot.
The proposed derived record and duplicate logical source ID remain absent.

The final journal readback verifies 17 content objects:

```text
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/followup-ms-20261015/lineage-recovery/journal/snapshots/1792045801413455635-bdfc3d6c9550abd6991f0090ab5bd54b88c4eda716dae1e66d8ab47f5cd98ea1.json
```

The unregistered native TIFF remains at this held output key:

```text
s3://ihv-cenic/IHV/PUBLISHED/UGCS/Big-2/2026-06-22/m3m/DJI_202606221353_004/derivatives/odm/odm_orthophoto/odm_orthophoto.tif
```

Its complete local copy has 958,735,316 bytes. ETag and version checks match before and after
review. Its SHA-256 is:

```text
115cabb12ff766c12ac730b837ba1cdd31fb59571def766ee2c772c0fc741c4b
```

The raster has 7,771 by 11,841 pixels in EPSG:32610. Its five float bands are Red, Green, NIR,
RedEdge, and alpha. Resolution is about 0.03364 m. A full scan uses explicit alpha values of at
least 128. It finds 65,708,976 valid pixels among 92,016,411 pixels, or 71.41% of the raster
rectangle. It finds no entirely empty interior rows. This is not assigned-boundary coverage.
The full assigned boundary measurement follows below. Source-image footprints remain
unprojected.

Three native 512-pixel windows sample northern vines, central trees, and the southern edge.
Eight of nine band-to-Green comparisons have feature support. Median displacement ranges from
0.234 to 0.648 pixels, with 95th percentiles from 0.777 to 1.204 pixels. Northern NIR has only
three matches and remains unresolved. These local diagnostics do not qualify full-scene band
alignment. No image transform was applied.

The same three Green windows were compared with the retained same-date grouped COG. Median
feature displacements are 14.290 pixels north, 1.319 pixels centrally, and 5.013 pixels south.
The held northern row edges look wavier and more smeared than the retained grouped window.
Repetitive vines can give ambiguous feature matches. These relative comparisons establish
neither improved geometry nor absolute accuracy. The retained COG identity remains unchanged.

A full native RGB source JPEG supplies nearby scene context. Its camera GPS is 38.31 m from the
northern window center. It is not an exact source-to-raster projection or causal proof. The
source copy passes full-byte SHA-256 verification. Review missing shots and native 3D support
before another full trial. Preserve every source image and all existing gates.

Local evidence root: `/tmp/ihv-odm-followup-ms-20261015/lineage-recovery/`. Evidence includes
`catalog-after-proof.json`, `native-reports-readback.json`, `held-native-local-copy.json`,
`held-native-raster-identity.json`, `held-native-quality-diagnostics.json`,
`held-vs-retained-green-windows.json`, both preview PNGs, and `north-source-proof.json`. The
large native TIFF remains separately identified by its complete hash and S3 version.

## Missing shots and complete boundary measurement

The exact final reconstruction contains 83 of the 94 selected Green image names. Its SHA-256 is
`1641b83d99f1d0a7b70de89d3034d1dac1aee52378ec7f053007c1dbcb4218e6`. The growth report lists
eight unreconstructed images. The final model additionally lacks images `0073`, `0074`, and
`0080`. That report comparison does not establish when or why those three images became absent.
Preserve the full final-name comparison rather than treating the eight-name growth report as
the final loss count.

The eleven absent image numbers are `0019`–`0024`, `0057`, `0073`, `0074`, `0079`, and `0080`.
Six consecutive missing images surround the northern turn. Their camera headings turn from
about north through east to south. The remaining omissions lie farther south on the route. The
route map uses source camera GPS and the held raster. It does not project image footprints or
establish that these omissions caused the observed row variation.

A fresh read-only PostGIS snapshot identifies the complete assigned boundary as
`ugcs_route_boundary:big-2-still-boundary`. Its projected area is 368,144.13 square metres. The
native scan tests every alpha pixel against polygon membership at its center. It counts
44,217,610 valid pixels inside the boundary, representing 50,051.33 square metres. This is
13.60% of the complete assigned boundary, including boundary area outside the raster. It is a
held-native diagnostic, not an executed public COG lifecycle gate. The unchanged publication
threshold is 99%. Passing the shot gate alone could not qualify this partial source against the
full boundary.

The retained grouped product names two real source folders: `DJI_202606221324_003` and
`DJI_202606221353_004`. The current trial uses only the latter. Review the original companion
and complete group before choosing another full trial. Keep canonical source IDs, full native
families, and all position and quality checks. Do not change the assigned boundary to hide
missing coverage.

`native-reconstruction-support.json` retains exact object identities and the complete shot
metadata. It omits the large sparse point table after hashing the whole source object.
`native-shot-loss-boundary.json` records all 94 source positions, final names, and
measurements. `current-big2-boundaries.json` preserves the live polygon snapshot. The inspected
route plot is `native-shot-loss-boundary-map.png`. The first local plot run emitted a
font-cache warning. The follow-up completed with a writable task cache. It reproduced the same
counts without warnings.

## Companion-source and retained-product controls

The real companion folder is `DJI_202606221324_003`. Its current root inventory contains 3,375
native photos totaling 33,520,431,104 bytes. The retained grouped cache binds all names to 675
complete five-image families. Its cached pitch values are nadir, from 0.0 to 0.1 degrees. The
cache contains no RTK solution flags or correction ages. Those values cannot be inferred from
GPS standard deviations. Fresh header checks follow below. Full-file hashes remain required.

Together, the two real folders contain 769 capture families. The retained grouped native model
reconstructs 764 Green shots, or 99.35%. Its shot GeoJSON uses the exact native source names.
The Green NVM independently contains the same set with the appended `.tif` undistortion suffix.
Seven of the isolated trial's eleven missing shots exist in that grouped model. They include
all six northern-turn images, `0019`–`0024`, and image `0057`. Images `0073`, `0074`, `0079`,
and `0080` remain absent from the retained model.

The deployed read-only COG coverage function passes the retained grouped product against the
current complete Big 2 boundary. Its 2,048-cell-square sample estimates 99.999968% valid area.
This is a sampled control on the existing COG. The isolated trial's 13.60% figure comes from an
exhaustive native-pixel scan. Neither measurement establishes row geometry, band alignment, or
surveyed accuracy. The grouped model is historical evidence, not a trial of the new policy. Its
broader source support does not prove the cause of the isolated omissions.

The retained grouped cache includes all five image types. A new native spectral trial must use
all four spectral images from each family through the current selection contract. Preserve the
RGB companions separately. Verify fresh RTK evidence, full source bytes, canonical source IDs,
and a complete group before choosing the next trial. Do not lower any gate or change the
assigned boundary to fit the partial source.

Evidence stays in `/tmp/ihv-odm-uid-contract-1792050259490131000/`:
`companion-source-readback.json`, `companion-review.json`,
`grouped-reconstruction-readback.json`, `grouped-shot-comparison.json`,
`grouped-cog-coverage.json`, and `grouped-cog-identity-after.json`. The final COG identity
check matches the retained ETag, version, and 7,556,135,673-byte size.

Fresh companion headers verify all 3,375 native photos, including 2,700 spectral images. All
have fixed RTK and correction ages from 1.6 to 2.8 seconds. Model, dimensions, nadir
orientation, source inventory, and family IDs pass. Each of the 675 families has one RGB image
and four spectral images. The fresh evidence agrees with the historical cache. The header audit
reads at most 1 MiB per object. Full source-byte verification remains open. This source review
does not submit a processor or approve publication.

The fresh header evidence is `companion-native-headers.json`, with summary
`companion-fresh-review.json` in the same evidence directory.

## Complete-group native header and MRK review

A fresh read-only audit covers both real June 22 source folders. It checks all 3,845 native
headers and both complete MRK files. The source listings match before and after the reads. The
769 capture UUIDs are unique across the group. Every family has one RGB image and four spectral
images. All selected spectral images have fixed RTK and correction ages of 1.6–2.8 seconds. No
source image is excluded.

Every EXIF photo clock matches its filename. Camera filename clocks are one hour ahead of MRK
timestamps converted to local time. After that correction, MRK exposure residuals stay below
1.27 seconds. The 769 RGB positions match their capture-ID MRK positions within 0.005 metres
horizontally. These are two metadata representations from the same capture system. Their
agreement does not establish surveyed accuracy.

Thirty companion families span one filename second between RGB and spectral exposures. Each
retains the same capture UUID and all five image types. The initial exploratory counter also
required identical filename seconds and labeled these families incomplete. The corrected
reduction uses the existing native owner's UUID and band contract. It retains the timing spans
and original audit. No source or production contract changed.

The canonical approval builder accepts the fresh, digest-bound header evidence. The grouped
download plan selects all 3,076 spectral images, totaling 31,028,916,224 bytes. Their native
basenames are unique. The builder retains its collision guard. Both member IDs match fresh
read-only catalog records. A planned future product derives from those two real sources. Its
isolated mission prefix serves only as output routing. The retained grouped COG keeps its
original output path.

The metadata-only Job uses the same immutable native ODM and rclone image digests observed in
the current RGB trial. It downloads both real members and stops ODM after dataset metadata. It
retains five token-specific reports on scratch storage. It reserves two CPUs, 16 GiB peak
memory, and 88 GiB of local disk. The standard deadline remains 24 hours. Its placement avoids
the retained failed hosts and active RGB processor host. It has no full reconstruction, COG
stage, source write, or catalog write.

Evidence root: `/tmp/ihv-odm-group-preflight-1792053906862350000/`. `native-group-review.json`
retains the original header and MRK evidence. `native-header-admission-evidence.json` records
the corrected family reduction. `metadata-plan-proof.json` binds canonical members, counts,
image digests, routing, and resources. The native full-byte preflight remains pending. Northern
NIR support, row variation, and the parent quality task remain open.

Both independent reviews pass for patch SHA-256
`31e66fe8b15796b94f60041d921c5fd0705ea1f48d2c34acccf3166106c13f8d`. The exact digest-pinned Job
passes server admission. The real creation-response UID matches an independent API read. Job:
`odm-metadata-big2-full-group-20261015`, UID `45e6f14a-aafa-4b4a-99d1-3cca74f3aab2`.
Source-byte and report checks remain pending.

The native metadata Job completed at `2026-10-15T08:58:09Z`. Its download and metadata
containers both exited zero on `rci-tide-cpu-01.sdsu.edu`. Actual image digests match the
reviewed manifest. Readback from the existing controller's matching scratch mount verifies all
five report bytes and SHA-256 values.

The manifest hashes all 3,076 downloaded files, totaling 31,028,916,224 bytes. Native names,
sizes, and parsed capture UUIDs match the fresh source audit. The cache and RTK-summary hashes
match the manifest. The native family report passes 769 complete four-band families with no
RGB, missing bands, or unexpected images. Every parsed image passes the nadir screen. RTK is
fixed on all selected images, with correction ages from 1.6 to 2.8 seconds. The canonical
runtime summary validator also accepts the exact local report bytes.

This verifies the downloaded full-file manifest and metadata preflight. An independent full
remote-file hash comparison and image-pixel decode did not run. Any future processor still
needs a fresh download that matches these full-file hashes. The source header range hashes are
not full-file hashes. No full spectral processor, public COG, catalog write, or publication
approval follows from this result. Northern NIR support and row variation remain open.

`metadata-verification-proof.json` retains the Job identity and report hashes. The complete
reports remain in `verified-preflight/` and their unique scratch directory.
