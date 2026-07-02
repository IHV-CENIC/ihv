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

- [x] alert manager: alert semantics - add state: send failure only on OK -> failing
      transition, and optionally send a recovery email on failing -> OK. The current wrapper
      has no state or dedupe

- [x] simplify sorter GPS seam ownership by moving seam analysis out of generic range helpers
  - [x] moved folder seam detection into `scripts.ihv_sorter.set_report_gps_seam`
  - [x] retargeted report assembly and seam tests to the new owner module
