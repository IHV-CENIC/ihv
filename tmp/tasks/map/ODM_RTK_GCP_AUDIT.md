# ODM position evidence audit

On September 25, 2026, a read-only audit checked every RGB source header listed in four saved
June ODM `images.json` files. It also checked their ODM statistics. The audit does not
establish the products' absolute accuracy. It found no independent ground check for them.

## Source and product scope

`exiftool -fast2 -j -n` read `GpsStatus`, `AltitudeType`, `RtkFlag`, `RtkStdLon`, `RtkStdLat`,
`RtkStdHgt`, and `RtkDiffAge` from every `*_D_*.JPG` in seven Mac Studio folders. Four folders
are under `IHV/SORTED/UGCS/`. Three are under `IHV-UPLOAD/_unsorted/M3M/`.

| Saved product | Sorted capture and RGB count | Unsorted capture and RGB count | Total RGB | `RtkFlag=50` | `RtkFlag=34` | Age above 10 s | Maximum age |
| ------------- | ---------------------------- | ------------------------------ | --------: | -----------: | -----------: | -------------: | ----------: |
| June 1 Big 1  | `DJI_202606011251_001` (561) | None                           |       561 |          561 |            0 |             95 |      64.4 s |
| June 1 Big 2  | `DJI_202606011327_002` (798) | `DJI_202606011407_003` (589)   |     1,387 |        1,270 |          117 |            303 |     476.4 s |
| June 8 Big 2  | `DJI_202606081122_001` (886) | `DJI_202606081156_002` (372)   |     1,258 |        1,231 |           27 |             51 |     124.4 s |
| June 17 Big 2 | `DJI_202606171244_002` (803) | `DJI_202606171318_003` (485)   |     1,288 |        1,288 |            0 |             19 |      20.2 s |

The seven folder RGB filename sets match the current S3 source sets. Each product's saved ODM
`images.json` RGB filename set matches its listed source folder union exactly. The audit
checked filenames, not every source photo byte. It did not move or duplicate the three unsorted
folders.

All 4,494 headers report `GpsStatus=RTK` and `AltitudeType=RtkAlt`. Each has numeric RTK
standard-deviation and correction-age fields. The June 1 and June 8 Big 2 unsorted captures
contain all 144 photos with `RtkFlag=34`. The other 4,350 photos have `RtkFlag=50`.
[DJI's Mavic 3 Enterprise XMP guide](https://repair.dji.com/help/content?customId=01700007024&documentType=&lang=zh-CN&paperDocType=ARTICLE&re=CN&spaceId=17)
defines 34 as a float solution and 50 as a fixed solution. A general `GpsStatus=RTK` value does
not distinguish these modes. The reported uncertainty and solution mode do not measure ground
error.

## Ground control and accuracy limit

Each saved ODM `stats.json` reports `has_gcp=false`. A bounded listing of each product ODM
derivatives found no filename containing `gcp`, `checkpoint`, or `control`. The seven source
folders contain PPK `.nav`, `.obs`, `.bin`, and `.MRK` sidecars. They have no control-named
file. Sidecar presence does not prove a processed PPK trajectory. The audit found no
independent surveyed checkpoints.

The ODM camera-to-GPS error and reprojection error measure internal agreement. The RTK header
fields are sensor reports. Neither is an independent check of orthomosaic absolute position. Do
not state an absolute horizontal or vertical accuracy for these products until suitable
surveyed checkpoints and their residuals are available.

## Publication treatment

An RTK fixed solution does not by itself qualify an orthomosaic for an absolute accuracy claim.
An RTK float solution, unknown solution mode, or correction age above 10 seconds prompts a
source-position review. The 10-second value is a review flag from this audit, not a measured
error limit. These fields alone neither pass nor fail a visual orthomosaic. A visual product
may be published when its source eligibility, reconstruction, boundary coverage, row geometry,
and band checks pass and no position conflict is observed. Hold a product when a position
conflict is found or its intended use requires verified absolute placement.

Treat absolute horizontal and vertical accuracy as unverified for every product without
independent surveyed checkpoints, including products whose source photos all report RTK fixed.
Do not describe such a product as survey accurate. Before making an accuracy claim, compare the
published raster with independent checkpoints, record horizontal and vertical residuals, and
approve an accuracy threshold for the intended use. The June 1 and June 8 Big 2 products
contain float solutions, and all four audited products have some correction ages above 10
seconds. Their current publication is visual evidence, not a measured accuracy result. Record
the position-evidence summary and unverified status with future product metadata so a map user
does not have to infer this limit from a separate audit.

The sorted-ODM product contract now places `absolute_accuracy_status=unverified` in public
`ihv:processing_metadata`. Registration tests cover STAC serialization for RGB and
multispectral products. On September 27, the webserver, daemon, and run launcher used image
`sha256:fb9c2e79a3373fd94ec30f59c91a68202c91416e2cfc2f248a00f4dabd287ce0`. The live contract
matched the repository hash. The builder returned `unverified` for RGB and multispectral
inputs. A new public STAC item still needs a check.

The repository direct-ODM preflight now reads at most 1 MiB of each selected source image
header and summarizes DJI `RtkFlag` and `RtkDiffAge` values. Missing or malformed XMP counts as
unknown evidence. The summary records fixed, float, and unknown solution counts, plus known,
unknown, and above-10-second correction ages. Its SHA-256 is stored in the source-byte
manifest. The direct batch checks the uploaded summary and manifest before it adds
`source_rtk_summary` to public processing metadata. The summary sets `position_review_required`
when it finds a float or unknown solution or a correction age above 10 seconds. The direct
batch holds catalog registration until a matching operator review approves visual publication.
A missing review, stale source-manifest digest, or observed position conflict keeps the hold. A
visual-use review cannot change `absolute_accuracy_status=unverified`.

To release a flagged direct-batch entry, pause its schedule and edit that candidate in the
durable direct-ODM approval manifest. Copy `source_manifest_sha256` from the held entry's
execution record into `position_review.source_manifest_sha256`. Record the actual review with
the following fields, then resume the schedule:

```json
"position_review": {
  "status": "approved_for_visual_publication",
  "intended_use": "visual",
  "position_conflict_observed": false,
  "source_manifest_sha256": "<64-character digest from execution>",
  "reviewed_by": "<operator>",
  "reviewed_at": "<UTC timestamp>",
  "note": "<source-position and visual-check findings>"
}
```

The review must inspect the source-position evidence and the actual mosaic for the intended
visual use. Keep `status=hold` or `position_conflict_observed=true` if a position conflict is
found. A changed source manifest requires a new review. The running webserver and daemon code
matched the repository hash. The live daemon produced an RGB summary with a fixed solution and
a multispectral summary with a float solution. It held the float source for review. Public
product checks remain open for both types. The repository standalone sorted-ODM route now binds
the same uploaded summary before it opens the catalog. A flagged product also needs a review
JSON file with `schema_version=1`, its `source_set_id`, and the `position_review` object shown
above. Set the registration asset's `position_review_path` to that file. The bound plan keeps a
copy of the accepted review. A missing summary or stale review fails the run before it
registers a source or derived product. The new image passed isolated verification Job
`verify-map-dagster-dh74r`. The running webserver and daemon files match the repository. A live
daemon check bound a fixed RGB summary and held a float multispectral summary. No past item was
changed. During the earlier image rollout, the first image check Job failed after its Pod
stayed in `Running`, though its container exited 0. A retry on another node passed. We do not
know why the first Pod stayed in `Running`.

## February 8 manual Cc accuracy metadata

The separately reviewed February 8 Cc RGB and spectral products were manually registered after
the sorted-ODM accuracy contract was added. A September 27 live catalog and pgSTAC readback
found neither product had `absolute_accuracy_status` in its processing metadata. Neither
product has surveyed checkpoints or an approved absolute-accuracy threshold. Both remain visual
products with absolute accuracy unverified.

An audited dataset update added `absolute_accuracy_status=unverified` to the two existing
records and refreshed their public STAC items. The live readback found that the dataset records
and STAC properties changed only by this field. Their raster assets and geometries remained the
same. The registration path now sets this status for every sorted ODM product, including a
manually authored report that omitted the field or asserted `verified`. The local registration
suite has 22 passing tests. This accuracy-status repair did not substitute for source-position
evidence, which was reviewed separately below.

The
[backfill evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/accuracy-backfill-evidence.tgz)
contains the read-only precheck, audited update script, and live record and STAC readback. Its
3,802-byte S3 object passed exact SHA-256 readback:
`faa327423a6b3434cbf504535d71c7c5089970536ea8b7e31c48fb39dc4f596c`.

The checked runtime image
`sha256:a0a11c596277a2254b9920c79afb1bf2337eb279f983e838563f774f7f63ff70` passed its build and
isolated verification Jobs. A targeted rollout changed only the run launcher and two Deployment
image references. Both Deployments became ready, the map health endpoint returned HTTP 200, and
the running daemon's registration file matched the repository SHA-256
`e5979f6887d057bac68013c51398fc36bf63495b79f1240296e37afbcd7f3ed2`. In that running image, a
manual product with missing status and one asserting `verified` both produce `unverified`. The
[deployment evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-nadir-admission-20260926/accuracy-guard-deployment-evidence.tgz)
has SHA-256 `1f66365207d79f19fc31e8bfc38733a0d8327cfe9516c196f5d54e167151efcb` and passed exact
S3 readback for 21,229 bytes. A future automatic sorted-ODM product still needs public item
verification in each modality.

## February 8 Cc selected-source RTK review

The manual Cc products use nadir families 0298–0696 of `DJI_202602081241_003`: 399 RGB JPGs and
1,596 spectral TIFFs. A September 27 read-only scan checked each current S3 size, ETag, and
first-65,536-byte SHA-256 against the retained selection audit. All 1,995 headers matched. The
earlier ODM metadata trials hold full-file source hashes. This scan did not rehash every
complete current S3 object.

All selected images report `RtkFlag=50`, a fixed solution, and a known correction age. The 18
RGB images in families 0399–0416 and their 72 spectral bands have ages above 10 seconds. The
maximum is 46 seconds. These ages trigger a position review under the visual-publication
policy. They do not establish measured ground error.

The review checked camera centers for that interval and sampled the current public RGB and
Green COGs around families 0399, 0405, 0413, and 0416. Vine rows remained continuous in the
sampled views. The partial alpha near family 0413 followed the reviewed Cc boundary clip.
Current RGB source frames 0405 and 0413 also matched the earlier trial's full-file SHA-256
values. The review found no gross visual position conflict in these samples and approved visual
use. Shared source GPS, sample views, and RTK flags cannot verify absolute placement. No
surveyed checkpoints or approved absolute-accuracy threshold exist.

An audited live catalog update added each modality's exact-source `source_rtk_summary` and a
manifest-matched visual `position_review` to its existing processing metadata. The two dataset
records and public STAC items matched the expected changes exactly. Their raster assets,
geometries, and `absolute_accuracy_status=unverified` did not change. The next automatically
published sorted-ODM RGB and spectral items still need a separate public summary check. Both
items also returned HTTP 200 through the public map `/stac/` path. Their public records matched
the internal post-update items, apart from origin-specific STAC links.

The
[source review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-cc-rtk-review-20260927/evidence.tgz)
has 22,351,630 bytes and SHA-256
`97fb732f497c6db82568fe12aebdaf8e727127612d867674af771e044f96842a`. The
[catalog update evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/feb8-cc-rtk-review-20260927/registration-evidence.tgz)
has 6,433 bytes and SHA-256 `af15cdb2b6f571725fbc392d819ffead7e5746d119ad414663b534a016a0a0e7`.
Both archives passed exact S3 readback. The source archive includes per-image header results,
review images, and the two public summary JSON files. The catalog archive includes the
read-only precheck, update script, and internal and public STAC readbacks.

## Evidence

The per-photo header JSON and a summary are archived at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-rtk-audit-20260925/evidence.tgz`.
The archive SHA-256 is `7d49c1bee43b166c6587dc1978bfc2cca9609039cc4334d28fc42961ae5e977f`. S3
readback matched it. The saved ODM report keys and hashes are in
[ODM_SHOT_COMPLETENESS_GATE.md](ODM_SHOT_COMPLETENESS_GATE.md). The header archive holds values
read from the Mac Studio mirror; it does not contain photo bytes.
