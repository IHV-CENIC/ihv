# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Pending Tasks

- [x] centralize generated ThingsBoard layout-section extraction.
  - Completed 2026-06-19: moved repeated default-state/main-layout validation into the shared
    ThingsBoard dashboard helper for generated dashboard scripts.

- [x] centralize generated ThingsBoard widget shell cloning.
  - Completed 2026-06-19: moved generated widget cloning, sizing, ID assignment, and optional
    inline layout placement into the shared ThingsBoard chart-widget helper.

- [x] centralize deterministic ThingsBoard widget ID generation.
  - Completed 2026-06-19: replaced generator-local UUID5 formatting with a shared chart-widget
    helper while preserving existing widget ID values.

- [x] reuse shared ThingsBoard telemetry helpers in the device-health dashboard generator.
  - Completed 2026-06-19: replaced local telemetry inventory and timeseries-key parsing with the
    shared ThingsBoard dashboard helper APIs.

- [x] split ThingsBoard datasource generator helpers out of dashboard export helpers.
  - Completed 2026-06-19: moved datasource/data-key cloning and chart widget settings into a
    dedicated production helper module.

- [x] simplify and document shared ThingsBoard datasource cloning helpers.
  - Completed 2026-06-19: centralized datasource retargeting and optional data-key label
    prefixing for the generated ThingsBoard dashboards.

- [x] simplify and document shared ThingsBoard telemetry inventory helpers.
  - Completed 2026-06-19: centralized telemetry device lookup and timeseries-key extraction for
    the soil-by-block and grouped metric dashboard generators.

- [x] simplify and document ThingsBoard widget-size payload extraction.
  - Completed 2026-06-19: moved ThingsBoard widget/layout `sizeX`/`sizeY` extraction into the
    shared dashboard helper and reused it from soil-by-block widget configuration.

- [x] simplify and document ThingsBoard grouped layout position helpers.
  - Completed 2026-06-19: centralized grouped dashboard layout-cell coordinate extraction and
    default-position placement helpers.

- [x] simplify and document ThingsBoard existing widget-id lookup.
  - Completed 2026-06-19: moved the repeated title/generated-ID lookup into a documented helper
    for preserving grouped soil dashboard widget anchors.

- [x] simplify and document ThingsBoard dashboard widget-map helpers.
  - Completed 2026-06-19: centralized dashboard widget, main-layout widget, and widget-title
    lookups for the ThingsBoard layout helpers.

- [x] simplify and document ThingsBoard preferred widget-size defaults.
  - Completed 2026-06-19: moved generator-specific widget-size default handling into the shared
    ThingsBoard dashboard helper and documented the layout helper contract.

- [x] simplify and document ThingsBoard dashboard template extraction helpers.
  - Completed 2026-06-19: centralized required object/list extraction in the ThingsBoard
    dashboard helper module and documented the template extraction contracts.

- [x] simplify shared ThingsBoard chart widget settings.
  - Completed 2026-06-19: moved generated chart widget legend/y-axis settings into a shared
    ThingsBoard helper used by the metric and device-health dashboard builders.

- [x] simplify device-health dashboard generator CLI JSON loading and bootstrap.
  - Completed 2026-06-19: reused the shared ThingsBoard dashboard generator IO helper for
    device-health template/telemetry loading and direct CLI export writing.

- [x] simplify ThingsBoard dashboard generator CLI JSON loading and output writing.
  - Completed 2026-06-19: shared ThingsBoard dashboard generator JSON loading and export
    writing, and kept direct CLI execution bootstrapped for the soil and metric generator
    entrypoints.

- thingsboard/chirpstack - matric sensor parsing; earthquake sensor; co2 6 transmit rate;
  EM300-DI pulse counter; add uv sensor to thingsboard from chirpstack;

- [x] audit tmp/ for code/artifacts that should be promoted to to appropriate subfolders and
      documented in their relevant README; delete any orphaned or one-off code/artifacts that
      are no longer needed; ensure that all promoted files have clear docstrings and usage
      instructions, and that they are well-organized within their directories for easy
      discovery and reuse; this will help maintain a clean and efficient codebase, making it
      easier for developers to find and use helpful utilities without cluttering the tmp/
      directory with long-term scripts; the goal is to clear out the tmp/ directory while
      preserving and promoting any valuable code or artifacts to their proper places in the
      project structure.
