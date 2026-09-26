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
116 have at least one band set to the 2³² sentinel. None have all four bands equal to zero. The
remaining 29,942 cells are 99.61% of the in-boundary sample. This count does not use the gate's
full polygon area. It does not establish valid native pixels or image quality.

Keep the public item and both COG versions while the validity rules are resolved. A new COG
must keep the native grid and four band values. It needs a sound mask or nodata rule and must
pass coverage and image checks. Keep the same product ID. Once it is live, update the plan,
approval, and completion report under the publication lock. Check that the other 44 approval
entries stay byte-identical. NRP now rejects new recovery Jobs, including a read-only scratch
inspection Job, due to the account's resource use.
