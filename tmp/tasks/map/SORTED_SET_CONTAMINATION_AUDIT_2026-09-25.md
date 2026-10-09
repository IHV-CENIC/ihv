# Sorted set audit, September 25, 2026

The S3 scan covered 248,372 sorted objects. It found one nested DJI set: an August 7 folder
inside an August 4 set. It also found 24 images with an August 7 date in that folder. The scan
found no other nested DJI, Mini, or i360 set, or direct media date clash. A name or date clash
calls for review; it does not prove which copy to keep.

The nested folder was:

```text
IHV/SORTED/UGCS/Big-3+Big-4/2026-08-04/m3m/DJI_202608041242_006/DJI_202608071139_001/
```

All 28 files in it also occur in this August 7 set:

```text
IHV/SORTED/UGCS/Ca-Cc/2026-08-07/m3m/DJI_202608071139_001/
```

Names, sizes, and S3 ETags matched for all 28 pairs. SHA-256 also matched on each of the two
Mac Studio volumes. The August 7 set had 2,439 objects. The live catalog points to it and to
its ODM product. S3 bucket versioning was on. We held the shared S3 lock, then removed the 28
extra files from S3 and both volumes. S3 readback found no file under the old path and no
change to the August 7 set. We removed the old gallery row and PNG. The gallery now has 435
rows and one row for this capture.

The full scan found more media copies with the same name, size, and ETag in two sorted folders.
An ETag match is a review lead. It is not a full content check for every upload.

| Folder pair                              | Media copies |   Bytes |
| ---------------------------------------- | -----------: | ------: |
| December 13 E `1430_001` / `1430_001 E`  |        1,100 | 11.4 GB |
| December 13 E `1502_002` / `1502_002 E`  |        2,825 | 29.2 GB |
| December 13 Cd `images/` / `1614_003 Cd` |          310 |  3.8 GB |
| December 13 Cd `images/` / `1639_004 Cd` |          294 |  3.5 GB |
| January 8 H5 `images/` / `1523_001`      |          570 |  6.4 GB |

There were also 192 Ce and one P matches under `_correction_backups/`. Those are backup files,
outside this source cleanup. At scan time, the five source pairs called for local and S3 checks
plus a catalog link review before any copy was removed. The next full sorted report now flags
media copied across folders, even if the folder names differ. Each set report flags nested
capture folders and files with a date that clashes with the sorted date. It also flags a file
whose time is before the set start on the same date.

The E rows above describe the scan before repair. A later check found all 3,933 duplicate E
source files back on S3 and on the external Studio volume. All local file pairs matched byte
for byte. We removed the extra local files and the current S3 versions. The two E gallery rows
for duplicate paths are gone. The two canonical source rows and all four distinct COGs remain.
See [JAN7_DEC13_SOURCE_AUDIT.md](JAN7_DEC13_SOURCE_AUDIT.md). At that checkpoint, the Cd and H5
`images/` rows still needed source and product lineage review.

That review is now complete. All 1,174 Cd and H5 `images/` JPEGs matched their capture-folder
peers byte for byte on the Studio. Their source aliases were retired. Both RGB mosaics remain
published with source links to the real capture sets. We removed the 1,174 extra files from the
external backup and S3, then removed the two old gallery rows. The public gallery has 431 rows.
See [CD_H5_IMAGES_RECONCILIATION.md](CD_H5_IMAGES_RECONCILIATION.md).

The detector is now live in Dagster under digest
`sha256:fe871f5e9f17e2611d21dca2622bb84bdc1051034bbda19ff43fc358f21cc854`. The run launcher and
both service Deployments use it. See
[SORTED_SET_DETECTOR_ROLLOUT.md](SORTED_SET_DETECTOR_ROLLOUT.md).
