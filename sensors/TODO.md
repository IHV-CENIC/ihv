# Sensor TODO

This file owns current work for `sensors/`. Use the [sensor guide](README.md) for directory
contents and the [project tracker](../TODO.md) for cross-project work. Completed work belongs
in the [changelog](../CHANGELOG.md). Evidence links under `../tmp/` are local and unavailable
in a fresh checkout.

## Firmware and fleet recovery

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
  - [/] Implement transparent uplink forwarding with the original LoRaWAN frame bytes and
    unchanged Kona. Use the verified group-zero path without extra relay or P2P group bytes.
    Downlinks, OTAA completion and acknowledgments are deferred. Use an already joined sensor
    with unconfirmed uplinks for initial acceptance. See the
    [transmit plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/transparent-uplink.md).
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

- [ ] Explain and qualify InfluxDB full-restore behavior for the five restored-only
      measurements in the July 27–August 3 window. The September 28 restore contains 89,013
      extra Flux records. Preserve the backup and current data. Prove the delete or index
      mechanism and a safe recovery procedure before relying on restored historical coverage.
      See the [runtime findings](influxdb/runtime/README.md#independent-full-backups) and
      [restore drill](../tmp/tasks/storage/influx-full-backup-restore-2026-09-28.md).

## Analysis and dashboards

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
