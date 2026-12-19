# June 8 and June 17 Big 1 companion source review

The live West Dagster journal still holds both Big 1 captures for the older family-count check.
The retained source reports and native checkpoints contain no header rows. They match the
journal's two inventory hashes. Neither record can prove the complete five-image families or
the companion exclusions.

The deployed Dagster image and the local checkout have identical source files for inventory
review, header checks, and source qualification. The local ExifTool reports version 13.55. The
deployed image reports 13.59. A local copy of the deployed parser reproduced every required tag
in the two June 8 companion headers and their two paired RGB headers. All four header hashes
match the fresh scan.

A separate reader scanned both original West S3 prefixes. It checked each inventory hash
against the hold before and after the scan. It used bounded header ranges, the exact MRK, and
conditional multipart metadata.

| Source        | Headers | Complete families | Excluded companion JPEGs | Multipart layouts |
| ------------- | ------: | ----------------: | -----------------------: | ----------------: |
| June 8 Big 1  |   2,947 |               589 |                        2 |             2,926 |
| June 17 Big 1 |   2,757 |               551 |                        2 |             2,674 |

Both reports passed the family, registration, pose, and clock checks. ExifTool 13.59 matched
the four sampled headers for June 17. Each sample matched the fresh scan's header hash and
required tags. The follow-up production journal read still shows both exact older holds.

The isolated preview used the current Map boundary file, six qualified reports from the
journal, and the two fresh reports. It selected 585 June 8 and 547 June 17 Big 1 families. It
also suppressed the existing Big 2 choices on both dates. The overlap rule flagged nearly all
of each smaller Big 2 contribution as a possible repeated attempt. In each Big 1 flight, only
exposure families 1 through 3 have camera centers inside the Big 2 boundary. Families 1 and 2
are at takeoff height. Family 3 has the `point0` filename marker and is about 50 m above
takeoff. Family 4 begins the Big 1 run about 840 m away.

A second isolated replay omitted those six families from area discovery. Both Big 1 selections
kept the same members and family counts. All six existing Big 2–4 selections kept identical
SHA-256 hashes. The full native reports retain all families. Both production holds remain in
place until the maintained admission path can apply and verify the reviewed exclusion.

- [Live journal records](source-records.json)
- [June 8 native hold](DJI_202606081054_001-native.json) and
  [June 17 native hold](DJI_202606171216_001-native.json)
- [Current scan progress](native-refresh-status.json) and [scan log](native-refresh.log)
- [June 8 deployed parser comparison](DJI_202606081054_001-parser-crosscheck.json)
- [June 17 deployed parser comparison](DJI_202606171216_001-parser-crosscheck.json)
- [June 8 full review](DJI_202606081054_001-replay-summary.json) and
  [June 17 full review](DJI_202606171216_001-replay-summary.json)
- [Post-scan journal read](post-scan/source-records.json)
- [Same-day selection preview](post-scan/same-day-preview.json)
- [Adjacent-area camera centers](post-scan/adjacent-area-families.json)
- [Exact selection comparison](post-scan/same-day-launch-trim-exact.json)
- [Focused workflow checks](post-scan/workflow-tests.log)
