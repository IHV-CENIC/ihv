# January 7 and December 13 Source Audit

Read-only S3 inventory, native-header, catalog, and pgSTAC checks on September 23, 2026. The
working evidence is in `tmp/jan7-dec13-audit-20260923/`. No source, product, catalog, or queue
record changed during that audit. The September 24 reconciliation below supersedes its initial
retention decision.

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

At the time of the audit, each ID had folders with and without the space-plus-`E` suffix under
`IHV/SORTED/BLOCKS/E/2025-12-13/m3m/`. All 3,933 corresponding direct objects matched in
relative name, size, and ETag. The folders were uploaded at different times. The audit alone
did not authorize deletion.

At audit time, both spellings had distinct source dataset IDs and pgSTAC items. Their four
derived dataset IDs and pgSTAC items also existed. The paired published COGs have different
sizes and ETags: 6,605,909,571 versus 6,833,387,237 bytes for `1430_001`, and 2,135,261,221
versus 21,776,569,388 bytes for `1502_002`. All four S3 HEAD checks returned version IDs. These
different COGs require separate product records, even though their source folders are
duplicates.

## Legacy Cd and H5 inputs

The legacy Cd and H5 source dataset IDs and their Ce and H4 counterparts resolve to the same
retained physical input paths:

| Historical aliases               | Retained input path                                         | Direct objects |
| -------------------------------- | ----------------------------------------------------------- | -------------: |
| Cd and Ce `DJI_202512161124_005` | `IHV/SORTED/BLOCKS/Ce/2025-12-16/m3m/DJI_202512161124_005/` |          1,325 |
| H5 and H4 `DJI_202601081557_002` | `IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/` |          1,724 |

At audit time, all four source pgSTAC items pointed to those retained paths. The Cd and H5
historical COGs remain separate, versioned S3 objects under the Ce and H4 published paths with
`legacy-cd` and `legacy-h5` filenames. Their derived dataset and pgSTAC items now identify them
as alternate Ce and H4 reconstructions. The Cd COG is 2,284,835,139 bytes and its Ce
counterpart is 2,305,007,355 bytes. The H5 COG is 5,303,652,075 bytes and its H4 counterpart is
6,062,539,810 bytes. Preserve these input paths and distinct products.

## September 24 reconciliation

The January 7 count mismatch is explained by a second RGB-only segment. Treat those 26 photos
as unpaired review material and keep the whole-oblique-set processing hold.

Before changing December 13 storage, a second live inventory confirmed all 3,933 relative
names, sizes, and ETags matched. None of these direct source objects had a multipart ETag. Six
representative objects, three from each pair, were read in full from both folders; their
SHA-256 digests matched, and their computed MD5 digests matched the corresponding ETags. The S3
bucket is versioned. Each current source key in the duplicate folders had one latest version.
The version-specific deletion plan excluded historical tombstoned ODM derivative keys.

The catalog repair used one database transaction. It retired the two space-plus-`E` source IDs
and the Cd and H5 source IDs, including their pgSTAC items and related source-path, footprint,
and review-queue aliases. The Ce and H4 source records remain attached to their actual retained
input paths. Four distinct alternate COGs remain at their original URLs with corrected product
IDs and canonical `source_set_id` and `derived_from` values:

| Retired product ID                 | Current product ID                          | Canonical source block |
| ---------------------------------- | ------------------------------------------- | ---------------------- |
| `derived-odm-e-202512131430-001-e` | `derived-odm-e-202512131430-001-alternate`  | E                      |
| `derived-odm-e-202512131502-002-e` | `derived-odm-e-202512131502-002-alternate`  | E                      |
| `derived-odm-cd-202512161124-005`  | `derived-odm-ce-202512161124-005-alternate` | Ce                     |
| `derived-odm-h5-202601081557-002`  | `derived-odm-h4-202601081557-002-alternate` | H4                     |

After catalog readback, the exact 1,104 and 2,829 planned current source versions in the two
space-plus-`E` folders were deleted. A second live pass found zero current objects in those
folders and confirmed both canonical inventories still match the saved names, sizes, and ETags.
Historical tombstoned derivative keys were left alone. Public STAC search shows all eight
retired IDs absent, the four canonical source IDs and four corrected product IDs present, and
the corrected product lineage. All four alternate COG URLs still return HTTP 200 with their
original sizes and ETags. Evidence and guarded scripts are in
`tmp/dec13-alias-reconcile-20260924/`, including `duplicate-version-plan.json`,
`sample-hashes.json`, and `public-readback.json`.

## September 25 reupload repair

The nightly backup sent both space-plus-`E` folders to S3 again. The external Studio volume
still held those folders. The NVMe volume held neither 2025 source folder. A new S3 scan found
the same 3,933 direct objects in each canonical and duplicate pair. Names, sizes, and ETags
matched. Each ETag was a single-part MD5. A full local byte comparison matched every duplicate
file to its canonical peer on the external volume.

Under the shared S3 lock, we removed the 3,933 extra local files and their current S3 versions.
The two canonical folders still hold 3,933 S3 objects. We kept the distinct published COGs and
their corrected catalog records. We removed the two stale duplicate gallery rows and plots. The
public gallery now shows one source row per E capture. Its full manifest has 433 rows after
this repair and the separate August 7 nested-copy cleanup.
