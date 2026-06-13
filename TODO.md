# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Pending Tasks

- thingsboard/chirpstack - matric sensor parsing; earthquake sensor; co2 6 transmit rate;
  EM300-DI pulse counter; add uv sensor to thingsboard from chirpstack;

- [x] KMZ label-scale helper consolidation — moved KML `LabelStyle/scale` parsing and mutation
      into the shared tree helper so sensor-label exports no longer carry local ElementTree
      scale setup code.

- [x] KMZ KML tree helper consolidation — centralized shared namespace constants, style-ID
      helpers, placemark setters, and style dependency pruning for KMZ export and presentation
      scripts.

- [x] KMZ test archive helper consolidation — replaced repeated tiny KMZ archive read/write
      setup and KML namespace constants across focused KMZ regression tests with shared test
      support.

- [x] KMZ style-selector clone consolidation — moved duplicated style clone/dependency remap
      mechanics into the shared KML tree helper while keeping script-specific naming and label
      scale policies local.

- [x] Sensor-sheet KMZ parser fallback removal — removed the malformed-KML regex placemark
      fallback so enrichment uses the canonical XML parser and reports parse errors directly.

- [x] Field-capture KML style helper consolidation — reused the shared KML namespace and style
      selector helpers for drone schedule style parsing instead of local lookup code.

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
