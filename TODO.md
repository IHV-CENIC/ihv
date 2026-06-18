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

- [x] MCP JSONL record reader cleanup — share blank-line skipping JSONL parsing across the
      chunk, embed, and point-upsert scripts.
  - June 18, 2026: started extracting the repeated JSONL file-reading loop from
    `mcp/scripts/chunk_pages.py`, `mcp/scripts/embed_chunks.py`, and
    `mcp/scripts/upsert_points.py` into one reusable MCP helper.
  - June 18, 2026: added `ihv.jsonl_records`, routed the three MCP JSONL scripts through it,
    fixed `chunk_pages.py` to import the current chunking owner modules, and covered the
    helper's blank-line and non-object record behavior.

- [x] Document MCP payload builder mapping support — clarify shared Qdrant payload defaults for
      dataclass and JSONL chunk records.
  - June 18, 2026: started documenting the shared Qdrant payload builder contract so direct
    indexer dataclass chunks and JSONL mapping records have one explained payload path.
  - June 18, 2026: expanded `mcp/src/ihv/qdrant_payloads.py` and `mcp/scripts/embed_chunks.py`
    docstrings for payload defaults, record-shape support, and point JSONL output behavior.

- [x] MCP point JSONL payload builder cleanup — route embed-chunks payload assembly through the
      shared Qdrant payload owner.
  - June 18, 2026: started replacing the manual paper payload dictionary assembly in
    `mcp/scripts/embed_chunks.py` with the shared `qdrant_payloads` builder so JSONL and direct
    indexer paths use the same payload defaults.
  - June 18, 2026: taught the shared payload builder to accept JSONL-style mapping records,
    repointed `embed_chunks.py` to it, and covered the mapping input shape directly.

- [x] Document Kubernetes failure-log persistence helper — explain API capture, bundle layout,
      SigV4 upload, and CLI environment contract.
  - June 18, 2026: started documenting the Python-native Kubernetes failure-log persistence
    helper so in-cluster capture and upload contracts are clear without changing runtime
    behavior.
  - June 18, 2026: expanded `scripts/persist_k8s_failure_logs.py` module, client, uploader,
    bundle-capture, parser, and CLI docstrings while keeping the helper under 500 lines.

- [x] MCP indexer CLI explicit argv cleanup — let the shared indexer CLI dispatcher and script
      entrypoints accept explicit argument vectors instead of requiring embedded callers or
      tests to mutate process-level `sys.argv`.
  - June 18, 2026: added explicit `argv` support to the shared MCP indexer CLI runner and the
    code, image, paper, and video indexer `main()` functions, then updated the runner
    regression test to pass arguments directly.

- [x] Kubernetes retry-job CLI explicit argv cleanup — let the retry helper parser and
      entrypoint accept explicit argument vectors instead of forcing embedded callers through
      process-level `sys.argv`.
  - June 18, 2026: added optional `argv` parameters to `scripts/retry_k8s_job.py` parsing and
    `main()`, then covered the direct entrypoint path with a focused subprocess-helper
    regression.

- [x] audit tmp/ for code/artifacts that should be promoted to to appropriate subfolders and
      documented in their relevant README; delete any orphaned or one-off code/artifacts that
      are no longer needed; ensure that all promoted files have clear docstrings and usage
      instructions, and that they are well-organized within their directories for easy
      discovery and reuse; this will help maintain a clean and efficient codebase, making it
      easier for developers to find and use helpful utilities without cluttering the tmp/
      directory with long-term scripts; the goal is to clear out the tmp/ directory while
      preserving and promoting any valuable code or artifacts to their proper places in the
      project structure.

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
