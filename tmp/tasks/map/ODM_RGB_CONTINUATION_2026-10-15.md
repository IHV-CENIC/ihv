# RGB continuation on a verified processing host

The first isolated RGB retry could not start on `moff.sdstate.edu`. Its events report repeated
CSI `operation already exists` errors for the shared scratch claim. All container image IDs
remain empty. After 723 seconds, the operator saved the Pod and Job state. The operator
shortened only that unstarted attempt's deadline from 172,800 to 722 seconds. Kubernetes
recorded a real `DeadlineExceeded` failure. Its controller then saved the failed state and
exited. Both Jobs, all prior retry history, source files, and the original cache remain.

The next owner uses a new root and requires the exact failed checkpoint bytes, old Job UIDs,
and released old-root lock. It verifies the same successful metadata Job and all five local and
S3 reports. Source names, sizes, full-file hash records, orientation, RTK evidence, and source
approval fields remain equal. The existing metadata cache token stays unchanged.

The generic identity owner records Job name and namespace. The older manual manifest also
contains an optional processor UID from its first attempt. The generic retry preserves that
extra field when it changes the Job name. The new owner archives that stale value and the
actual previous Job UID. It then removes only the stale field from its clone before retry. It
records the new processor's actual API UID in its dedicated identity report. The old manifest
remains unchanged. A separate TODO owns the general optional-UID contract and tests.

The new placement requires `node-2-3.sdsc.optiputer.net`. This host just completed the full
native spectral process and a 1,202-file upload check with zero differences. That spectral
product still failed its shot-completeness gate. This is processing and storage evidence for
the host, not product quality approval or an infrastructure repair.

The controller excludes that target host from its own placement. The processor excludes its
controller's actual host and all five recorded problem hosts. Every affinity alternative gets
both restrictions. Other rendered Pod fields remain equal. The Kubernetes scheduler still owns
admission and resource checks.

The public retry owner and lifecycle retain processing and publication ownership. The source
position hold and all geometry, shot, coverage, COG, and catalog gates remain. The new Job
keeps 8 CPU, 96 GiB memory, 256 GiB local storage, and the 48-hour deadline. It keeps high
feature and cloud quality with normal GSD handling. No source image or point is removed.
Absolute accuracy remains unverified.

The native read-only probe verifies the exact failed checkpoint and cache. It rejects a wrong
cache token, preserves source fields, and reaches the real processor creation boundary with
zero Job mutations. Server validation and both independent reviews passed before submission.
The owner retains sampled Job and Pod state in an append-only, hash-verified journal. Short
termination events can still escape those samples.

## Actual attempt identities and startup

The first replacement controller was `odm-quality-rgb-host-retry-20261015`, UID
`c105996f-2126-4fb5-9f90-f64e6e6099db`, on `k8s-a100-01.suncorridor.org`. Its processor was
`map-odm-retry-drone-rgb-image-20260703-b-north-dji-202-9e487666`, UID
`6ca051ed-c0a5-43c4-b929-5c54d8b29cd6`, on `moff.sdstate.edu`. Twelve CSI errors preceded the
scoped operator deadline. Kubernetes recorded `DeadlineExceeded` at `2026-10-15T06:51:08Z`. The
controller saved that failure and exited at `06:52:04Z`. Neither Job was deleted.

The current controller is `odm-quality-rgb-mount-retry-20261015`, UID
`7dbd4f54-1676-4812-a9a7-db42af1cec61`. It started at `07:05:36Z` on `k8s-gpu-6.ucsc.edu`. Its
processor is `map-odm-retry-drone-rgb-image-20260703-b-north-dji-202-6270707b`, UID
`76e900c0-dcdb-4575-8835-cc3a11b7aa95`, on `node-2-3.sdsc.optiputer.net`. The fresh download
completed at `07:07:16Z`. Native ODM started at `07:07:19Z`, and SIFT feature extraction
appears in the actual process log. These results prove startup, not final quality.

All reviewed Pod fields match the admitted Job. The metadata Job UID remains
`26ff3668-efb3-4f9c-9cbf-10129c0be50a`, with cache token `mount-retry-20261014`. All three
retry-history entries remain. Source approval fields are unchanged, including the required
position review. The obsolete execution UID is absent. The dedicated processor identity report
contains the actual API UID. The cleanup audit is `execution-uid-cleanup.json`.

## Review and persistence evidence

The final controller SHA-256 is:

```text
18dbb4af2e596a3e476a6f5538fc3d567dbabecd95584552d3f73b2478ecb6b2
```

Both independent reviews pass for frozen patch
`61944b96ffb515d864d905510bbac464e465c7a8bc0c8943977bb58606bd7a97`. A naming-only correction
uses patch `50062c9089a261823f4f32be70a6d73f01d4336ae477f9f10fc87f759356e28f`. Standards review
confirms the naming finding is resolved. Normalized executable AST and the exact native probe
prefix remain unchanged. The final source compiles and passes server validation. The native
read-only probe completed at `06:58:05Z` in the packaged retry image.

Independent journal readback verifies all ten current content objects:

```text
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/rgb-mount-retry-20261015/journal/snapshots/1792048054846085401-b0d1a277c792439b533fbb993b8c3f85813eb02d0a8ce40bfab6ce514d4172aa.json
```

Evidence roots are `/tmp/ihv-odm-rgb-host-retry-20261015/` and
`/tmp/ihv-odm-rgb-mount-retry-20261015/`. They retain rendered and admitted Jobs, before-abort
Pod state, exact events, native probe results, source and cache proofs, reviews, and journals.
Sampled observations can miss short termination events. The original shared-host failure and
CSI cause remain unproved. No infrastructure repair or final RGB qualification is claimed.

The packaged retry code is unchanged from the previously validated slice. Its 99 focused tests
and full `make all` passed before these continuations. The full gate covered 5,273 main tests
and 148 Dagster tests, with eight expected skips. See the
[retry-helper record](ODM_METADATA_STAGE_RETRY_2026-10-14.md) for the image and source hashes.
This continuation changes operational records only. Native probes, server validation, actual
startup, Markdown checks, prose checks, and record review cover this slice.

At `07:30:18Z`, the native log records image undistortion after sparse reconstruction. A fresh
Job read verifies the same UID and active state. A preceding Kubernetes TLS timeout cleared on
the direct namespace-scoped read. Processing and final quality checks remain open.

## Dense processing and current geometry guard

The current RGB retry completed densification at `2026-10-15T08:46:38Z`, with 94,209,650
points. The actual pre-mesh guard passes all 354 source images. Its filtered cloud spans 182.54
by 270.24 by 29.19 metres. The configured horizontal limit is 2,514.16 metres and the vertical
limit is 500 metres. This is a geometry screen, not a surveyed accuracy result.

The guarded continuation passed meshing and reached texturing. A read-only process snapshot
observes the running native `texrecon` process. The earlier ODM finish banner ended the
filtering subprocess. It did not mean the processor container had finished. The uploader and
final raster, shot, boundary, and source-position decisions still need verification.

The Job and metadata-cache identities remain unchanged. All three retry histories and the
source-position hold remain. The evidence is `rgb-geometry-current.json` and bounded stage logs
under `/tmp/ihv-odm-group-preflight-1792053906862350000/`. No native process, source, geometry,
or resource setting changed during this inspection.

## Processing, upload, and publication hold

The processor exited successfully at `2026-10-15T09:25:06Z`. The upload ended at `09:37:30Z`.
Its final check reports 2,261 matching files and zero differences. The controller, processor,
and COG Jobs all completed. Their original identities remain. The COG Job UID is
`66adc12f-c3aa-4116-88df-b95cf2c0bf45`.

All 354 RGB shots reconstructed in one component. The extent guard and public COG check pass.
The sampled full B-North boundary check reports 99.9925% valid coverage. Actual COG spacing
is about 4.97 mm per pixel. Neither the spacing nor these gates prove ground accuracy.
An exhaustive native alpha scan later measures 99.9916% coverage of the full assigned boundary.

The controller stopped at `source_position_review_required`. No position review was invented
or cleared. The source summary retains 338 fixed and 16 float solutions. Correction ages exceed
ten seconds for 213 images, with a maximum of 204.8 seconds. All three retry histories remain.

Nine native detail windows reveal northeast texture stretching. The exact window is
byte-identical before and after COG conversion. Registration remains held. The complete source
inventory, both prior catalog records, and their related assets and products remain unchanged.
See the [raster review](ODM_RGB_RASTER_REVIEW_2026-10-15.md) for identities and bounded evidence.
