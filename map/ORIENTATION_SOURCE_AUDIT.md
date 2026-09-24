# Orientation screen for failed and active ODM sources

On September 24, 2026, the live September approval contained 62 candidates: 50 completed, 11
failed, and one active processor retry. Nine entries had failed processors or an active
processor and lacked the new versioned orientation preflight. This read-only screen covers
those nine entries. The three existing oblique holds remain separate.

The scan listed each approved source prefix and selected root RGB JPG files by the M3M native
naming rule. It read the first 65,536 bytes of each JPG. An S3 `IfMatch` guard required the
listed ETag for each read. ExifTool read DJI `GimbalPitchDegree` and camera model. DJI pitch
near −90° is nadir. A difference over 10° from −90° fails this RGB header screen. The final
admission rule checks ODM-parsed pitch for every selected image.

All 4,555 selected RGB headers had numeric pitch and an M3M model. For each entry, the RGB
count times five matched the approved native image count. This screen checks RGB orientation
and family counts. A new ODM metadata preflight must still verify every selected image, the
parser cache, and source bytes before a processor retry.

| Approved source                         | RGB headers | Over 10° from nadir | Result                                                           |
| --------------------------------------- | ----------: | ------------------: | ---------------------------------------------------------------- |
| May 27 Big 2 group                      |       1,126 |                 178 | Hold the combined input. Oblique source: `DJI_202605271323_002`. |
| February 8 Cb `DJI_202602081207_002`    |         513 |                 513 | Hold the whole set.                                              |
| February 8 Cb+Cc `DJI_202602081241_003` |         697 |                 298 | Mixed view. The processor was active at this check.              |
| February 8 P `DJI_202602081513_001`     |         303 |                 302 | Hold the whole set.                                              |
| July 24 Ca–Cc `DJI_202607241118_012`    |         480 |                   0 | RGB screen passes. Require a new metadata preflight.             |
| July 24 F `DJI_202607241154_013`        |         194 |                   0 | RGB screen passes. Require a new metadata preflight.             |
| August 7 B-North `DJI_202608071204_002` |         308 |                   0 | RGB screen passes. Require a new metadata preflight.             |
| August 7 P+Q `DJI_202608071222_003`     |         348 |                 123 | Hold the whole set.                                              |
| May 25 Big 1 `DJI_202605251238_002`     |         586 |                   0 | RGB screen passes. Require a new metadata preflight.             |

The February 8 Cb set has pitch −65.0° to −64.9°. The active Cb+Cc set has 399 nadir images,
211 near −65°, and 87 near −45°. February 8 P has one nadir image and 302 near −65°. May 27 Big
2 reaches −17°, and August 7 P+Q reaches −70.7°. This audit submitted no processor retry. The
February 8 Job had one active Pod at 18:26 UTC while a checkpoint decision remained pending.
Its upload stage can publish a successful run automatically.

Evidence: `tmp/orientation-20260924/processor-source-header-audit.ndjson` has each selected
key, size, ETag, last-modified time, header hash, model, and pitch, plus an inventory hash for
each entry. Its SHA-256 is `5d6b1cfa46d99606eb693fef3fcab6c3eea87cdf9e7a8f84e7c020712fdf6712`.
The scan read the approval at
`ortho-completion-controller-v23-20260923-ltjbf:/work/ortho-completion-20260918/approval.json`.
`tmp/orientation-20260924/feb8-active-job-20260924.json` records the live Job status. Recheck
object identities before any future processor attempt.
