# Native RGB and multispectral ODM qualification

The task authorizes source eligibility review and new trial processing. It does not require a
second user approval. The default report directory was absent in the daemon. The complete
metadata report remained available in S3. This batch uses that durable report and preserves
existing source records, failed Jobs, and published products.

## Source selection

The pinned metadata report contains 70 routing-ready candidates. Its sole RGB candidate is a
generated frame set without GPS metadata. That candidate is excluded. Native M3M folders also
contain original RGB photographs beside their four spectral bands. The trial selects one native
RGB view and one spectral set from these folders.

| Modality      | Capture                                   | Selected native images | Selected bytes | Families |
| ------------- | ----------------------------------------- | ---------------------: | -------------: | -------: |
| RGB           | B North, July 3, `DJI_202607031154_002`   |                    354 |  3,626,213,376 |      354 |
| Multispectral | B North, August 7, `DJI_202608071204_002` |                  1,232 | 12,427,706,368 |      308 |

The header audit read the first MiB of every native image with its recorded ETag. Each selected
folder has complete five-image families when grouped by `CaptureUUID`. Filename timestamps
differ by one second in nine families per folder. The audit preserves those filenames. Pitch
ranges from −90.00 to −89.90 degrees. Both published prefixes were empty.

The RGB selection contains 338 fixed and 16 float RTK solutions. Correction age exceeds ten
seconds in 213 images and reaches 204.8 seconds. Every selected spectral image reports RTK flag
16, which does not verify a fixed solution. Both products need actual raster and
source-position review before visual publication. Absolute accuracy remains unverified without
surveyed checkpoints.

The header audit does not establish whole-file integrity. The normal low-resource metadata
stage must hash every selected source file. The processor must compare those hashes after its
second download. It must also verify the parsed image cache, family inventory, pitch, and RTK
summary before starting dense processing.

## Implementation and native image

The shared transfer owner adds `source_image_selection=m3m_rgb`. It accepts only RGB entries
with `root_native_only`, a positive integer count, and no native-image exclusions. Its filters
select root D-camera JPEG files. Existing spectral selection and default behavior remain. Local
processor Jobs now inherit the standard 48-hour deadline. The previous local override allowed
60 hours despite the documented 48-hour policy.

Focused tests execute real rclone selection against local files for single and grouped sources.
They check the selected files, reject nested or foreign images, and preserve original bytes.
The changed behavior passes 85 focused tests. The old implementation rejects the new selection
and renders the 60-hour local deadline.

The packaged candidate passed its import verifier and native factory probe. The probe verified
both selections, count guards, dense options, source-byte verification, and the 48-hour
deadline. RGB reserves 8 CPU and 96 GiB. Multispectral reserves 32 CPU and 320 GiB. Both
reserve 256 GiB of node-local storage. A real read-only scratch mount showed 3,809,778,597,888
free bytes and no existing qualification directory.

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:1d57a5f9bd68bcdf1b604c3fa606e1a916ae4b4a1ef205697f3d83dafe5e2f94
```

Build Job: `build-ihv-map-dagster-20261014-odm-native-rgb-153830`. Packaged import verifier:
`verify-map-dagster-lqjjf`. Native policy probe: `odm-quality-native-probe-20261014`.

## Durable batch and remaining checks

The new immutable artifact prefix is:

```text
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/
```

Exact readback verified the initial metadata, approval, native audit, and controller. The
conditional request header does not establish server fencing. The approval records the agent's
review under the user's task instruction. It does not claim a separate human source review.
Unique qualification IDs preserve previous processing attempts. The RGB view uses the real
native folder and its own RGB source class. It does not overwrite the existing multispectral
catalog record for that folder.

The isolated controller uses the packaged lifecycle and the existing publication lock. It
checks source inventories and empty output prefixes before download. Its recovery uses an
append-only S3 journal. It stops at terminal states or source-position review holds. No
position review is approved in advance.

Both source downloads completed. Both original metadata attempts failed after node eviction.
Distinct node-local retries then passed native preflight and report review. Recovery and
admission are recorded below. No completed raster or new public STAC verification is claimed.
The active TODO remains open for both modalities, visual checks, and absolute accuracy
evidence.

Raw evidence remains in `/tmp/ihv-odm-qualification-20261014/`. The immutable S3 audit is
`native-source-audit.json`, SHA-256:

```text
8398613c6201a13769dcc0e1d4a103ffd788d3ca22097d4050c40f04b4230cc8
```

## Validation, runtime, and recovery

The repository aggregate passes 5,249 main Python tests and 148 isolated Dagster tests. Eight
main tests are skipped. JavaScript, shell, formatting, lint, types, and frontend checks pass.
The first aggregate run stopped at an older test that expected the local 60-hour override. The
corrected policy expectation passes the focused tests and full rerun. A supplemental manifest
command initially used an environment without Dagster. The corrected environments pass one main
manifest test and 16 Dagster manifest tests.

Both independent reviews found no current blocker. Standards suggested a shared selection
policy if another mode appears. Keep the current two-mode policy in its existing transfer
owner. The recovery review suggested clearer journal-cache names. Those names are corrected,
and the final native journal regression passes. Intent leaves actual qualification open.

Both main Deployments now use the candidate digest and have one ready replica. Loaded and
mounted launchers match that digest. Both changed source hashes match the repository. All 60
original claim UIDs and specifications remain. All 20 sampled original runs retain their
statuses. All five instigator statuses remain. Application queries pass and daemon heartbeat
errors are zero. The first short webserver readiness wait expired during startup. The same
replacement then became ready with zero restarts.

The first controller submitted the RGB download, then stopped on a rejected conditional S3
update. A tiny isolated object reproduces HTTP 412 with a freshly read matching ETag. Bare
ETags, unchanged payloads, and reduced SDK checksum headers also fail. These results establish
the observed rejection. They do not identify its server implementation cause or repair the
endpoint contract.

The recovery uses hash-named content objects and append-only snapshot records. It makes no
conditional replacement. Exact readback precedes each snapshot commit. An exclusive workspace
file lock fences controller ownership. Startup requires the exact saved manifest digest and
original RGB download Job UID. The original failed controller, local manifest, source bytes,
and download attempt remain. The recovery requires a new checkpoint check for any later restart
after state advancement.

The actual-S3 regression retains both state versions and rejects a wrong readback. It also
rejects a second local lock holder. The first mutable `run/` mirror remains historical failure
evidence. The workspace approval is authoritative. New durable snapshots are under
`journal-v2/snapshots/`, with content hashes under `journal-v2/objects/`.

## Native metadata recovery and processor admission

Both original source-download Jobs completed. Both original metadata Jobs then failed after
node eviction. The RGB Pod started native parsing on `k8s-haosu-23.sdsc.optiputer.net` before
`NodeNotReady` and eviction. The multispectral metadata container on `gp-argo.usd.edu` never
started. These failures establish no source-quality verdict. The controller retained both
failed execution records and stopped. Its final verified snapshot is:

```text
journal-v2/snapshots/1792020940685067113-5be9902dee9a19ffe8ff364cf5429c5f35fd4d50113dc3f842c5a1cf368212f6.json
```

At admission, the public retry owner required a previous processor identity. These failures
occurred before any processor existed. A local control reproduced that rejection before API
access. The [metadata-stage retry follow-up](ODM_METADATA_STAGE_RETRY_2026-10-14.md) now passes
full validation and both reviews. The retained native recovery preserves its original Job
identities and versioned metadata evidence.

Distinct retries use the existing public node-local metadata builder. They download fresh
sources into temporary local storage and retain five reports in token-specific scratch paths.
The first RGB retry could not mount scratch on `exp-19-11.sdsc.optiputer.net`. The operator
suspended it before any container started. Its Job identity remains. A second RGB retry ran on
the host that had just completed the multispectral preflight. Both native retries succeeded:

| Modality      | Successful metadata Job                                           | Job UID                                |
| ------------- | ----------------------------------------------------------------- | -------------------------------------- |
| RGB           | `map-odm-metadata-drone-rgb-image-20260703-b-north-dji--9715f4ab` | `26ff3668-efb3-4f9c-9cbf-10129c0be50a` |
| Multispectral | `map-odm-metadata-drone-multispectral-20260807-b-north--ff74c025` | `e38daacf-3d0a-4403-bb8f-d09c53f9954d` |

Read-only Jobs checked all five saved reports. They retained exact S3 copies with hash
readback. RGB has 354 parsed RGB images. Multispectral has 1,232 parsed images in 308 complete
families, with 308 images in each spectral band and no RGB images. Each inventory matches its
whole-file source manifest and native cache digest. Normalized pitch is zero to 0.1 degrees,
with no unknown or non-nadir images. Native RTK summaries match the earlier header audit. Both
require source-position review. The approval contains no position review.

The report reader first used `nodeName`; cluster admission rejected that placement field. The
corrected reader uses normal scheduling with `nodeSelector`. A later reader could not schedule
on the previously healthy host. The operator suspended its retained Job. A reader on
`nautilus-it-cpu14.fullerton.edu` completed the RGB evidence check. No node configuration,
taints, credentials, or storage driver state changed.

Prepared processor Jobs use the public local builder and each exact successful metadata path.
Server dry-runs pass. Admission controls compare saved native Job manifests with actual
successful Jobs. They require matching UIDs and report digests. A negative control rejects a
changed metadata-verification command. The original failed approval remains unchanged. The new
recovery root is `/work/odm-quality-node-retries-20261014`; its append-only snapshots use
`journal-v3/`. Controller startup requires a new root. Any later restart needs an explicit
review of its saved checkpoint.

Both reviewed processors were admitted and started fresh source downloads:

| Modality      | Processor Job                                                     | Job UID                                |
| ------------- | ----------------------------------------------------------------- | -------------------------------------- |
| RGB           | `map-odm-retry-drone-rgb-image-20260703-b-north-dji-202-559bc812` | `6fcbc47c-3ccc-4fd3-9ba3-8192222835ac` |
| Multispectral | `map-odm-retry-drone-multispectral-20260807-b-north-dji-53df48fa` | `5f27ee08-fc89-4dba-89af-90ea1e3f9b82` |

Actual Job specifications match the reviewed public builder output. Both retain high SIFT and
point-cloud quality, dense reconstruction, the GSD cap, and the 0.1 cm resolution request.
Multispectral retains camera radiometric calibration and automatic primary-band selection. Both
repeat source-byte, cache, family, orientation, and RTK checks. Both stop at point filtering
for the pre-mesh extent guard. The total Job deadline is 172,800 seconds. Resource reservations
remain 8 CPU/96 GiB for RGB and 32 CPU/320 GiB for multispectral, with 256 GiB local storage
each. Source-position holds and final shot, GPS-error, boundary-pixel, raster, and
public-metadata checks remain open.

The first normal lifecycle ticks reconstructed both plans in the new recovery root. A separate
read-only control also reproduced that handoff from empty report paths. The controller saved
both actual processor UIDs and previous failure records in its append-only journal. Both
independent recovery reviews found no blocker. The optional shared lease-scope suggestion stays
outside this single-use controller; explicit metadata-only recovery remains a top-level TODO.

The hash-pinned recovery controller is `odm-quality-controller-v3-20261014`. Its artifact
digest is:

```text
93c1b7e403e4f9f3df36d93e2184f5759b29cdbc59d3bd19fc2cf2867ced3103
```

The 13 new immutable admission artifacts passed exact S3 readback. Their local upload inventory
is `v3-upload-readback.json`. The frozen review snapshot digest is:

```text
c2ce93a0e0337da9ea348f8b4dfcfde009f661192086dc86aa4e3df5329fb283
```

## Running reconstruction checkpoint

Both processors completed their second source download and started native ODM. Startup logs
confirm high SIFT and point-cloud quality, `ignore_gsd=False`, `skip_3dmodel=True`, and the 0.1
cm resolution request. Multispectral confirms camera radiometric calibration. Its sparse
reconstruction uses 308 images from automatic band selection. Full source-byte and cache checks
precede native startup in both process scripts.

Two bounded process observations confirm continuing CPU work during a pause in log output. RGB
used 280.2 CPU seconds over 35.3 seconds. Multispectral used 331.0 CPU seconds over 36.4
seconds. Neither snapshot found a process in uninterruptible sleep. Pod metrics were absent
from the metrics API during these init-container stages; those missing metrics do not establish
Pod loss. No performance or completion claim follows from these samples.

A read inside the running controller verifies the original failed approval digest is unchanged,
the admission lease is released, and both new plans exist. Six live lifecycle and gate source
hashes match the repository, including shot/GPS, boundary-pixel, RTK, and registration owners.
Independent S3 readback verifies every object in the current six-file journal snapshot.

The retained July 24 B-North COG still opens anonymously. Its current version is
`HF3B8dxqIkL1zr7vpe4gWh3cr-CVNuO`, with ETag `"3de391abb1d1953321cb493989aef715-1975"` and
10,352,515,559 bytes. Its approximate overview shows internal gaps and uneven rows. This is a
historical visual reference, with no claim of surveyed accuracy. New-product comparison remains
open until both trial rasters exist.

A binary archive read through Kubernetes exec ended twice with `unexpected EOF`. An anonymous
read returned HTTP 403 for this private evidence artifact. The existing local band-review
archive matches its published SHA-256. An authorized remote hash check also verifies all
4,741,122 archive bytes against that digest. Returning the digest avoids the binary stream. Its
scripts are available for the later raster comparison. These checks do not claim a repair of
Kubernetes binary transport.

At this checkpoint, reconstruction remains active. No new raster, final geometry/coverage
verdict, position review, or public STAC qualification is claimed. The controller continues the
existing lifecycle and stops for a source-position hold. Resume from its actual saved state; do
not replay the single-use seed or delete retained attempts.

Checkpoint evidence prefix:

```text
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/checkpoint-20261015T0010Z/
```

This checkpoint includes actual Job specifications, native settings, activity counters, live
gate hashes, journal readback, retained-reference identity, and this record. It describes
running reconstruction and leaves product qualification open.

## Multispectral pre-mesh hold

The August 7 processor completed dense reconstruction and point filtering. The deployed extent
guard then blocked meshing. The filtered cloud spans 13,284.49 m east–west, 5,995.54 m
north–south, and 14,693.56 m vertically. Source GPS spans are 163.62 by 250.38 m, with 14.573 m
altitude variation. The guard limits are 2,503.80 m horizontally and 500 m vertically. A local
replay of the actual decision inputs reproduces the same rejection. No limit changes.

The sparse model reconstructed 291 of 308 primary Green shots in one component. Its
camera-to-GPS average error is 2.704 m and CE90 is 2.486 m. Those preliminary figures pass the
coarse numeric limits. They do not qualify the dense cloud. The source-shot map retains all 17
missing names for later gap review. It uses unverified source GPS and the retained July 24
overview.

A separate read-only worker scanned every filtered PLY record. It verified all 47,626,437
vertices and reproduced PDAL's bounds within 0.01 m. Only 444 vertices exceed 1 km horizontally
or 500 m vertically from the local origin. The sparse model already has 72 such points among
262,779 points. Its point spans reach 94.0 km horizontally and 63.2 km vertically. Camera
centres remain within 159.0 by 248.6 m horizontally and 20.5 m vertically. These results locate
extreme geometry before dense reconstruction. They do not identify the faulty image matches or
qualify point removal.

The full-cloud diagnostic report passed exact S3 readback:

```text
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/cloud-diagnostics-20261015/96c74a0da98fed3763a6b7649614d17b62c66517626fbf38aac89d93b8e698d9.json
```

The uploader selects the isolated `odm-checkpoints` destination after this processor failure.
It preserves the workspace and does not publish a canonical orthophoto. Keep the failed Job,
full checkpoint, original sources, and all geometry and position holds. Do not infer a repair
from the small outlier fraction. Resolve the sparse geometry and compare a complete isolated
replacement before another publication attempt.

RGB separately reconstructed all 354 shots in one component and entered dense reconstruction.
Its small camera-to-GPS residuals do not establish surveyed accuracy. Its final geometry,
coverage, raster, and public-metadata checks remain open.

The native OpenSfM decoder also checked image support for the extreme sparse points. All 72
have a maximum camera-ray angle below 0.07 degrees. Their median is 0.000413 degrees. Fifty-two
have two observations and twenty have three. Among 500 nearby comparison tracks, the median
maximum ray angle is 18.33 degrees. Four comparison tracks fall below one degree. These
measurements identify nearly parallel triangulation rays in the extreme points. They do not
qualify an automatic repair or a new raster.

The first track reader assumed text and failed on the binary `OPENSFM_TRACKS_VERSION_v102`
format. The corrected worker uses `opensfm.pymap.TracksManager.instanciate_from_file` from the
same pinned ODM runtime. It reads isolated copies and preserves the checkpoint. Its report
passed exact S3 readback:

```text
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/cloud-diagnostics-20261015/ed24ae1ad876d06ceb5e8822310fe3a8509e74161e1d65deef1ec4ad99c1a08d.json
```

The checkpoint uploader finished at `2026-10-15T00:42:07Z`. Its full download check reports
3,651 matching files and zero differences. The processor Job then became Failed at `00:42:10Z`.
The original failed Job, checkpoint, and publication holds remain.

The pinned native OpenSfM defaults use a one-degree minimum triangulation ray angle. The
post-bundle extreme tracks fall below that value. This is a diagnostic lead. Verify the actual
project configuration and later filtering order before choosing a repair.

The full native track screen verifies the exact checkpoint reconstruction and track hashes. The
project has no explicit minimum-ray override. Its pinned native default is one degree. The
screen classifies 1,645 of 262,779 sparse points below that minimum, including all 72 extreme
points. Their image support involves 19 shots. The other 261,134 points still span 399.48 m
vertically. All 291 reconstructed shots retain point support in that comparison. The screen
changes no reconstruction, point cloud, source image, or native processing input. A
before-and-after bundle measurement remains needed to establish when the geometry changed.

Every extreme dense vertex has two-view support. Another 24,855,849 vertices also have two
views. Raising the minimum to three would remove about 52.2 percent of the other vertices.
Neither that change nor a simple one-degree sparse filter is qualified by these diagnostics.
The completed native screen and its independently verified report are:

```text
Job: odm-quality-ms-ray-screen-v3-20261015
s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-quality-20261014/cloud-diagnostics-20261015/37d3d1025e30dd5723a3e620379ff649309ab2558478722a5fa09f743cff68d6.json
```

The first screen failed while serializing a NumPy count. Its replacement completed analysis and
report readback, then failed on an unused summary field. Both failures remain recorded. The
corrected third Job completes. These were isolated diagnostic failures. They made no processor
or source changes.

A separate June 22 Big 2 spectral capture passes a fresh native source screen. Its 94 complete
families provide 376 spectral images, all nadir, with fixed RTK and correction ages below three
seconds. The source has no published objects or active source Job. Its reviewed controller uses
the same native policy and a new journal. See the
[additional spectral trial](ODM_SPECTRAL_FOLLOWUP_2026-10-15.md). The August 7 repair remains
open.

## RGB and follow-up status at 02:16 UTC

The RGB dense stage fused 353 depth maps into 94,961,153 points. Native visibility filtering
finished at `2026-10-15T02:15:53Z`. Statistical point filtering now runs with the unchanged
mean-K 16 and standard-deviation 5 policy. The extent guard, raster checks, and source-position
review remain ahead. Dense completion alone does not establish product quality.

The separate June 22 Big 2 controller remains suspended. Its source download succeeded, but its
metadata worker stalled in Ceph access and reached a scoped operator deadline. Both reviews
pass for a prepared recovery that binds the existing canonical source and uses a new local
preflight. Automatic approval review rejected its final private evidence upload. That upload
and new Job await requested authorization. See the
[spectral recovery record](ODM_SPECTRAL_FOLLOWUP_2026-10-15.md).

## RGB failure and authorized spectral recovery at 05:48 UTC

The retained RGB log records a passed extent guard. Its filtered cloud spans 186.04 by 270.11
by 19.25 m. The source GPS span is 155.53 by 251.42 m, and its altitude span is 13.81 m. The
existing horizontal limit is 2,514.16 m and the vertical limit is 500 m. The run then completed
meshing and texturing. Its log ends during point-cloud georeferencing. It supplies no final
raster, process exit code, or native error at that point.

The RGB processor Job recorded `FailureTarget` at `2026-10-15T02:48:57Z`. The v3 controller
recorded the same condition two seconds later. Both became Failed with `BackoffLimitExceeded`
at `02:49:54Z`. Their last recorded host was `k8s-chase-ci-02.calit2.optiputer.net`. The
processor Pod is gone. This timing supports a shared-host investigation, but does not prove
eviction, OOM, a host fault, or a native processing failure.

The exact RGB checkpoint prefix contains zero objects. Its shared log remains, with 1,438,694
bytes and 12,534 lines at inspection. The latest immutable v3 journal still records RGB as
submitted because its owner also failed. Current Job status takes precedence over that
historical snapshot. Preserve both Jobs and the log. A new top-level TODO owns the failure
investigation, durable termination evidence, and another isolated RGB trial.

The user explicitly approved the prepared spectral recovery upload and Job. All 14 files pass
exact private S3 readback. The fresh local preflight succeeds with 376 full source hashes and
94 complete families. The public retry owner creates the actual processor with its matching
cache token. Its second source download completes and native processing starts. The canonical
catalog IDs, original failure, and source approval fields remain. See the
[spectral recovery record](ODM_SPECTRAL_FOLLOWUP_2026-10-15.md) for identities and journal
proof. Raster and public metadata qualification remain open.

Historical Prometheus queries cover both owned Pods from `02:35Z` through `02:55Z`. Available
process and controller memory samples remain below their respective 96 GiB and 2 GiB limits.
The metrics retain the completed source download, but capture no failure reason for the process
or controller. The samples do not rule out a later spike or establish the termination cause.
The raw response remains in the local evidence directory.

## Spectral quality hold and RGB continuation at 07:10 UTC

The June 22 native spectral process exited zero. Its upload check verified 1,202 matching files
with zero differences. The lifecycle then held publication at 83/94 Green shots, or 88.30%,
below the unchanged 90% threshold. No COG or catalog write followed. Read-only checks confirm
both retained catalog records and all related records remain equal.

The held raster has no entirely empty interior rows. An exhaustive native scan measures valid
pixel area at 13.60% of the complete assigned boundary. Three local windows support eight band
comparisons. Northern NIR remains unresolved. The held northern rows look wavier than the
retained same-date grouped image. These diagnostics establish neither improved geometry nor
surveyed accuracy. See the [spectral record](ODM_SPECTRAL_FOLLOWUP_2026-10-15.md) for exact
raster identities and evidence.

A first RGB continuation preserved the successful metadata cache and all source approval
fields. Its processor never started because of repeated CSI mount errors on `moff.sdstate.edu`.
A scoped deadline retained its real failed state before replacement. The next reviewed owner
uses separate controller and processor hosts. Its download passed and native processing started
on `node-2-3.sdsc.optiputer.net` at `07:07:19Z`.

The new owner archives and removes an obsolete optional execution UID from its clone. The
actual Job UID remains in a dedicated report. Retry history, cache token, source-position hold,
and all quality gates remain. Top-level TODOs own the general UID contract, original RGB
failure, storage failure, and spectral quality findings. See the
[RGB continuation record](ODM_RGB_CONTINUATION_2026-10-15.md). The parent qualification task
remains open for RGB completion, final raster checks, public metadata, and surveyed control.
