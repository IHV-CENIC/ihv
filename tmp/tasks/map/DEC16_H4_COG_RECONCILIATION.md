# December 16 H4 COG recovery check

## Current records

The `h4-cog-publication-v2-20260918` Job failed on September 19 at 05:23 UTC. Its
`h4-recovery-20260918-completion.json` report is absent from WebDAV and S3. The 45-candidate
WebDAV approval still marks `drone-multispectral-20251216-h4-dji-202512161333-007` as
`fullres_cog_job_failed`. The plan in WebDAV and S3 points to the old
`IHV/PUBLISHED/COG/BLOCKS/H4/2025-12-16/m3m/DJI_202512161333_007/odm_orthophoto.cog.tif` key,
which has a current delete marker. Its September 19 object version remains available.

The live STAC item `derived-odm-h4-202512161333-007` instead points to
`IHV/PUBLISHED/BLOCKS/H4/2025-12-16/m3m/DJI_202512161333_007/odm_orthophoto.cog.tif`. That
object is 96,054,657,612 bytes, with ETag `"90227dbe91e0aa55947a638ce044d619-5726"`. The old
version and current object have the same size and stored `md5chksum` metadata. Five 1 MiB
ranges at the start, quarter points, and end match byte for byte. This supports a content match
but is not a fresh full-file digest. The current public URL returns `200` to HEAD and `206` to
a range read. The repository public COG verifier reports a 307,060 × 599,500 grid, four float32
bands, 11 overview levels, and the expected H4 footprint.

The 70,120,178,619-byte source orthophoto is now under
`IHV/PUBLISHED/BLOCKS/H4/2025-12-16/m3m/DJI_202512161333_007/derivatives/odm/odm_orthophoto/odm_orthophoto.tif`.
The earlier `IHV/SORTED/BLOCKS/H4/...` key is absent.

## Validity hold

Both the source orthophoto and public COG have no alpha band, nodata value, or mask. The
`review_cog_coverage` gate returns `cog_validity_mask_missing`. A 2,048 × 2,048 sample using
nearest pixels from the COG contains 30,058 cell centers inside the live H4 boundary. Of these,
77 have all four bands at the exact 2³² sentinel, 116 have at least one band above 10⁹, and 133
have at least one band above 1. None have a zero band. The 29,925 cells without a value above 1
are 99.56% of the in-boundary sample. This count does not use the gate's full polygon area. It
does not establish valid native pixels or image quality.

Keep the public item and both COG versions while the validity rules are resolved. A new COG
must keep the native grid and four band values. It needs a sound mask or nodata rule and must
pass coverage and image checks. Keep the same product ID. Once it is live, update the plan,
approval, and completion report under the publication lock. Check that the other 44 approval
entries stay byte-identical. NRP now rejects new recovery Jobs, including a read-only scratch
inspection Job, due to the account's resource use.

## Native validity review, September 27

The current public COG and retained source orthophoto have the same 307,060 × 599,500 grid,
four float32 bands, no nodata, and no mask. The source has no overviews. Intermediate huge
values in the unmasked COG overviews arise when they average the source's exact 2³² sentinel
with nearby pixels. The 133 sampled COG cells above 1 are not native valid-pixel evidence.
Outside H4, the same COG sample includes 2,105,279 all-zero cells and partially zero cells.

Twenty-five 128 × 128 native source windows, chosen across normal H4 pixels, sentinel cells,
all-zero background, and mixed zero edges, cover 409,600 sampled native pixels. Normal windows
have no zero, sentinel, nonfinite, or other value above 1. Sentinel windows use exact 2³²
values; all-zero and partial-zero windows mark empty or incomplete four-band support. A
candidate native validity mask therefore requires all four bands to be finite, nonzero, and
different from 2³². A full native-grid scan must count these modes and stop for review if it
finds other large values or unexpected band patterns; the sampled windows do not prove the rule
for every pixel.

A 1,024 × 1,024 native transition-window proof applied that mask before COG overview creation.
It retained 646,536 valid and 402,040 invalid pixels. The resulting COG has four float32 bands,
an internal per-dataset mask, and a masked overview. Its native band values and mask match the
source sample exactly. Valid overview values range from 0.00916 to 0.05334; none exceeds 1. The
coverage gate now accepts an explicit internal mask as well as alpha and nodata, with focused
tests for both full and gapped four-band samples. This code change still needs runtime
deployment. The full source COG, boundary coverage, visual review, public asset, plan,
approval, and completion report remain open.

An additional local test copied the same transition window without its mask, opened that copy
for update, and wrote the mask in 256 × 256 windows. All four base bands and the complete mask
then matched the first proof exactly. The versioned
[`h4_native_validity_mask.py`](../../../ingestion/h4_native_validity_mask.py) uses this
windowed method on a disposable local copy. It checks the expected source byte count, native
grid, band type, and absence of earlier masks; records validity counts and a block-order mask
hash; and stops before COG publication if any non-sentinel value lies outside the reviewed -1
to 1 range.

An isolated full-grid Job, `map-h4-cog-native-mask-20260927` (UID
`9adfc238-b916-452b-a764-908cf5cf3d84`), started its source download on
`exp-19-10.sdsc.optiputer.net` on September 27. It pins the 70,120,178,619-byte source TIFF's
ETag `"328638352b00034d60eb3ce9470fa030-8359"` and S3 version `eV-FIsMxC.QgzwCZdIpOiEt3eW8DjBE`
in the preflight. A checked download feeds the windowed mask scan and a lossless four-band COG
conversion. Candidate output goes only to
`derivatives/cog-trials/map-h4-cog-native-mask-20260927/`; a failed scan writes its report and
logs under the separate `derivatives/cog-checkpoints/` path. Both trial prefixes were empty
before launch. The Job reserves 450 GiB local disk, 8 CPUs, and 32 GiB memory for processing;
the node had 3.8 TiB free in a read-only disk probe. Its
[preflight archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/dec16-h4-native-mask-20260927/preflight.tgz)
has SHA-256 `07575099aa2cdf4dab4d5ba8517384d1addb3d7e742b3ad0dc9ba7bea6798d78` and passed S3
readback. The scan stopped before COG conversion when it found out-of-range native values. It
uploaded its report and process log to the checkpoint prefix. No candidate COG, public asset,
or approval state changed.

## Full-grid range result

The terminal scan covered all 184,082,470,000 native cells. It counted 6,685,433,569 cells as
valid under the initial finite, nonzero, non-sentinel mask. It found 4,935 cells with a
non-sentinel band outside -1 to 1. No band was nonfinite. These categories can overlap. The
[full scan report](s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2025-12-16/m3m/DJI_202512161333_007/derivatives/cog-checkpoints/map-h4-cog-native-mask-20260927/mask-report.json)
has SHA-256 `a10ac408b9101b4edb98de638471915ba86af925309242294c38964fc6855ba4`.

An independent range read of native block rows 60,416–60,927 and columns 45,568–46,079 found
all 4,935 out-of-range cells reported by the full scan. They lie within rows 60,850–60,909 and
columns 45,733–45,982. Of these, 4,769 had no zero, sentinel, or nonfinite band, so the old
mask would have marked them valid. They include values below -1. The checked source still has
the pinned 70,120,178,619-byte length, ETag, and S3 version. The revised mask treats any band
outside -1 to 1 as invalid. It admits exactly 4,935 such cells in this block and rejects any
other range anomaly. The expected new full-grid valid count is 6,685,428,800.

Commit `e386f473` adds that bounded rule. Four focused tests pass. A separate test on the
actual 512 × 512 source block retained all four float32 bands, masked the 4,935 anomalies, and
reported no out-of-patch values. The
[range review archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/dec16-h4-native-mask-20260927/range-review.tgz)
has SHA-256 `119d3adbdbc585d280ebe2055e1e2eabbd14783864b962a7a4b3c57843088c0d` and passed exact
S3 readback. It contains the full report, process log, checked job, range read, source block,
local mask report, code, and tests. A new full-grid run must still produce and verify a COG
before any public replacement.

The corrected trial `map-h4-cog-reviewed-range-20260927` (UID
`9e73ab37-975d-43f9-aa3e-ab8f20da3fce`) started on `exp-19-10.sdsc.optiputer.net`. The node had
3,983,507,616 KiB free on XFS. The source size, ETag, and version matched the first trial. The
new trial and checkpoint paths were empty. The script SHA-256 was
`a2ae619a5b49437d16add600a991aee08762b5589a6d9992e26b4f964e0cbbf0`.

The
[trial preflight](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/dec16-h4-reviewed-range-20260927/preflight.tgz)
has SHA-256 `58fa674dcf47ec3f49429a9ff1e6544ff41bc6ebed5f6187b10cea2fe4373fd9`. It passed exact
S3 readback. The Job and script passed live readback before launch. The validator requires
4,935 range anomalies in the reviewed block, none elsewhere, and 6,685,428,800 valid native
cells. No result is claimed from the launch.

## Corrected trial terminal failure

The Job failed at 2026-09-28 06:28:24 UTC. Its source download exited zero. The process
container had a 32 GiB memory limit and was OOM-killed with exit code 137 at 06:28:21 UTC. The
upload container never started. Both the isolated trial and checkpoint S3 prefixes are empty.
The public COG still has its prior 96,054,657,612-byte size, ETag, and version.

The process log completed the native scan of all 184,082,470,000 cells. It found the expected
4,935 reviewed range anomalies, no other range anomalies, and 6,685,428,800 valid cells. The
last log output starts `gdal_translate -of COG` and stops after `0...10...` progress. The Pod
status proves that the process exceeded its memory limit at that stage. It does not identify
the allocation that grew. The full scan takes hours, so it is not a short test loop for a
memory change. Isolate or instrument the COG stage before another full run. Keep the public COG
and failed approval state until a replacement passes native mask, overview, and coverage
checks.

The
[failure evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/dec16-h4-reviewed-range-20260927/failure-evidence.tgz)
has SHA-256 `5a91674e627b00a18832fffd649de3d52b06040e7bf94a0646bec7a923d3ccdd`. Direct S3
readback matched. It contains terminal Job and Pod state, full process log, S3 prefix listing,
and the unchanged public object identity.

## Bounded-cache private retry, September 28

The failed Job set `GDAL_CACHEMAX=4096` MiB for both the mask scan and COG conversion. A local
GDAL 3.13.3 loop applied the same four-band float32 COG options, internal mask, and average
overviews to resized tiles from the reviewed native source block. It screened peak process RSS
against 512 MiB. At 4,096 pixels with eight threads, the explicit 4,096 MiB cache reached
659,161,088 bytes. The 128 MiB cache reached 447,430,656 bytes. At 16,384 pixels, those peaks
were 3,172,220,928 and 465,813,504 bytes, respectively.

The 128 MiB result retained three overviews and matched source base values and mask in three
checked 512-pixel windows. A cluster probe showed that this GDAL build defaults its cache to 5%
of its container memory limit. These tests implicate the explicit large cache as a contributor
to memory growth. They cannot prove the full 307,060 × 599,500 conversion fits or identify the
prior Job's exact peak allocation.

The new private Job `map-h4-cog-bounded-cache-20260928` (UID
`c8c466cb-9c4f-43e3-b291-cfaeb64a9822`) began on `exp-19-10.sdsc.optiputer.net` after source,
script, empty trial prefixes, Job manifest, and diagnostic-path checks. It pins the
70,120,178,619-byte source version `eV-FIsMxC.QgzwCZdIpOiEt3eW8DjBE` and keeps the mask scan's
4,096 MiB cache. Only the COG command uses a 128 MiB cache. The process limit is 64 GiB. The
Job keeps eight COG threads, average overviews, and the internal mask. A probe found
3,983,643,664 KiB free on the node's XFS workspace.

The Job samples cgroup current and peak memory every five seconds to a unique path on the
shared diagnostic PVC so an OOM cannot erase the samples. Candidate output and checkpoints go
to separate private trial paths. The public COG still has its prior size, ETag, and version,
and no public replacement is authorized by this launch.

The
[bounded-cache preflight](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/dec16-h4-bounded-cache-20260928/preflight.tgz)
is 1,564,353 bytes with SHA-256
`d50c140144117dbd211d03b0ee5695f1cc9ff1f883d55778ab9974c914b363ef`. Exact S3 readback passed
before the Job was resumed. The live Job contained the checked manifest fields; Kubernetes
added only defaults and standard annotations. The later terminal review below resolves the Job
result and diagnostic access. Full TIFF validation, native coverage, and publication repair
remain open.

## October 9 diagnostic recovery

Fresh read-only Pacific scratch access recovered the complete bounded-cache memory log. Its
470,120 bytes transfer with SHA-256
`6763e76e115999acebdaba183a7b2e9f0ae93667cda0b5092d0bc6c6177e6bf1`. The 7,580 samples span
September 28, 17:18:42 through September 29, 03:51:09 UTC. Peak memory reaches 68,717,400,064
bytes, close to the 64 GiB process limit. The samples do not identify the allocation cause. The
retained terminal result remains `DeadlineExceeded`, without a published replacement. The
winddown archived and removed the failed Job.

Readable diagnostics are no longer a storage blocker. Select any further isolated conversion
trial from this evidence. Keep the current public COG until complete pixels, mask, overviews,
native coverage, and content readback pass. See the
[verification record](../storage/recovery/task-status-verification-2026-10-09.md).
