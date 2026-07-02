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

- [x] simplify sorter set-date candidate collection out of cache bookkeeping
  - [x] moved candidate collection into a focused set-date candidate collection owner
  - [x] retargeted set-date resolution/tests to the owner while leaving cache primitives stable

- [x] simplify sorter orchestration facade by moving discovery to an owner module
  - [x] moved discovery helpers into a focused orchestration discovery owner
  - [x] retargeted internal callers/tests to owner modules and removed the broad orchestration facade

- [x] simplify sorter final-output request ownership out of long writer arguments
  - [x] replaced the final-output writer's long argument list with a typed request object
  - [x] retargeted the CLI and final-output coverage to the request object

- [x] simplify sorter set-processing request ownership out of CLI entrypoint
  - [x] moved CLI-to-processing request construction into the per-set processing owner
  - [x] retargeted the CLI to the request builder and added direct request-builder coverage

- [x] simplify sorter GPS settings ownership out of CLI entrypoint
  - [x] moved exiftool resolution and GPS sampling normalization into a focused orchestration owner
  - [x] retargeted the CLI to the GPS settings owner and added direct settings coverage

- [x] simplify sorter run-setup ownership out of CLI entrypoint
  - [x] moved input-context resolution, path validation, output-path resolution, and progress
        construction into a focused orchestration setup owner
  - [x] retargeted the CLI to the setup owner and added direct run-setup coverage

- [x] simplify sorter initial-output ownership out of CLI entrypoint
  - [x] moved previous-report loading, startup report header, and startup progress writes into a
        focused orchestration output owner
  - [x] moved discovered-set header rewriting out of the CLI and added direct output-lifecycle coverage

- [x] simplify sorter reuse-index ownership out of reuse decision module
  - [x] moved previous-report reuse index dataclass and builder into a focused owner module
  - [x] retargeted processing and reuse tests to the index owner without keeping stale wrappers

- [x] simplify sorter inventory preparation ownership out of run setup support
  - [x] moved inventory, media-metadata cache, tree, and diff preparation into a focused
        orchestration inventory owner
  - [x] kept the public orchestration facade stable and added direct inventory preparation coverage

- [x] simplify sorter final-output writing ownership out of run setup support
  - [x] moved final plaintext summary, JSON report, and completion progress writes into
        `scripts.ihv_sorter.orchestration_final_outputs`
  - [x] kept the public orchestration facade stable and added direct final-output coverage

- [x] simplify sorter fresh set processing ownership out of reuse decision loop
  - [x] moved fresh assignment, date resolution, waypoint lookup, and successful report
        construction into `scripts.ihv_sorter.orchestration_set_fresh`
  - [x] retargeted the reuse/failure processing loop and fresh sampling coverage to the new owner

- [x] simplify sorter set-processing result append ownership out of processing flow
  - [x] moved reused, failed, and completed set appends plus processed-set progress into
        `scripts.ihv_sorter.orchestration_set_results`
  - [x] retargeted processing flow and failure/reuse orchestration coverage to the result owner

- [x] simplify sorter failed structured-report ownership out of successful set assembly
  - [x] moved failed structured report records into
        `scripts.ihv_sorter.set_report_failures`
  - [x] retargeted failed-record orchestration and regression coverage to the new owner

- [x] simplify sorter sidecar-aware reuse refresh policy out of prior-record reuse
  - [x] moved stale GPS refresh policy into
        `scripts.ihv_sorter.set_reuse_refresh_policy`
  - [x] retargeted reusable-set policy and refresh regression coverage to the new owner

- [x] simplify sorter set-reuse fingerprint comparison ownership out of inventory path helpers
  - [x] moved fingerprint compatibility comparison into
        `scripts.ihv_sorter.set_reuse_fingerprints`
  - [x] retargeted reusable-set policy and comparison regression coverage to the new owner

- [x] simplify sorter per-set processing ownership out of orchestration facade
  - [x] moved `SorterSetProcessingRequest`, fresh processing, reuse, failure, and progress
        completion helpers into `scripts.ihv_sorter.orchestration_set_processing`
  - [x] retargeted the sorter CLI and orchestration-flow tests to the processing owner

- [x] simplify sorter failed-set report-line ownership out of report composition
  - [x] moved failed-set plaintext rendering into `scripts.ihv_sorter.report_section_failed_set`
  - [x] retargeted report composition and failed-rendering regression coverage to the new owner

- [x] simplify sorter report_sections module by moving remaining report-line owners
  - [x] moved set-created plaintext rendering into `scripts.ihv_sorter.report_section_set_created`
  - [x] moved start/end position plaintext rendering into `scripts.ihv_sorter.report_section_positions`
  - [x] removed the obsolete `scripts.ihv_sorter.report_sections` module and retargeted callers

- [x] simplify sorter chunk report-line ownership out of broad report sections
  - [x] moved generic range formatting plus filename and video-point chunk line rendering into
        `scripts.ihv_sorter.report_section_chunks`
  - [x] retargeted complete report composition and chunk rendering regression coverage to the
        new owner

- [x] simplify sorter routing-detail report-line ownership out of broad report sections
  - [x] moved routing notes, GPS warnings, assignment evidence, nearest-block hints, and waypoint
        line rendering into `scripts.ihv_sorter.report_section_routing_detail`
  - [x] retargeted complete report composition and rendering regression coverage to the new owner

- [x] simplify sorter GPS seam report-line ownership out of broad report sections
  - [x] moved GPS seam plaintext rendering into `scripts.ihv_sorter.report_section_gps_seam`
  - [x] retargeted complete report composition and rendering regression coverage to the new owner

- [x] alert manager: alert semantics - add state: send failure only on OK -> failing
      transition, and optionally send a recovery email on failing -> OK. The current wrapper
      has no state or dedupe

- [x] simplify sorter GPS seam ownership by moving seam analysis out of generic range helpers
  - [x] moved folder seam detection into `scripts.ihv_sorter.set_report_gps_seam`
  - [x] retargeted report assembly and seam tests to the new owner module
