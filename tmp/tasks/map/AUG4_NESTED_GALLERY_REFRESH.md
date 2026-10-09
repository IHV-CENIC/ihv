# August 4 nested capture gallery refresh

The sorted August 4 `DJI_202608041242_006` folder contains a nested physical capture named
`DJI_202608071139_001`. The public gallery already had separate plots for the parent and the
nested capture, but both entries were dated August 4. The parent plot contained 500 GPS
positions. The nested plot contained 487 positions.

On September 25, the saved sorted metadata partial reports from run
`b5414bfb-db40-4f42-8849-8634c11d8062` were checked against the current S3 source prefix. All
3,107 keys, sizes, ETags, and modification times matched: 3,079 direct files and 28 nested
files. The report SHA-256 digests were
`647752b8fe6eab2a9a7e6215020c71a6022e03f5533ffc0dd9477510fc6680fc` and
`99e502213d8f42cab3aef365a5c52303fe8a9a09e3e1ad2384382e7788263ddb`, respectively.

The deployed Dagster image
`sha256:f34695bad7da3888b0e8c34469d1e909e16f935614b01dc64a1159eca4341d6d` projected the two
reports and published a partial gallery refresh. The public manifest still contains 436
entries, with no removals; only these two entries changed. The parent remains dated August 4
with 500 plotted positions. The nested entry is now dated August 7 with 487 positions. The
public manifest exactly matched S3 readback. Its new PNG was visually inspected and an
anonymous GET matched the S3 image SHA-256
`704a2a9b024de1468a1ed0ef4574fd12631bd965f0fcdbbb713ee82829ee6db3`.

This was an interim state. The 28 nested files also existed in the August 7 `Ca-Cc` set. The
names, sizes, and S3 ETags matched. SHA-256 matched on both Mac Studio volumes. On September
25, we removed the nested copies from S3 and both volumes. We held the shared S3 lock. Bucket
versioning was on. The August 7 set still has 2,439 objects. Its source and ODM product remain
in the live catalog. We removed the old gallery row and PNG. The manifest now has 435 rows,
with one row for this capture. The old partial report records a path that no longer exists. See
[SORTED_SET_CONTAMINATION_AUDIT_2026-09-25.md](SORTED_SET_CONTAMINATION_AUDIT_2026-09-25.md).
