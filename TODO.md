<!-- working-on: repo organization - swapped files between scripts/ and splat/ -->

# IHV - TODO Tasklist

\*\*\*\*DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH\*\*

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO CHUNKS TO AVOID LINT ERRORS\*\*

\*\*\*\*IF YOU HAVE ERRORS AFTER EDITS, INCREMENTAL FIXES NOT BIG ONES\*\*

\*\*\*\*NEVER USE SLEEP COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

---

## Pending Tasks

- [/] repo organization - swapped files between scripts/ and splat/ to group files in a more
  logical way - now need to update the imports and references in all affected files, and make
  sure the new structure is reflected in documentation and any related scripts or tools.
  - [ ] update imports and references in all affected files to reflect the new structure
  - [ ] update documentation to reflect the new structure
  - [ ] update any related scripts or tools to reflect the new structure

- [x] create a new standalone nerfstudio job: refer to external nerfstudio docs:
      <https://docs.nerf.studio/>; do not use existing COLMAP runner or trainer jobs as a base;
      use docker image ghcr.io/nerfstudio-project/nerfstudio:latest; implement a nerfstudio
      flow that copies the specified set (jpeg images or mp4) from s3 to local scratch, runs
      'ns-train nerfacto' with appropriate arguments to read from the local input and write to
      the local output, then syncs the output back to s3; ensure the job is provisioned with
      adequate cpu/gpu/storage resources; test the job with the h4/2026-01-07 images and
      confirm it completes successfully and produces the expected output.

- [x] add --retry-times=20 and --debug flags to the skopeo command - make sure this was a
      permanent change to the image push scripts so they are resilient to transient connection
      errors

- [ ] sorting script - when GPS metadata found but not inside a block boundary, in addition to
      marking it 'unknown', note the nearest block and distance

- [ ] sorting script - when a 'hard' gps boundary is detected (i.e. gps metadata from
      non-adjacent blocks), i want the script to analyze the timestamps and gps metadata
      between those first two samples to locate exactly where the 'seam' is; if it's images,
      first see if there is a timestamp gap, then compare the gps metadata to see if it splits
      at that point

- [x] normalize the markdown formatting/rules between auto-format on save, prettier,
      markdownlint, the various markdown formatting/linting scripts and checks. We have been
      wasting too much time stamping down races between formatters and linters.
  - [x] verify by running the auto-formatters and then lint/checks and make sure they aren't
        fighting any more

[x] harden sorter exiftool warning handling - let the unsorted-media sorter accept warning exit
codes from ExifTool when it still returns usable GPS or capture-date data, so the nightly
CronJob and manual Job both keep parsing large Insta360 and M3M videos.

- [x] remove nextcloud mirror lease when a pod fails - update the nightly Nextcloud mirror Job
      so the lease is deleted after a failed mirror run, which lets retries proceed without
      waiting for the full lease timeout.

- [x] registry auth guardrail - add a GitLab API v4-first registry diagnosis helper and
      docs/tests so a `/v2` Bearer challenge is not mistaken for bad credentials.

- [x] investigate why the nextcloud mirror job failed - the nightly
      `ihv-nextcloud-mirror-nightly-29606520` Job failed because the lease guard in the
      `acquire-lease-lock` init container exited with code 14 after seeing
      `Lease held by ihv-nextcloud-mirror-nightly-29606520-wbzhn`; the replacement pod
      `ihv-nextcloud-mirror-nightly-29606520-cp8d5` is stuck in `PodInitializing` and never
      reaches the `mirror` container. The original pod then failed in `rclone sync` after
      repeated Nextcloud WebDAV `503 Service Unavailable` and timeout errors while listing
      directories.
  - [x] latest nightly `ihv-nextcloud-mirror-nightly-29607960` also failed on upstream
        Nextcloud `502 Bad Gateway` / `503 Service Unavailable` responses during `rclone sync`;
        the lease cleanup sidecar still releases the lock after failure, so there is no stale
        lease regression in the current manifest.

- [x] build fresh splat images - publish a new trainer image tag for the H4 rerun, then point
      the scene at the published image and resubmit the run.

- [x] add a fast GPU/CUDA preflight to scene submission so COLMAP and trainer jobs check the
      target node's driver before the full run starts, and retry the preflight on a different
      node when possible.

- [x] align the trainer scene manifest with COLMAP image staging so the train job reads
      `/work/input/images` instead of a run-scoped path that never gets created by the COLMAP
      stage.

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
    legacy or compatibility code anywhere in the project. - Completed first pass: extracted
    shared prepared-item chunk assembly in
    [mcp/src/ihv/artifact_chunking.py](mcp/src/ihv/artifact_chunking.py) and kept the public
    code/image/video chunkers covered by the focused chunking tests. Also consolidated the
    COLMAP sparse-model chooser into
    [splat/images/splat-trainer/pipeline_common.sh](splat/images/splat-trainer/pipeline_common.sh)
    and updated
    [splat/images/colmap-runner/run_colmap.sh](splat/images/colmap-runner/run_colmap.sh) to use
    the best sparse submodel for undistortion.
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

- [/] splat scene namespace flow cleanup - remove the redundant global `namespace` alias in
  `splat/scripts/submit_scene.sh` and route `K8S_NAMESPACE` directly into the shared
  runner/apply helpers where needed, preserve the current secret sync and apply behavior, and
  keep the focused splat helper regression slice green. - Operational note: the
  `20260414-rebuild3` publish attempt later hit a registry-side HTTP 500 during blob upload; if
  the source pod is deleted before the relay Job finishes, a replacement pod will be stuck in
  `PodInitializing` because it can no longer re-read `/workspace/image.tar` from the source.
  Keep the source pod alive until the relay Job completes, or stage the tarball on a PVC if
  retries are needed. <-- make sure this note is recorded where it is relevant, not just in the
  tasklist.

- [/] add sphinx/google-style docstrings to all modules, classes, and functions across the
  codebase; ensure that all functions and classes have clear and comprehensive docstrings that
  explain their purpose, parameters, return values, and any exceptions they may raise; for
  complex functions or classes, include examples in the docstrings to illustrate how they
  should be used; update existing docstrings to follow a consistent style and format; this will
  improve the readability and maintainability of the codebase, making it easier for new
  contributors to understand and work with the code.
  - [/] include shell scripts in docstring coverage; for shell scripts, include comments at the
    top of the script that explain its purpose, usage, and any important details; include
    inline comments throughout the script to explain complex or non-obvious parts of the code;
    ensure that all scripts have clear and comprehensive documentation to make them easier to
    understand and use.
