# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- thingsboard/chirpstack - matric sensor parsing; earthquake sensor; co2 6 transmit rate;
  EM300-DI pulse counter; add uv sensor to thingsboard from chirpstack;

## Pending Tasks

- [x] storage - create a 'storage/windows' subfolder
  - [x] add a windows-specific script to mount the s3 bucket 'ihv-cenic' to a local drive
        letter
  - [x] add a windows-specific script to mount the cephfs pvc 'ihv-cephfs' to a local drive
        letter
  - June 23, 2026: added Windows PowerShell rclone/WinFsp mount helpers for
    `s3://ihv-cenic` and the CephFS WebDAV endpoint, plus Windows setup docs.
  - Placeholder scan found only tracker/documentation references and the separate
    `dashboard/DASHBOARD.md` dashboard backlog; no storage placeholders need follow-up.
