# June 8 and June 17 Big 1 companion source review

The live West Dagster journal still holds both Big 1 captures for the
older family-count check. The retained source reports and native
checkpoints contain no header rows. They match the journal's two
inventory hashes. Neither record can prove the complete five-image
families or the companion exclusions.

The deployed Dagster image and the local checkout have identical source
files for inventory review, header checks, and source qualification.
The local ExifTool reports version 13.55. The deployed image reports
13.59. A local copy of the deployed parser reproduced every required
tag in the two June 8 companion headers and their two paired RGB
headers. All four header hashes match the fresh scan.

A separate reader started a fresh scan of the original West S3 prefixes.
It lists each inventory and checks its hash against the hold. It uses
bounded header ranges, the exact MRK, and conditional multipart metadata
where the existing qualification requires it. The June 8 inventory
matches the held hash and contains 2,947 native image objects, including
two extra camera JPEGs. All 2,947 headers passed the family,
registration, pose, and clock checks. The qualified header set binds
589 five-image families and excludes the two companion JPEGs from
processing. Multipart verification and the June 17 scan remain
open. Both production holds remain in place.

- [Live journal records](source-records.json)
- [June 8 native hold](DJI_202606081054_001-native.json) and [June 17 native hold](DJI_202606171216_001-native.json)
- [Current scan progress](native-refresh-status.json) and [scan log](native-refresh.log)
- [June 8 deployed parser comparison](DJI_202606081054_001-parser-crosscheck.json)
