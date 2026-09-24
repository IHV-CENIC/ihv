# January 17 Cd Companion Orientation Review

Reviewed `DJI_202601171603_002` separately on September 24, 2026. Its sorted S3 source is
`IHV/SORTED/BLOCKS/Cd/2026-01-17/m3m/DJI_202601171603_002/`.

The current direct-ODM approval combines this source with `DJI_202601171530_001`. The combined
mission was already held because the earlier source is oblique. This review does not release
either source for orthomosaic processing.

## Native inventory

The S3 listing has 1,494 direct objects: 298 RGB JPGs, 1,192 spectral TIFFs, and four flight
sidecars. All 1,490 native images group into 298 capture sequences with one RGB and four
spectral bands each. Five groups have a one-second difference between the RGB and spectral
filename timestamps. These make ten incomplete groups under an exact timestamp-and-sequence
stem, but each of the five pairs matches by sequence and point. Do not classify those five
capture sequences as missing bands.

## Camera pitch

An ETag-bound S3 range read fetched the first 65,536 bytes of every RGB JPG. ExifTool read a
DJI `GimbalPitchDegree` from all 298 headers. It found 133 at −60.0° and 165 at −59.9°; none
were missing. The DJI nadir reference is about −90°. Every reviewed RGB image is about 30° from
nadir, beyond the 10° admission limit. The source is therefore an oblique set on its own.

The per-image S3 key, size, ETag, header hash, model, and pitch are in
`tmp/orientation-20260924/jan17-companion-rgb-headers.json` (SHA-256
`d689de60206f224883b60f009a62232679056fc00a914d209fa7ab8827256bca`). The range reads used
`IfMatch` against each listed ETag. Spectral TIFF pitch headers were not sampled; the RGB
evidence is sufficient to exclude the whole set under the orientation policy.

## Decision

Keep `DJI_202601171603_002` and the combined January 17 Cd mission out of direct ODM. Preserve
all source objects, the existing approval record, and the processing hold. This review does not
assess other uses for the oblique imagery.
