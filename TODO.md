<!-- working-on: create the live jhub-hub-restart-email Secret in ihv-cenic (blocked on SMTP credentials) -->

# IHV - TODO Tasklist

\*\*\*\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\*

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Pending Tasks

- [x] audit tmp/ for code/artifacts that should be promoted to to appropriate subfolders and
      documented in their relevant README; delete any orphaned or one-off code/artifacts that
      are no longer needed; ensure that all promoted files have clear docstrings and usage
      instructions, and that they are well-organized within their directories for easy
      discovery and reuse; this will help maintain a clean and efficient codebase, making it
      easier for developers to find and use helpful utilities without cluttering the tmp/
      directory with long-term scripts; the goal is to clear out the tmp/ directory while
      preserving and promoting any valuable code or artifacts to their proper places in the
      project structure.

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
  - [x] review all project documentation and update it to reflect the current state of the
        codebase and any changes made; ensure that all documentation is accurate, up-to-date,
        and consistent with the new docstrings; this includes README files, architecture/design
        documents, developer guides, and any other relevant documentation; the internal API
        documentation sweep did not require additional user-facing doc changes beyond the
        tracker and changelog updates recorded alongside the code work.

- [x] implement robust error logging for pods/jobs/deployments - wire to write logs to
      s3:ihv-cenic/\_logs/ with a structured naming convention that includes the resource type,
      name, namespace, and timestamp; ensure that logs include relevant details such as error
      messages, stack traces, and any contextual information that can aid in debugging;
      priority is for nightly cronjobs and storage jobs
  - [x] investigate why there are no log files in \_logs/ — root cause: `AWS_ACCESS_KEY_ID` and
        `AWS_SECRET_ACCESS_KEY` were not in the environment when
        `persist_k8s_failure_logs.sh` ran, so every upload silently failed. Fixed: the script
        now auto-loads credentials from the `s3-credentials` k8s Secret (controlled by
        `PERSIST_LOAD_K8S_SECRET`, default on); added `scripts/check_failure_logs_s3.sh` to
        audit the `_logs/` prefix directly.

- [x] Identify opportunities across the codebase to simplify, refactor, or remove redundant and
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
  - [x] Code quality audit — ensure there are no legacy, compatibility, migration, or fallback
        shims or surfaces left in the codebase, and that everything is aligned directly with
        the current implementation. Update stale references to their proper locations and clean
        up deprecated code. If any legacy or compatibility code cannot be removed immediately,
        clearly mark it and document the removal plan. Update documentation to remove
        references to legacy or compatibility code and accurately reflect the current state of
        the implementation. Update tests that still rely on legacy or compatibility paths to
        use the modern implementation, and remove tests that are no longer relevant once old
        code is deleted. Keep existing linter complexity caps in place during this work; do not
        loosen thresholds or rely on ignores as a substitute for simplifying the code. Make
        this audit thorough and systematic across code, documentation, and tests so there are
        no lingering references to legacy or compatibility code anywhere in the project.
  - [x] Focus on redundant and overlapping functions across the codebase, especially in areas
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
    - [x] Consolidate the shared filename parsing and extension classification logic between
    `map/ingestion/unsorted_intake_metadata.py` and `map/ingestion/metadata_report_files.py`,
    while preserving unsorted-only handling for `.lrf`, `.scr`, and `.thm`. - [x] Consolidate
    STAC bbox normalization so `map/ingestion/stac.py` and
    `map/ingestion/stac_serialization.py` share the same parsing logic while search-time
    validation still rejects inverted bounds. - [x] Extract the shared optional-string
    normalization used by `map/ingestion/stac.py`, `map/ingestion/s3_inventory.py`, and
    `map/ingestion/s3_scanner.py` into one neutral helper instead of duplicating it or
    importing a private implementation across modules. - [x] Extract the shared keyed-object
    accumulation used by `map/ingestion/unsorted_intake_sets.py` and
    `map/ingestion/s3_scanner.py` so both grouping paths reuse one helper while keeping their
    domain-specific key logic and output shaping separate. - [x] Share the media classification
    decision tree between `map/ingestion/classifier.py` and
    `map/ingestion/unsorted_intake_metadata.py`, while preserving the unsorted path's stricter
    source-based confidence downgrade for unknown RGB image/video sources. - [x] Share the
    newest-last-modified timestamp aggregation between `map/ingestion/unsorted_intake_sets.py`
    and `map/ingestion/s3_scanner.py` via the shared `grouping_helpers.latest_timestamp()`
    helper instead of keeping one private helper and one inline copy. - [x] Share the sorted
    string-count summary rendering used by `map/ingestion/metadata_report.py` and
    `map/ingestion/unsorted_intake_sets.py` via a common
    `summary_helpers.sorted_string_counts()` helper, including the nested `media_kind_counts`
    block in unsorted intake records. - [x] Replace the redundant STAC collection-id
    reconstruction in `map/ingestion/pipeline.py` with the direct `stac_collection_id()` helper
    instead of serializing a full STAC item just to read its collection field. - [x] Share the
    `run_text_command` bootstrap used by `scripts/retry_k8s_job.py`,
    `scripts/dev/check_registry_access.py`, `scripts/dev/audit_cluster.py`, and
    `scripts/dev/gitlab_registry_v2_probe.py` via `scripts/subprocess_bootstrap.py` while
    keeping direct script execution and module-level monkeypatch points intact. - [x] Share the
    registry Secret loading and `.dockerconfigjson` decoding logic between
    `scripts/dev/check_registry_access.py` and `scripts/dev/gitlab_registry_v2_probe.py` via
    `scripts/dev/registry_secret_helpers.py`, while preserving the access probe's password-only
    token lookup and the v2 probe's `https://host` auth-key fallback. - [x] Reuse the shared
    GitLab registry auth-header parser and manifest-URL builder in
    `scripts/dev/gitlab_registry_diagnose.py` instead of keeping a second local copy, while
    preserving direct script execution through a small repo-root bootstrap.
    - [x] Consolidate the duplicated `preferred_widget_size` layout-cell extraction between
    `thingsboard_grouped_layout_helpers.py` and `thingsboard_soil_block_dashboard_layout.py`
    into a single canonical implementation in `thingsboard_dashboard_helpers.py`, with both
    callers delegating and falling back to their own module-level defaults.
    - [x] Consolidate the duplicated `build_data_key` data-key cloning between
    `generate_device_health_dashboard.py` and `thingsboard_metric_dashboard_generation.py`
    so the device-health generator delegates to the shared implementation.

- thingsboard/chirpstack - matric sensor parsing; earthquake sensor; co2 6 transmit rate;
  EM300-DI pulse counter; add uv sensor to thingsboard from chirpstack;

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
    - Verified again on June 1, 2026: `kubectl -n ihv-cenic get secret jhub-hub-restart-email`
      still returns NotFound.
    - `kubectl -n ihv-cenic get secrets -o name` shows no SMTP/mail/relay-style Secret name in
      the namespace, and cluster-scope secret listing is forbidden by RBAC for the current
      user.
    - The existing `hub` Secret exposes only proxy/cookie/values keys, and the decoded
      JupyterHub values reveal only generic `email` / `contactEmail` settings, not reusable
      SMTP relay credentials.
    - `kubectl -n ihv-cenic get configmaps -o name`, the `hub` Deployment env/envFrom wiring,
      and the `hub` ConfigMap's `jupyterhub_config.py` payload likewise expose no SMTP or mail
      relay settings to reuse.
