# Cd and H5 `images/` source cleanup

The September 25 S3 scan found 604 Cd JPEGs in `m3m/images/`. Every file also existed in one of
two Cd capture folders: 310 in `DJI_202512131614_003 Cd` and 294 in `DJI_202512131639_004 Cd`.
The H5 `m3m/images/` folder held 570 JPEGs. Each also existed in `DJI_202601081523_001`. Names,
sizes, and single-part ETags matched. A full byte check on the Mac Studio matched all 1,174
file pairs. These `images/` folders were absent from the NVMe volume; the external backup held
them.

The live catalog had a source record for each `images/` folder and one published RGB mosaic for
each source record. We kept the two mosaics. We changed their source links as follows:

| Mosaic record                                   | Current source links             |
| ----------------------------------------------- | -------------------------------- |
| `derived-odm-cd-20251213-rgb-pair-alternate`    | Both December 13 Cd capture sets |
| `derived-odm-h5-202601081523-001-rgb-alternate` | January 8 H5 `1523_001` set      |

The Cd mosaic uses the existing Cd mission source as its set ID and lists both capture IDs in
`derived_from`. The H5 mosaic uses its one capture ID. Both product records and STAC items now
show those links. The former `drone-rgb-image-...-images` source IDs and
`derived-odm-...-images` product IDs were retired in one catalog transaction. A rollback test
passed first. Audit rows retain the old records and the change. Public STAC returns 404 for all
four old IDs and 200 for the two current mosaic IDs.

We kept both COG URLs and bytes. The Cd COG is 6,403,361,332 bytes; the H5 COG is 2,688,032,206
bytes. S3 HEAD readback matched the saved ETags and version IDs. After the catalog change, we
held the shared S3 lock and removed the 1,174 duplicate JPEGs from the external backup and
their current S3 versions. The three capture folders remained unchanged. The two old gallery
rows and plots were then removed. The public gallery now has 431 rows and shows the three
capture folders.
