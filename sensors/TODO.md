# Sensor TODO

This file owns current work for `sensors/`. Use the [sensor guide](README.md) for directory
contents and the [project tracker](../TODO.md) for cross-project work. Completed work belongs
in the [changelog](../CHANGELOG.md). Evidence links under `../tmp/` are local and unavailable
in a fresh checkout.

## Analysis maintenance

- [x] Make sensor analysis and dual-path reporting repeatable. Produce the October 1 through
      November 11 report through native Sheets/Docs and CLI/Markdown. Document dependencies,
      parameterized commands, quality rules, and verification. Preserve operational edits. See
      [task evidence](../tmp/tasks/sensors/reusable-report-20261111/).

- [x] Retire the unregistered Dragino Android Bluetooth prototype and its exclusive resources.
      Preserve registered entry points and active compiled code after resource-ID
      normalization. Pass 53 unit tests, lint and APK builds. Remove 36 deleted-file lint
      exceptions. See the
      [component record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-22-unused-prototype.md).

- [x] Separate rehearsal HTTP and native process ownership. Preserve filename and package
      entrypoints, backup guards, token responses, process deadlines, and workflow ordering.
      Validate isolated command payloads and direct-owner tests. See the
      [local record](../tmp/tasks/dev/simplify-docs-2026-10-21/README.md).

- [x] Separate sensor export records and file writers from publication. Share Excel text
      safety. Preserve notebook imports, native values, exclusive outputs, query retries,
      progress, and publication order. Validate the isolated runtime payload and split tests by
      their direct owners. See the
      [local record](../tmp/tasks/dev/simplify-docs-2026-10-21/README.md).

- [x] Separate sensor notebook document rendering from workflow cell sections. Preserve exact
      generated notebook bytes and both generator entrypoints. See the
      [local record](../tmp/tasks/dev/simplify-docs-2026-10-21/README.md).

- [x] Separate sensor CSV decoding from source selection and statistical analysis. Update cache
      callers, packaged sources, and helper hashes. Preserve saved notebook calls, decoded
      values, time bins, missing data, cache reuse, and chart output. Split tests by concern.
      Validate and review the slice before committing it. See the
      [local record](../tmp/tasks/sensors/csv-statistics-owner-2026-10-21/README.md).

## Firmware and fleet recovery

- [x] Publish the October 22 Dragino refinements to the IHV forks and main repository. Verify
      all eleven relay-fixture paths and fifteen Android-cleanup paths at immutable commits,
      including the four deleted Android files. Direct retries resolve the earlier HTTP 500/503
      failures. Keep the
      [fixture receipts](../tmp/tasks/sensors/dlos8n-runtime-fixture-2026-10-22/TASK.md) and
      [Android receipts](../tmp/tasks/sensors/dragino-retire-prototype-2026-10-22/TASK.md). No
      device access or upstream merge request occurred.

- [ ] Upgrade SDI-12-LS-US915-1, -2, and -3 from recorded firmware 1.2.0 to 1.3.2, the latest
      public release verified on 2026-10-16. See the
      [firmware audit](../tmp/tasks/sensors/dragino-firmware-audit-2026-10-16/README.md). Use
      the genuine Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one
      device at a time with configuration backup and rollback readiness.
  - [ ] Qualify full decoded configuration capture on bench SDI-12, SE01 and SE0X sensors
        before updating the fleet. The normal app reads 1,408 bytes. The diagnostic profile
        captured all internal flash on SDI-12 sensor B1F0. Map the remaining fields and qualify
        nondefault SDI tables, other models and recovery before fleet upgrades. See the
        [full-flash qualification](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-full-flash.md).
  - [ ] Reconcile the older Apogee SDI-6 alias with the new SDI-12-LS-US915-6 inventory
        identity. Preserve historical measurements, firmware records and credentials by DevEUI.
        See the
        [bench record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/la66-config-capture/docs/validation/2026-10-17-la66-bench.md).
  - [ ] Configure those three upgraded SDI nodes. Enable synchronized datalog, status
        reporting, and PNACKMD=1; verify device ACKs, status packets, confirmed uplinks, empty
        queues, and a recent locally stored record.

- [ ] Resolve the four SE0X-LS devices. Their deployed 1.0.0 firmware has no documented history
      protocol. Obtain a vendor-supported firmware/protocol and validate it. Undocumented
      Dragino commands should not be tried on the live fleet.

- [ ] Resolve the two SenseCAP S2103 devices. The S2107 offline 0x7f protocol does not apply to
      S2103. Obtain an explicit supported firmware/storage contract.

- [ ] Qualify the inactive RAK seismic prototype before future deployment. Exclude it from
      active-fleet delivery, RF-loss and recovery completion criteria. Configure its current
      credentials, verify joining and telemetry, and validate persistent buffering before
      deployment.

- [ ] Add gateway-level protection for devices that cannot buffer. Commission a second,
      independently powered and connected gateway with overlapping RF coverage.

- [/] Confirm DLOS8N repeater mode works with an LA66 in its USB port. Component requirements,
  firmware evidence and bench acceptance belong in the
  [gateway tracker](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/TODO.md).
  Use the [local repeater guide](dragino-gateway/REPEATER.md) for the deployment plan and
  [Kona guide](kona/README.md) for access and captured receiver settings. Keep Kona unchanged
  and use DLOS8N as a dedicated repeater. Service changes and reboots are authorized. The LA66
  runs P2P v1.2.4 with bootloader v1.4 preserved. A pinned vendor USB candidate exists.
  - [x] Record vendor artifacts, local recovery/candidate bundles and serial ownership.
  - [x] Locate Kona SSH and capture readable software and receiver configuration without
        changes.
  - [x] Verify initial stock LA66 group-zero transmission. Binary replay and two independent
        Kona radio receipts preserve complete frame bytes. See the
        [transmit record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66/-/blob/ihv-planning/docs/ihv/2026-10-21-transparent-transmit.md).
  - [/] Implement transparent uplink forwarding with the original LoRaWAN frame bytes and
    unchanged Kona. Use the verified group-zero path without extra relay or P2P group bytes.
    Downlinks, OTAA completion and acknowledgments are deferred. Use an already joined sensor
    with unconfirmed uplinks for initial acceptance. See the
    [transmit plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/transparent-uplink.md).
  - [x] Resolve external LA66 USB power and detection. GPIO1 output low powers the socket. The
        existing GPIO-switch service now applies that persisted setting. The LA66 appears at
        `1-1.2`/ttyUSB5 and answers read-only `AT+CFG` at 9600 baud. GPS remains separate. See
        the
        [control record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-usb-power-control.md#verified-result).
  - [x] Verify GPIO1 boot persistence. A new boot ID, output-low GPIO1 and expected LA66, GPS
        and EC25 enumeration pass after an authorized reboot.
  - [x] Qualify the bounded localhost UDP helper with actual ATMOS traffic. Three 96-byte
        frames reach Kona byte for byte, with one application event each. Own-radio repeats are
        suppressed; exact LA66 restoration passes. See the
        [ATMOS checkpoint](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-atmos-relay.md).
  - [x] Install continuous operation and verify native startup interruption, worker recovery,
        exact radio restoration and managed ATMOS repeating. Preserve Kona and GPS.
  - [x] Add offline runner lifecycle coverage and fix false restoration reporting when the LA66
        is missing with a pending journal. See the
        [offline record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-offline-recovery.md).
  - [x] Give LA66 configuration one protocol owner and reconcile helper docs. Preserve prior
        lifecycle traces and pass 27 host scenarios. See the
        [protocol-owner record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-radio-owner.md).
  - [x] Give serial lock lifecycle one owner. Preserve prior traces and pass 30 host scenarios.
        See the
        [ownership record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-serial-ownership.md).
  - [x] Separate local UDP input handling from transparent relay orchestration. All 30 prior
        traces match on both interpreters. Pass direct protocol fixtures and 33 lifecycle
        cases. See the
        [input-owner record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-semtech-input.md).
        Native loading remains open.
  - [x] Share wrapped-frame decoding and receive-length checks across both vendor receivers.
        Host fixtures and valid-state comparisons pass in both modes. See the
        [frame record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/relay-frame.md).
        Matching SDK build and device qualification remain open. The transparent helper is
        unchanged.
  - [x] Consolidate the vendor wrapped-relay HEX encoders and reject oversized USB copies.
        Sanitizer fixtures and valid-byte parity pass in both build modes. See the
        [encoder record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/relay-frame.md).
        SDK build and wrapped relay qualification remain open. The transparent helper is
        unchanged.
  - [x] Separate the offline gateway fixture from relay lifecycle scenarios. Preserve all 33
        cases and 1,106 assertions. Exact traces and 48 final run states match on both Lua
        interpreters. See the
        [test ownership record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-22-runtime-fixture.md).
        Production source and device installation are unchanged.
  - [ ] Install the complete helper, including radio.lua, ownership.lua and semtech.lua, and
        repeat native recovery/live checks.
  - [ ] Enable and qualify boot startup after management access returns. The Mac changed
        networks before the reboot command connected. At the last check, service ran with boot
        startup disabled.
  - [ ] Qualify physical USB reconnect, sustained operation and sole-path application delivery.
        Downlinks remain deferred.

Use the [firmware procedure](FIRMWARE.md), [fleet guide](CHIRPSTACK.md#live-fleet), and
[component development records](DRAGINO_DEVELOPMENT.md) for the supported scope and remaining
bench checks. Component implementation work stays in the component repository's tracker.

## Sensor databases

- [ ] Prevent recurrence of invalid Timescale PGDATA permissions. The October 16 writer outage
      clears after a guarded directory-only change from mode `2770` to `0750`. Identify the
      permission writer through tenant-owned evidence. Preserve PVC contents, ownership, SQL
      readiness, and role guards. Identify any permission change after startup before claiming
      prevention. A production writer interruption requires approval. See the
      [recovery record](../tmp/tasks/sensors/influx-underutilization-2026-10-16/README.md) and
      [startup and mount audit](../tmp/tasks/sensors/timescale-qualification-2026-10-17/README.md#permission-follow-up).
      Continue from the
      [isolated mount control](../tmp/tasks/sensors/timescale-permission-prevention-2026-10-17/README.md)
      and the
      [complete operator startup control](../tmp/tasks/sensors/timescale-operator-startup-2026-10-18/README.md).

- [x] Restore the documented historical Influx-to-Timescale gaps. Insert all 3,861 missing
      field records across the two audited hours. Verify all 7,782 frozen identities, mapped
      values and tags, preserving the 3,921 existing rows and unchanged Influx source. Repeated
      application inserts zero rows. Live watermarks advance without a bridge restart or
      configuration change. The hash-bound repair tool covers interrupted batches, retries and
      concurrent writers. Full lint, build, 6,861 main tests and 171 Dagster tests pass, with
      nine expected main skips. Broader historical parity remains unqualified. See the
      [repair and native evidence](../tmp/tasks/sensors/timescale-history-repair-20261117/README.md).

- [ ] Explain and qualify InfluxDB full-restore behavior for the five restored-only
      measurements in the July 27–August 3 window. The September 28 restore contains 89,013
      extra Flux records. Preserve the backup and current data. Prove the delete or index
      mechanism and a safe recovery procedure before relying on restored historical coverage.
      See the [runtime findings](influxdb/runtime/README.md#independent-full-backups) and
      [restore drill](../tmp/tasks/storage/influx-full-backup-restore-2026-09-28.md).

## Analysis and dashboards

- [x] Investigate whether ATMOS solar radiation can adjust temperature readings from sensors
      exposed to direct sunlight during part of the day, mainly the EM500 devices. The 14-day
      comparison finds solar-linked differences across all eight EM500-CO2 units. Preserve
      source readings. Cross-block agreement does not qualify true-air correction. See the
      [assessment](SOLAR_TEMPERATURE.md).

- [ ] Qualify EM500-CO2 temperature correction beside a colocated, aspirated air reference.
      Confirm local exposure, wind and timestamp meaning. Set the acceptance tolerance before
      fitting. Reserve whole dates and separate sensors for any transfer claim. Keep raw
      readings and operational calculations unchanged until qualification. See the
      [qualification plan](SOLAR_TEMPERATURE.md#qualification-before-derived-readings).

- [ ] Consider optional static `device_meta` enrichment for historical Flux queries. The
      completed schema and dashboard review does not require this implementation. Retain the
      recorded option to create `tmp/write_influxdb_device_meta.py` without changing ingestion.

The [dashboard plan](dashboard/DASHBOARD.md) retains the completed schema and dashboard review.
The [dashboard guide](dashboard/README.md) owns usage, assets, access, and reconciliation.

## Legacy devices and shared cleanup

- [ ] Review and clean EM300-DI references in project documentation, inventory and health
      audits. The user confirms no current or future deployment at IHV. Remove active-fleet
      expectations from maintained guides and exclude it from IHV missing-device or outage
      findings. Review `CHIRPSTACK.md`, `dashboard/README.md`, audit tooling and related
      inventory entries. Keep dated historical evidence clearly labeled. Retire unused
      integration and inventory entries through the existing retirement scope. Do not schedule
      further source reconciliation or recovery work for this device.

The [project cleanup tracker](../TODO.md#cleanup-and-recovery) owns quarantined ThingsBoard and
Map resource retirement. Keep that shared task open until its process-stop, storage, fencing,
and history requirements pass.
