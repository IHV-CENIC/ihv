# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- thingsboard/chirpstack:
  - generate chirpstack.json: export all sensor configurations and document in this file
  - create CHIRPSTACK.md - document ihv's chirpstack implementation, including all sensors
  - matric sensor parsing - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - earthquake sensor - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - co2 6 transmit rate - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - EM300-DI pulse counter - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate
  - add uv sensor to thingsboard from chirpstack; review product documentation and confirm
    configuration in thingsboard/chirpstack is accurate

## Pending Tasks

<!-- working-on: Remove the map.ingestion package-level lazy compatibility facade and point callers at owning submodules. -->
- [/] Remove the `map.ingestion` package-level lazy compatibility facade and point callers at
      owning submodules.

- [x] Remove redundant embedded-GPS parser compatibility re-exports and point callers/tests at
      the shared parser owner.

- [x] Remove the `review_action_s3` compatibility facade and point callers, tests, and docs at
      the direct review-action report owner.

- [x] Publish the Dagster sorted-media mismatch apply report to the S3 report root so the
      backup machine can pull it directly before its local upload.
- [x] Update the sorted-media Dagster report pipeline to use current unsorted intake logic and
      regenerate the live report.
