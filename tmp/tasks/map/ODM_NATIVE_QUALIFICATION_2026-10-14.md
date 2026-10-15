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

Conditional writes and exact readback verified the initial metadata, approval, native audit,
and controller. The approval records the agent's review under the user's task instruction. It
does not claim a separate human source review. Unique qualification IDs preserve previous
processing attempts. The RGB view uses the real native folder and its own RGB source class. It
does not overwrite the existing multispectral catalog record for that folder.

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

The public retry owner requires a previous processor identity. These failures occurred before
any processor existed. A local control reproduced that rejection before any API access. The
follow-up in `map/TODO.md` calls for explicit metadata-stage recovery. This trial does not
invent a processor identity or remove the metadata version to pass that owner.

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
