<!-- working-on: dashboard feature kickoff — document Thingsboard and InfluxDB access requirements and review exported dashboards -->

# IHV - TODO Tasklist

\*\*\*\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\*

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Pending Tasks

- [/] dashboard feature kickoff - document Thingsboard and InfluxDB access requirements, review
  the exported dashboard baselines, and identify the next live-access checks
  - [x] add a dashboard README with credential requirements, safe usage guidance, and exported
        asset inventory
  - [x] record a static review of `sensors_map.json` and `soil_sensors.json`
  - [x] add `dashboard/influxdb-credentials.secret.yaml.example` as the local handoff template
        for live InfluxDB access details
  - [x] add `dashboard/thingsboard-credentials.secret.yaml.example` as the local handoff
        template for Thingsboard access details
  - [x] confirm live Thingsboard access and export/import permissions once credentials are
        available
    - [x] confirmed Thingsboard username/password login through `/api/auth/login` and current
          user lookup through `/api/auth/user`
    - [x] confirmed live dashboard listing through `/api/tenant/dashboards`
    - [x] captured a fresh live `Soil Sensors` JSON export at `tmp/soil_sensors_live.json`
  - [x] confirm the live InfluxDB org, buckets, and measurements that back the dashboards
  - [x] generate `dashboard/influxdb/VARIABLES` from the live `ihv` bucket to capture
        measurement tag keys and dashboard variable values
  - [x] generate `dashboard/thingsboard/VARIABLES` from live dashboard definitions to capture
        aliases, data keys, widget titles, and cross-dashboard links
  - [x] create a new dashboard with live battery, uplink RSSI/SNR, and device-health metrics in
        `dashboard/thingsboard/device_health.json`
  - [x] generate `dashboard/device_block_map.json` from `GIS/IHV Sensors - Sheet1.csv` plus
        live ThingsBoard `dev_eui` attributes so block-aware dashboards can join vineyard
        blocks to `device_name` and `dev_eui`
  - [x] add `tmp/sync_thingsboard_device_blocks.py` to preview and write `block`, `block_kind`,
        `gis_device_name`, `block_resolution`, and `block_source` into ThingsBoard
        `SERVER_SCOPE` device attributes
  - [ ] import `dashboard/thingsboard/device_health.json` into the live ThingsBoard tenant and
        validate chart readability once dashboard write access is confirmed
    - Placeholder scan: repo-wide `TODO|FIXME|@todo` matches in this pass were task-tracker or
      changelog references to `TODO.md`; no actionable dashboard or planning stubs were found.

- [x] sorting script - revise the job to mount the cephfs volume instead of copying from s3
      bucket so script can read files directly; run a manual sort and verify

- [/] plan migration from current file backup flow (local>nextcloud>s3) to local>s3>cephfs,
  backing up `/Volumes/ihv-cenic-nvme/IHV-UPLOAD` on the `ihv-cenic-nvme` volume to the
  existing S3 bucket first
  - Plan doc:
    [tmp/migration-plan-local-s3-nextcloud.md](tmp/migration-plan-local-s3-nextcloud.md)
  - [x] revise `storage/scripts/upload_ihv_data.sh` — default to backing up
        `/Volumes/ihv-cenic-nvme/IHV-UPLOAD` on the `ihv-cenic-nvme` volume to
        `s3://ihv-cenic/IHV_UPLOAD/`, with optional `S3_PREFIX` and no deletes unless
        `DELETE_REMOVED=1`; skip transient hidden `.~*` temp files and `.sync_*.db*` metadata
        files during upload
  - [x] macOS LaunchAgent: mount S3 bucket r/w via rclone at `~/mnt/ihv-s3`
  - [x] K8s: create 5Ti CephFS PVC `ihv-data-cephfs` (`storage/k8s/ihv-data-cephfs-pvc.yaml`,
        `rook-cephfs-pacific`, ReadWriteMany) — primary field-data store
  - [x] K8s: rclone WebDAV server (`storage/k8s/cephfs-webdav.yaml`) — Deployment + ClusterIP
        Service + HAProxy Ingress exposing the CephFS PVC over HTTPS; scaffold credentials
        secret at `storage/k8s/cephfs-webdav-credentials.yaml.example`
  - [x] K8s: nightly CronJob S3→CephFS (`storage/k8s/s3-to-cephfs-cronjob.yaml`) — mirrors
        `s3://ihv-cenic/` into the CephFS PVC; owns its Lease-lock RBAC; add manual trigger
        `storage/scripts/trigger_s3_to_cephfs_now.sh`
  - [x] macOS: `com.ihv.cephfs-mount` LaunchAgent — mount the WebDAV endpoint at
        `~/mnt/ihv-cephfs` via rclone; add to `storage/macos/install.sh`; NC backup handled
        externally by existing local-folder sync utility (no K8s component needed)
    - [/] test cutover: run local backup from `/Volumes/ihv-cenic-nvme/IHV-UPLOAD` to S3,
      verify the S3→CephFS CronJob syncs to CephFS, then retire the Nextcloud mirror CronJob -
      Blocker: this needs the live backup Mac, valid S3 credentials, and an actual CronJob sync
      cycle. The FUSE mount agents remain paused until macFUSE is approved with physical
      access, but they are not on the critical path for local → S3 → CephFS.
  - [ ] after local backup machine cutover, retire `ihv-nextcloud-mirror-nightly` CronJob
        (suspend, then delete after cutover confirmed). Until then, preserve the current
        Nextcloud-based backup flow as overlap.
  - [ ] after cutover, move or remove old scripts instead of changing the active backup path
        prematurely
  - [x] update README.md, mcp/README.md, splat/README.md to reflect new primary upload flow
  - Placeholder scan: remaining matches are task-tracking docs, historical changelog text, and
    already-deferred splat TODO notes; none are actionable in this storage cutover pass.

- [ ] jupyter notebook for nerfstudio workflow - surface knobs for provisioning pod/running
      with >1 gpu:

      '''
      # 1 GPU (8192 rays per GPU per batch)
      export CUDA_VISIBLE_DEVICES=0
      ns-train nerfacto-big --vis viewer+wandb --machine.num-devices 1 --pipeline.datamanager.train-num-rays-per-batch 4096 --data data/nerfstudio/aspen
      # 2 GPUs (4096 rays per GPU per batch, effectively 8192 rays per batch)
      export CUDA_VISIBLE_DEVICES=0,1
      ns-train nerfacto --vis viewer+wandb --machine.num-devices 2 --pipeline.datamanager.train-num-rays-per-batch 4096 --data data/nerfstudio/aspen
      '''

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
