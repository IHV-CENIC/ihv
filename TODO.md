# IHV - TODO Tasklist

\*\*\*\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\*

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Pending Tasks

- [ ] replace `Soil, Matric, and CO2 by Block/Slope` dashboard:
  - [ ] keep same layout with block upslope/downslope widgets, with only soil sensors (remove
        matric and co2); rename to `Soil Sensors by Block/Slope`
  - [ ] new dashboard with only co2 sensors by block 'CO2 by Block'
  - [ ] new dashboard with only matric sensors by block 'Matric Sensors by Block'

- [x] plan migration from current file backup flow (local>nextcloud>s3) to local>s3>cephfs,
      backing up `/Volumes/ihv-cenic-nvme/IHV-UPLOAD` on the `ihv-cenic-nvme` volume to the
      existing S3 bucket first
  - Plan doc:
    [tmp/migration-plan-local-s3-nextcloud.md](tmp/migration-plan-local-s3-nextcloud.md)

- [x] add explicit alerting on failed `jhub-hub-restart` Jobs
  - [x] wire SMTP-backed failure emails into `notebooks/k8s/jhub-hub-restart.yaml` with default
        recipient `ordingj@sonoma.edu`
  - [x] add `notebooks/k8s/jhub-hub-restart-email.secret.yaml.example` as the SMTP secret
        scaffold
  - [/] create the live `jhub-hub-restart-email` Secret in `ihv-cenic` so failure emails can
    actually deliver
    - Blocked on real SMTP relay values. No populated local secret file exists, the live
      `jhub-hub-restart-email` Secret is absent from `ihv-cenic`, and this repo/namespace do
      not currently expose another reusable SMTP secret source.

- [/] Identify opportunities across the codebase to simplify, refactor, or remove redundant and
  overlapping functions in ways that reduce complexity and improve maintainability. Include
  tests, CSS, and dev tools/scripts. Update callsites to use the simplified flow, then remove
  the old code and any related tests without preserving fallbacks, shims, aliases, or wrappers
  for removed or consolidated functions. Small refactors have largely been exhausted and
  remaining ones are likely constrained by complexity boundaries, so prioritize larger
  refactors with maximum impact, especially those spanning multiple files or modules. Split
  modules over 500 lines. Be deliberate about complexity when deciding whether to inline small
  helpers, combine related helpers, or split large ones. Maintain the default complexity caps
  enforced by linters; do not raise limits, add ignores, or otherwise bypass those constraints
  to make a refactor fit. Ensure refactors are thoroughly tested and that the test suite
  remains comprehensive and robust throughout. Update documentation to reflect the new code
  structure and any resulting changes in functionality or usage. Treat this as a major,
  multi-pass effort requiring careful attention to detail to produce a clean, modern codebase
  without legacy artifacts.
  - [/] Code quality audit — ensure there are no legacy, compatibility, migration, or fallback
    shims or surfaces left in the codebase, and that everything is aligned directly with the
    current implementation. Update stale references to their proper locations and clean up
    deprecated code. If any legacy or compatibility code cannot be removed immediately, clearly
    mark it and document the removal plan. Update documentation to remove references to legacy
    or compatibility code and accurately reflect the current state of the implementation.
    Update tests that still rely on legacy or compatibility paths to use the modern
    implementation, and remove tests that are no longer relevant once old code is deleted. Keep
    existing linter complexity caps in place during this work; do not loosen thresholds or rely
    on ignores as a substitute for simplifying the code. Make this audit thorough and
    systematic across code, documentation, and tests so there are no lingering references to
    legacy or compatibility code anywhere in the project.
  - [/] Focus on redundant and overlapping functions across the codebase, especially in areas
    that have grown organically without enough refactoring. Consolidate where doing so
    meaningfully reduces complexity and improves maintainability. Update callsites to the
    simplified flows and remove the replaced code and related tests without keeping fallbacks
    or shims. Do not avoid large refactors just because they span multiple modules; those are
    often the highest-value opportunities and should be approached methodically with a strong
    emphasis on quality and maintainability. Consider complexity tradeoffs when choosing
    whether to inline small helpers, combine related helpers, or split large ones. Keep default
    linter complexity limits unchanged throughout; no cheesing by increasing caps, suppressing
    rules, or adding ignores instead of improving the design. Keep testing rigorous,
    documentation current, and the overall effort deliberate. This is long-term work that may
    require multiple passes, and it should be done carefully rather than rushed so each
    refactor is successful and does not introduce new issues.
    - [x] Consolidated the duplicate subprocess helper modules onto
          `mcp/src/ihv/subprocess_helpers.py`, updated sorter callsites plus
          `splat/scripts/extract_video_frames.py`, removed
          `scripts/ihv_sorter/subprocess_helpers.py`, and validated the change with
          `tests/test_subprocess_helpers.py` plus direct `--help` runs for the sorter and
          frame-extraction entrypoints. - Placeholder scan for this pass: first-party matches
          were task-tracker references in `map/TODO.md` and `splat/TODO.md`; the remaining code
          TODO/FIXME hits were confined to the vendored `splat/_vendor/3dgrut` subtree, so no
          new first-party cleanup item was added from this scan.
    - [x] Consolidated the duplicate `parse_s3_uri()` helper so `scripts/ihv_sorter/runtime.py`
          now reuses `map/ingestion/s3_scanner.py`, then covered the sorter-side re-export in
          `tests/test_sorter_runtime.py` and validated both the focused parse tests plus the
          direct sorter `--help` entrypoint.

- [x] add sphinx/google-style docstrings to all modules, classes, and functions across the
      codebase; ensure that all functions and classes have clear and comprehensive docstrings
      that explain their purpose, parameters, return values, and any exceptions they may raise;
      for complex functions or classes, include examples in the docstrings to illustrate how
      they should be used; update existing docstrings to follow a consistent style and format;
      this will improve the readability and maintainability of the codebase, making it easier
      for new contributors to understand and work with the code.
  - [x] include shell scripts in docstring coverage; for shell scripts, include comments at the
        top of the script that explain its purpose, usage, and any important details; include
        inline comments throughout the script to explain complex or non-obvious parts of the
        code; ensure that all scripts have clear and comprehensive documentation to make them
        easier to understand and use.
