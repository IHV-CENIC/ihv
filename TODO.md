<!-- working-on: dashboard feature kickoff - document Thingsboard and InfluxDB access requirements, review the exported dashboard baselines, and identify the next live-access checks -->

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
  - [x] enrich `GIS/IHV Sensors - Sheet1.csv` with `IDB Device Name`/`euid` values from
        `GIS/IHV-LoRaWAN devices.xlsx`, append missing workbook inventory rows, and keep the
        side-by-side `Thingsboard coords`, `idb coords (if they exist)`, and `kmz coords`
        provenance columns refreshed from live ThingsBoard attributes and
        `GIS/IHV 2026-03-25.kmz`
  - [ ] import `dashboard/thingsboard/device_health.json` into the live ThingsBoard tenant and
        validate chart readability once dashboard write access is confirmed
    - Placeholder scan: repo-wide `TODO|FIXME|@todo` matches in this pass were task-tracker or
      changelog references to `TODO.md`; no actionable dashboard or planning stubs were found.
  - [x] propagate updated `GIS/IHV Sensors.csv` metadata (`label`, `slope`, confirmed `block`)
        into the device block map and ThingsBoard sync pipeline
    - [x] updated `generate_device_block_map.py` to read `Label`/`Slope` from renamed CSV
          (`IHV Sensors.csv`), use `euid` column (was `Match with EUI`), and include `label`
          and `slope` in all three lookup indexes (`by_device_name`, `by_dev_eui`, `by_block`)
    - [x] updated `sync_thingsboard_device_blocks.py` to write `label` and `slope` as
          `SERVER_SCOPE` attributes and fixed `block_source` reference to `GIS/IHV Sensors.csv`
    - [x] updated `enrich_sensor_sheet.py` default CSV path to `GIS/IHV Sensors.csv`
    - Options for InfluxDB/ThingsBoard enrichment documented in `dashboard/DASHBOARD.md`
  - [x] regenerate `dashboard/device_block_map.json` (re-run `tmp/generate_device_block_map.py`
        against live ThingsBoard once credentials are available)
  - [ ] re-run `tmp/sync_thingsboard_device_blocks.py --apply` after regenerating the map to
        push `label`, `slope`, and refreshed `block` into ThingsBoard `SERVER_SCOPE`
  - [x] align GIS metadata naming from `alias` to `label` after CSV schema update
    - [x] updated `tmp/generate_device_block_map.py` and
          `tmp/sync_thingsboard_device_blocks.py` to read and sync `label`
    - [x] updated focused tests and dashboard docs to reflect `Label`/`label`
  - [x] update KMZ parsing for SE0X quad sensors so `sensor 2` and `sensor 3` points are
        averaged into a single coordinate in `GIS/IHV Sensors.csv`
  - [x] normalize `GIS/IHV.kmz` SE0X placemark names and styles so child points follow the
        `SE0X-LS-# Sensor n` pattern and use the same cross icon style as `SE0X-LS-2 SOIL 1`
  - [x] update `GIS/IHV.kmz` so all device point placemarks share the same cross icon / label
        style as `SE0X-LS-2 SOIL 1`, without changing polygon or photo styles
  - [x] normalize device-point descriptions in `GIS/IHV.kmz` to a consistent field template
        (`Device Name`, `Block`, `Label`, `Slope`, `Fix Quality`, `EUID`) using
        `GIS/IHV Sensors.csv` as primary metadata source with KMZ fallback
  - [x] extend `GIS/IHV Sensors.csv` enrichment with `Fix` (from KMZ `Fix Quality`) and add
        separate `SE0X-LS-* Sensor 1-4` rows alongside each SE0X parent row
  - [ ] optionally: create `tmp/write_influxdb_device_meta.py` to write a static `device_meta`
        bucket per device for Flux join-based enrichment without ingestion pipeline changes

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
  - [/] after local backup machine cutover, retire `ihv-nextcloud-mirror-nightly` CronJob
    (suspend, then delete after cutover confirmed). The CronJob is now suspended in the
    cluster; keep the manifest and object for a short overlap before final deletion.
  - [x] investigate `ihv-s3-to-cephfs-nightly` failure and scope the CephFS mirror to the
        active `IHV_UPLOAD/` prefix
    - [x] confirmed the 2026-05-26 nightly Job failed with `DeadlineExceeded` after syncing the
          whole bucket for 4 hours
    - [x] updated `storage/k8s/s3-to-cephfs-cronjob.yaml` so the sync defaults to
          `S3_PREFIX=IHV_UPLOAD`, preserves that prefix on CephFS (`/data/IHV_UPLOAD/`), and
          skips `.sync_*.db*` metadata files
    - [x] removed `--fast-list` and lowered rclone concurrency (`--checkers 8`,
          `--transfers 4`) after the first manual rerun OOM-killed the `sync` container under
          the 2Gi limit
    - [x] applied the updated CronJob and confirmed a clean ad-hoc job runs with
          `s3src:ihv-cenic/IHV_UPLOAD/ -> /data/IHV_UPLOAD/` without the earlier OOM
  - [x] investigate and recover the `hub` deployment after the scheduled restart outage
    - [x] replaced the unsafe singleton `kubectl rollout restart` with a scheduled safe restart
          flow in `notebooks/k8s/jhub-hub-restart.yaml` that scales Hub to 0, waits for pod
          termination plus a detach grace period, then scales back to 1 without backfilling
          missed runs on unsuspend
    - [x] confirmed the live `hub` outage is a `FailedAttachVolume` multi-attach on the
          `hub-db-dir` RWO PVC rather than a broken JupyterHub values file
    - [x] repeated scale-down / scale-up attempts still hit the same stale `hub-db-dir`
          multi-attach on newly scheduled pods
    - [x] the stale `hub-db-dir` attachment eventually reconciled and the live `hub` Deployment
          recovered without further manifest changes
    - [x] manually exercised `jhub-hub-restart` with `jhub-hub-restart-manual-20260526-113921`
          and confirmed the replacement Hub pod returned healthy
  - [/] add explicit alerting on failed `jhub-hub-restart` Jobs
    - [x] wire SMTP-backed failure emails into `notebooks/k8s/jhub-hub-restart.yaml` with
          default recipient `ordingj@sonoma.edu`
    - [x] add `notebooks/k8s/jhub-hub-restart-email.secret.yaml.example` as the SMTP secret
          scaffold
    - [ ] create the live `jhub-hub-restart-email` Secret in `ihv-cenic` so failure emails can
          actually deliver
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
