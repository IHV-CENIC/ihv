<!-- working-on: trigger manual K8s sort run and verify M3M GPS parsing -->

# IHV - TODO Tasklist

\*\*\*\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\*

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Pending Tasks

- [x] sorting script - investigate why m3m gps metadata isn't parsed from videos; example from
      from latest run showing no GPS hits: Set:
      M3M/DJI_202603251213_005/DJI_20260325121532_0001_D_point0.MP4 Set created: 2026-03-25 |
      via filename Set created filename hint: 2026-03-25 | from
      DJI_20260325121532_0001_D_point0.MP4 Set created last-modified hint: 2026-03-26 | from
      DJI_20260325121532_0001_D_point0.MP4 | via S3 LastModified Assigned blocks: UNKNOWN
      Primary block: UNKNOWN Files analyzed: 1 Routing note: No GPS hits found Assignment
      evidence: 1 direct, 0 inferred, 1 unknown Destination:
      IHV_BLOCKS/UNKNOWN/2026-03-25/M3M/DJI_20260325121532_0001_D_point0.MP4 Filename chunks: -
      DJI_20260325121532_0001_D_point0.MP4 -> UNKNOWN (1 file) |
      IHV_BLOCKS/UNKNOWN/2026-03-25/M3M/DJI_20260325121532_0001_D_point0.MP4 Root cause:
      `extract_sidecar_points` and `ensure_s3_media_local` only looked for `.gpx`/`.csv`
      sidecars per-file, never `.srt`/`.SRT`. DJI M3M always produces a `.SRT` telemetry file.
      Fixed in `gps_sidecar.py` and `gps_localization.py`; 3 tests added.
  - [/] trigger a manual run and verify the gps metadata successfully parses for m3m videos

  - [ ] sorting script - m3m image sets should have an image taken at 'waypoint 1' at the
        beginning of their set, which should have a gps location roughly between the h2 and i
        blocks; update the script to always check the first image/frame of each set for gps
        metadata (independent of the existing logic); for m3m image sets specifically, add a
        row 'Waypoint 1?' and true/false based on whether that first image has gps metadata
        with a location in that area; do not use this gps position for block-detection; this
        will help us identify any m3m sets that are not being parsed correctly and may need
        special handling, and it will also give us more confidence in the gps parsing for m3m
        sets overall;

- [/] plan migration from current file backup flow (local>nextcloud>s3) to local>cephfs>s3 with
  nextcloud local folder sync as secondary mirror
  - Plan doc:
    [tmp/migration-plan-local-s3-nextcloud.md](tmp/migration-plan-local-s3-nextcloud.md)
  - [x] implement `scripts/upload_ihv_data.sh` — general-purpose local→S3 upload (kept as
        ad-hoc / fallback tool)
  - [x] macOS LaunchAgent: mount S3 bucket r/w via rclone at `~/mnt/ihv-s3`
  - [x] K8s: create 5Ti CephFS PVC `ihv-data-cephfs` (`k8s/storage/ihv-data-cephfs-pvc.yaml`,
        `rook-cephfs-pacific`, ReadWriteMany) — primary field-data store
  - [x] K8s: rclone WebDAV server (`mcp/k8s/cephfs-webdav.yaml`) — Deployment + ClusterIP
        Service + HAProxy Ingress exposing the CephFS PVC over HTTPS; scaffold credentials
        secret at `mcp/k8s/cephfs-webdav-credentials.yaml.example`
  - [x] K8s: nightly CronJob CephFS→S3 (`mcp/k8s/cephfs-to-s3-cronjob.yaml`) — replaces the
        `com.ihv.nightly-upload` LaunchAgent; reuse lease-lock pattern; add manual trigger
        `scripts/trigger_cephfs_to_s3_now.sh`
  - [x] macOS: `com.ihv.cephfs-mount` LaunchAgent — mount the WebDAV endpoint at
        `~/mnt/ihv-cephfs` via rclone; add to `scripts/launchagents/install.sh`; NC backup
        handled externally by existing local-folder sync utility (no K8s component needed)
  - [/] test cutover: write 1-2 field sessions to CephFS mount, verify K8s CronJob syncs to S3,
    then retire the nightly-upload LaunchAgent
    - Blocker: this needs the live field Mac CephFS mount and an actual CronJob sync cycle,
      which are not available in the current workspace.

  - [ ] retire `ihv-nextcloud-mirror-nightly` CronJob (suspend, then delete after cutover
        confirmed); retire `com.ihv.nightly-upload` LaunchAgent once CephFS→S3 CronJob is
        stable
  - [ ] move old scripts to `scripts/legacy/`
  - [x] update README.md, mcp/README.md, splat/README.md to reflect new primary upload flow

- [x] create a new standalone nerfstudio job: refer to external nerfstudio docs:
      <https://docs.nerf.studio/>; do not use existing COLMAP runner or trainer jobs as a base;
      use docker image ghcr.io/nerfstudio-project/nerfstudio:latest; implement a nerfstudio
      flow that copies the specified set (jpeg images or mp4) from s3 to local scratch, runs
      'ns-train nerfacto' with appropriate arguments to read from the local input and write to
      the local output, then syncs the output back to s3; ensure the job is provisioned with
      adequate cpu/gpu/storage resources; test the job with the h4/2026-01-07 images and
      confirm it completes successfully and produces the expected output.

- [x] create jupyter notebook for the nerfstudio workflow in the ihv-cenic Jupyterhub
      environment for testing and development; this notebook should include steps to set up the
      environment, prepare the input data, run the nerfstudio training, and handle the output;
      ensure that the notebook is well-documented and can be easily adapted for different
      datasets or configurations; wire it to use the same commands as the final job
      implementation to ensure consistency and make it a useful tool for future testing and
      development; this will allow for iterative development and debugging of the nerfstudio
      workflow in a more interactive environment before finalizing the job implementation.
      Verified the rebuilt local image and the cluster Job after fixing the JupyterLab asset
      path mismatch in the base image. Also bumped the notebook image to `jupyterhub==5.4.4` to
      match the Hub's patch version exactly and eliminate the redirect loop. The cluster build
      Job now also retries pod-level failures and avoids `k8s-chase-ci-02.calit2.optiputer.net`
      after repeated secret-mount failures. The notebook image now includes `git`, so cloning
      the repo inside the container does not depend on runtime `apt` access. The notebook image
      now also includes `kubectl`, and the shared shell helpers auto-bootstrap an in-cluster
      kubeconfig from the pod service account while also downloading a cached kubectl binary on
      demand if a live pod is still on an older image. The Nerfstudio profile now mounts the
      pod service-account token again so that bootstrap can succeed. That keeps the notebook
      able to submit jobs and copy `s3-credentials` without a hand-built kubeconfig.

- [x] sorting script - when a 'hard' gps boundary is detected (i.e. gps metadata from
      non-adjacent blocks), i want the script to analyze the timestamps and gps metadata
      between those first two samples to locate exactly where the 'seam' is; if it's images,
      first see if there is a timestamp gap, then compare the gps metadata to see if it splits
      at that point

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
        simplified flows and remove the replaced code and related tests without keeping
        fallbacks or shims. Do not avoid large refactors just because they span multiple
        modules; those are often the highest-value opportunities and should be approached
        methodically with a strong emphasis on quality and maintainability. Consider complexity
        tradeoffs when choosing whether to inline small helpers, combine related helpers, or
        split large ones. Keep default linter complexity limits unchanged throughout; no
        cheesing by increasing caps, suppressing rules, or adding ignores instead of improving
        the design. Keep testing rigorous, documentation current, and the overall effort
        deliberate. This is long-term work that may require multiple passes, and it should be
        done carefully rather than rushed so each refactor is successful and does not introduce
        new issues.

- [x] splat scene namespace flow cleanup - remove the redundant global `namespace` alias in
      `splat/scripts/submit_scene.sh` and route `K8S_NAMESPACE` directly into the shared
      runner/apply helpers where needed, preserve the current secret sync and apply behavior,
      and keep the focused splat helper regression slice green. - Operational note: the
      `20260414-rebuild3` publish attempt later hit a registry-side HTTP 500 during blob
      upload; if the source pod is deleted before the relay Job finishes, a replacement pod
      will be stuck in `PodInitializing` because it can no longer re-read
      `/workspace/image.tar` from the source. Keep the source pod alive until the relay Job
      completes, or stage the tarball on a PVC if retries are needed. Note recorded in
      `notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml`.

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
