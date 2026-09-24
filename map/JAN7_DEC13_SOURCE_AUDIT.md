# January 7 and December 13 Source Audit

Read-only S3 inventory, native-header, catalog, and pgSTAC checks on September 23, 2026. The
working evidence is in `tmp/jan7-dec13-audit-20260923/`. No source, product, catalog, or queue
record changed during this audit.

## January 7 H4 count mismatch

`DJI_202601071353_001` has 1,330 direct objects: 260 complete M3M families (260 RGB JPEGs and
1,040 spectral TIFFs), 26 later RGB-only JPEGs, and four support files. Its MRK file has 260
numbered positions. The first RGB segment runs from 14:08:54 through 14:19:29. The later
segment runs from 14:23:19 through 14:24:22, resets photo sequence numbers to 1 through 26, and
has no matching spectral files or MRK rows. All 286 RGB headers have timestamps and GPS. The
later 26 have unique capture IDs and no ETag overlap with the first 260.

Match the first segment by its filename capture sequence **and** timestamp. MRK row IDs and
that segment's photo IDs both cover 1 through 260. Their elapsed spans are 634.741 and 635
seconds; the largest relative timestamp difference is 0.705 seconds. The 260 matched photo GPS
positions differ from the corresponding MRK positions by a median of 0.002 m and at most 0.004
m. These values show internal agreement between two DJI records; they do not establish absolute
position accuracy. An array index over all 286 JPEGs would mix the two segments.

Every checked RGB header reports a camera pitch from minus 45.0 to minus 44.9 degrees. Keep
this source out of new orthomosaic processing under the whole-oblique-set policy. Preserve all
286 JPEGs and the historical published product. This audit does not establish which RGB frames
the historical ODM run used.

## December 13 E duplicate folders

| Source ID              | Objects per folder | Bytes per folder | Relative name, size, and ETag matches |
| ---------------------- | -----------------: | ---------------: | ------------------------------------: |
| `DJI_202512131430_001` |              1,104 |   11,402,919,973 |                        1,104 of 1,104 |
| `DJI_202512131502_002` |              2,829 |   29,290,174,978 |                        2,829 of 2,829 |

Each ID has folders with and without the space-plus-`E` suffix under
`IHV/SORTED/BLOCKS/E/2025-12-13/m3m/`. All 3,933 corresponding direct objects match in relative
name, size, and ETag. The folders were uploaded at different times. This is strong duplicate
candidate evidence, but multipart ETags are not an independent byte comparison. No deletion is
approved by this audit.

Both spellings have distinct live source dataset IDs and pgSTAC items. Their four derived
dataset IDs and pgSTAC items also exist. The paired published COGs have different sizes and
ETags: 6,605,909,571 versus 6,833,387,237 bytes for `1430_001`, and 2,135,261,221 versus
2,177,656,938 bytes for `1502_002`. All four S3 HEAD checks returned version IDs. Retain both
source folders and all four products until a separate catalog and product decision is made.

## Legacy Cd and H5 inputs

The legacy Cd and H5 source dataset IDs and their Ce and H4 counterparts resolve to the same
retained physical input paths:

| Historical aliases               | Retained input path                                         | Direct objects |
| -------------------------------- | ----------------------------------------------------------- | -------------: |
| Cd and Ce `DJI_202512161124_005` | `IHV/SORTED/BLOCKS/Ce/2025-12-16/m3m/DJI_202512161124_005/` |          1,325 |
| H5 and H4 `DJI_202601081557_002` | `IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/` |          1,724 |

All four source pgSTAC items point to those retained paths. The Cd and H5 historical COGs
remain separate, versioned S3 objects under the Ce and H4 published paths with `legacy-cd` and
`legacy-h5` filenames. Their derived dataset and pgSTAC items still point to them. The Cd COG
is 2,284,835,139 bytes and its Ce counterpart is 2,305,007,355 bytes. The H5 COG is
5,303,652,075 bytes and its H4 counterpart is 6,062,539,810 bytes. Preserve these input paths
and distinct products.

## Decision

Keep every audited object and catalog record. The January 7 count mismatch is explained by a
second RGB-only segment. Treat those 26 photos as unpaired review material. The December 13 E
folders remain duplicate candidates with live references and distinct derived products. The
legacy Cd and H5 input paths remain shared by live historical aliases.
