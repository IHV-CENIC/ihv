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

- [x] Split BM25 cache refresh and Qdrant scroll fallback from hybrid retrieval orchestration
  while preserving search results.

- [x] Split Dagster validation, review, and smoke defaults from core ingestion defaults while
  preserving run-config payloads.

- [x] Split review-table Markdown rendering from report and artifact orchestration while
  preserving operator preview and CSV outputs.

- [x] Split derivative job planning from derivative report file I/O while preserving planned
  product payloads.

- [x] Split extractor requirement planning from external output execution while preserving
  sorted and unsorted metadata report payloads.

- [x] Split video frame extraction from audio transcription and transcript segment construction
  while preserving video indexing outputs.

- [x] Split Kubernetes failure-alert state persistence from SMTP delivery while preserving
  wrapper transition behavior.

- [x] Split sorted embedded-GPS payload construction from extraction/cache orchestration while
  preserving sorted report metadata.

- [x] Split reusable indexer CLI argument registration from parser-spec assembly while preserving
  all indexer command options.

- [x] Split generic chunk-windowing helpers from path and chunk-record utilities while preserving
  page and artifact chunk outputs.

- [x] Split spatial-assignment payload serialization from GPS polygon matching while preserving
  assignment and review outputs.

- [x] Split retrieval score fusion, parent deduplication, and reranking from
  payload/candidate support while preserving hybrid search ordering.

- [x] Split indexing progress-state helpers from shared runtime orchestration while preserving
  indexer state and result counts.

- [x] Split Nextcloud public-share URL parsing from the WebDAV client while preserving
  listing behavior.

- [x] Split macOS installer environment-scaffold generation from LaunchAgent installation
  orchestration while preserving all install modes and credential files.

- [x] Split sorted-set coordinate evidence summaries from metadata assembly while preserving
  sorted report payloads.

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
