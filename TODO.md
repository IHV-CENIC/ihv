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

- [x] Split local ExifTool embedded-GPS extraction from shared result and summary contracts
  while preserving loader behavior.

- [x] Split unsorted embedded-GPS cache path/read/write ownership from extraction orchestration
  while preserving cache reuse and metadata payloads.

- [x] Split sidecar altitude parsing from GPS point and metadata serialization helpers while
  preserving intake report payloads.

- [x] Remove metadata-report helper aliases and point the report orchestrator directly at
  metadata_report_files while preserving sorted-report behavior.

- [x] Split pre-upload reconcile CLI, report-driven move execution, and rclone runtime helpers
  into focused owner modules while preserving quarantine-first behavior.

- [x] Split the oversized unsorted review-table regression module into focused row/rendering and
  artifact/decision suites while preserving shared report fixtures.

- [x] Split review-table row construction from row summary/count ownership and update direct
  imports while preserving review artifacts.

- [x] Split field-capture sensor/KML source parsing from schedule calibration and output
  orchestration while preserving the cached planning payload.
