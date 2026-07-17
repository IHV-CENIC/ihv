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
  - add rainfall data to soil moisture dashboards

- shade - quantify sunlight dappling
- look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side of
  leaf = less green

## Pending Tasks

- [x] we have updated a lot of code recently, let's make sure it's all pushed live and verified
  - Source verification: `a3503a15abd3c28ba263c72b041103a256c0e68d` matches `main` on both
    GitLab and the GitHub mirror.
  - Public map verification: `/`, `/healthz`, STAC search (12 entries), 44 boundaries, 40
    sensors, and the F NDVI TiTiler tile all returned HTTP 200 in a fresh browser session with
    zero console errors.
  - Local validation passed: `npm run map:typecheck`, `npm run map:build`,
    `npm run lint:markdown`, and 35 focused Python tests for the changed map, GPS, dashboard,
    and macOS installer surfaces.
  - Kubernetes verification: refreshed the map-ingestion, sorter, and failure-logging ConfigMaps;
    rolled both map Dagster Deployments, and matched the mounted owners byte-for-byte to this
    checkout. The post-rollout health Job completed with no launcher-pod issues.

## Maintenance
