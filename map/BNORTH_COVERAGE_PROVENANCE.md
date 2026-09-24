# June 26 B North coverage check

The B North ODM product used `DJI_202606261337_008`. The old plan gave it the 52.9443% GPS area
estimate for `DJI_202606261144_004`. Its input and `derived_from` named 008. Its GPS area
fields named 004. This error did not change the COG.

## Source check

The batch approval lists only 008 as an input. Its S3 folder has 592 JPGs and 1,440 TIFs. It
also has eight other files. The 004 folder has eight MP4s and eight SRTs. The old GPS review
has a row for 008. That row gives a 99.5068% area ratio and source manifest SHA-256
`0714e7698094df7bc5d5d850a673946bafcd50ca47c0d8db6def655bee4ea211`.

The row's ratio equals the best member ratio and the full group ratio. The group's area is
28,496.199 m². The boundary area is 28,637.440 m². The ratio and areas agree. ODM used 008
alone; the other group members were not ODM inputs.

## Catalog update

On September 24, a new public COG range read passed. TiTiler and GDAL checks also passed. The
new plan and check record are in
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/ortho-completion-20260918/corrections/`.
Both names start with `bnorth-coverage-20260924-`. S3 readback matched both files. The old
approval and plan remain in place. The old plan's SHA-256 is
`f1468d87aedcf42d560354987b22d97e694564062bd3b0a0750e48cbc9daaeeb`. The new plan SHA-256 is
`f23b863c4feeb0f98f979b7578ab477b6f4b99f652a0fd204cb145b77bfa63d0`.

The catalog writer updated the product and its STAC item under the media inventory lock. Its
ID, input link, COG URI, and creation time stayed the same. The COG has an S3 modification time
of September 21, before this repair. Its S3 ETag is `"3acd073a81b96cd3f839d493d8ac9691-1207"`,
and its size is 10,123,069,463 bytes. A new public STAC read shows 008 and the 99.5068% GPS
area estimate. A separate raster alpha check found 99.6211% coverage on its grid. These values
do not show absolute position accuracy.

The `derived_from` ID still has no source record. The source-record task in `TODO.md` tracks
that link. The plan builder now rejects a single-input plan if its GPS area source names a
different capture.
