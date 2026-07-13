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

- [x] Document the local QGIS connection workflow for PostGIS, pgSTAC, and the STAC API.
  - July 13, 2026: added `map/QGIS.md`, reconciled the configurable STAC tunnel port in
    `map/README.md`, and documented the macOS tunnel scripts and LaunchAgent template.

- [x] Remove the stale `direct_script_bootstrap` package-module facade from
      `scripts/ihv_sorter` and preserve bootstrap behavior through a private call.
  - July 12, 2026: replaced the public module import with a private bootstrap binding, removed
    the automatically attached submodule attribute, and added a package-boundary regression.

- [x] Remove imported live-catalog owner helpers from the `LiveCatalogStore` module facade and
      retain only `LiveCatalogStore`.
  - July 12, 2026: privatized SQL, schema, dataset, and pgSTAC dependencies, added an explicit
    `LiveCatalogStore` export contract, and covered the boundary with a regression test.

- [x] Remove imported SQL, parameter, and review helpers from the `live_catalog_datasets` owner
      facade and retain only `save_live_dataset`.
  - July 12, 2026: privatized SQL, geometry-parameter, JSON, and review dependencies,
    preserving the single `save_live_dataset` export with a boundary regression test.

- [x] Remove imported SQL and JSON helpers from the `live_catalog_stac` owner facade and retain
      only its four pgSTAC operations.
  - July 12, 2026: privatized audit and serialization dependencies, preserving the four
    declared pgSTAC operations with a boundary regression test.

- [x] Remove serialization-owner imports from the `stac` search facade and retain only its two
      search operations.
  - July 12, 2026: privatized dataset and STAC-serialization dependencies, preserving the two
    declared search operations with an export-boundary regression test.

- [x] Remove the store-support `change_source` shim from the `live_catalog_sql` owner facade
      and retain only its declared SQL operations.
  - July 12, 2026: privatized the audit source dependency, preserving the declared SQL API with
    the existing module-boundary regression.

- [x] Remove the `DatasetRecord` contract leak from the `live_catalog_sql_params` owner facade
      and retain only its six parameter operations.
  - July 12, 2026: privatized the imported record contract, preserving the six declared
    parameter functions with a module-boundary regression test.

- [x] Remove imported helper leaks from the `unsorted_intake_sets` owner facade and retain its
      three declared operations.
  - July 12, 2026: privatized 29 grouping, metadata, GPS, spatial, and candidate dependencies,
    preserving the three declared operations with a module-boundary regression test.
