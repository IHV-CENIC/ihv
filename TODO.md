# TODO — Implement the README plan

\***\*DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH\*\***

\***\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\***

\***\*SPLIT FILE EDITS INTO CHUNKS TO AVOID LINT ERRORS\*\***

\***\*IF YOU HAVE ERRORS AFTER EDITS, INCREMENTAL FIXES NOT BIG ONES\*\***

\***\*NEVER USE SLEEP COMMANDS >60 SECONDS\*\***

\***\*DON'T BE LAZY!\*\***

---

## Pending Tasks

- [x] audit all project docs and update gitlab auth instructions to reflect the current working
      setup (especially regarding building/pushing images); ensure no secrets are exposed in
      repo or docs; ensure any stale information in the docs has been updated - [x] audit all
      project scripts and code for out-dated gitlab auth methods or secrets and update to
      reflect the current working setup; ensure no secrets are exposed in repo or code; ensure
      any stale code has been updated

- [x] files/folders added to .gitignore - confirm that they are removed from repo history and
      not committed

- [ ] use markdownlint after prettier's formatting rules so that '- [/]' is treated the same as
      '- [ ]' and '- [x]' for indentation, etc.

- [ ] audit project documentation for accuracy and completeness; confirm that all filenames,
      paths, and instructions are up to date with the current state of the codebase and
      workflows; update as needed; ensure that any new scripts or tools added to the repo are
      reflected in the documentation

- [x] unsorted media script: replace the current set timestamp line (currently showing the time
      it was processed) with a line for the date that set was created; this can be done by
      looking at the metadata of the earliest file in the set; also parse the filename (i.e.
      I360/DCIM/Camera01/VID_20250828_125403_00_002.insv -> 2025-08-28 and
      M3M/DJI_202602081748_004 -> 2026-08-08) if it contains a date; note a filename and
      metadata date discrepancy in the report if they differ by more than a day;
  - [x] in the 'changes since last scan' section of the report, don't list every single file,
        just summarize the number of files added/changed/deleted and then list any
        discrepancies from the scan

- [x] make a schedule for drone flights - order by which blocks are prioritized (blocks with
      sensors, blocks with green shading, blocks with red outlines lowest); what is the est.
      flight time for each block (roughly double the UGCS predicted time), etc.; determine what
      flight intervals are possible based on the total time to do all blocks desired so we can
      determine the schedule (i.e. do we cover some weekly, some monthly, etc); the flight time
      for the Cd block is roughly 45 minutes, scale this based on the area of the other blocks
      to estimate their flight times
  - [x] generate a similar schedule for i360 video recording; compare the length of the
        recorded videos with gps metadata to the block size and estimate how long it will take
        to record the same blocks/tiers as the drone schedule

- [x] /notebooks folder moved to root; create notebooks/README.md and move all
      notebook-specific instructions there; update this README to point to that for any
      notebook-related instructions;
  - [x] add section to notebook on creating/mounting a rook-cephfs volume for local storage
        that is persistent (<https://nrp.ai/documentation/userdocs/storage/ceph/>)

- [x] revise the unsorted media processing script to create a json report in s3 bucket
      ihv-cenic in /\_test/ that is persistent; have it create a tree of files/dirs in the
      unsorted folder to be processed; then copy/process metadata file by file, deleting the
      local copies after processing and before copying the next one so the storage used never
      exceeds the pod's limits; have the json report be persistent - subsequent runs check
      existing files/folders against the records and track changes/deletions; when scan
      finished also generate plaintext report as currently, with added section detailing
      changes/deletions since last scan; confirm the scripts runs successfully and the report
      is generated and updated correctly; add documentation about the report and how to use it
      to track the unsorted media processing.

- [x] update s3 mount script(s):
  - [x] make sure all project scripts referencing the local s3 mount use ~/mnt/ihv-cenic (and
        not the previous s3-splat bucket); don't hardcode the full path with my username
  - [x] mount with aggressive directory/stat caching

- [x] update all scripts to avoid these warnings:

  Warning: [container-must-meet-memory-and-cpu-ratio] container `s3-sync` cpu limit `500m` is
  higher than the maximum allowed ratio of `1.2` Warning:
  [container-must-meet-memory-and-cpu-ratio] container `s3-sync` memory limit `512Mi` is higher
  than the maximum allowed ratio of `1.2`

- [x] add resource requests/limits to qdrant restart CronJob and validate manual trigger

- [x] add targeted coverage for the remaining integration-heavy `mcp/src/ihv` modules and
      helper scripts that still sit below the changed-file 80% threshold
  - Current uncovered follow-ups from the latest saved report are
    `mcp/src/ihv/image_extract.py`, `mcp/src/ihv/image_indexer.py`, `mcp/src/ihv/indexer.py`,
    `mcp/src/ihv/mcp_server.py`, and `scripts/build_i360_embedded_table.py`.

- [x] Code ingestion
  - [x] Parse repo files, chunk by symbols (functions/classes)
  - [x] Add metadata: `language`, `module`, `repo_path`, `line_start/line_end`
- [x] Images
  - [x] Generate captions/OCR text, embed that text
  - [x] Store references to original image files
- [x] Video
  - [x] Extract transcript (ASR), scene/keyframe captions, OCR
  - [x] Chunk by time ranges and store `t_start/t_end`

## Security hardening (minimum safe posture)

- [x] Enforce least privilege
  - [x] MCP tools are read-only (`search`, `fetch` only)
- [x] Mitigate prompt injection via retrieved content
  - [x] Keep system prompts strict about tool output
  - [x] Treat retrieved text as untrusted data
- [x] Add basic access control (if exposed beyond localhost)
  - [x] API key or network allowlist
  - [x] Consider per-user/project scoping via metadata filters
