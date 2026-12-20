# Sensor TODO

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

This file owns current work for `sensors/`. Use the [sensor guide](README.md) for directory
contents and the [project tracker](../TODO.md) for cross-project work. Completed work belongs
in the [changelog](../CHANGELOG.md). Evidence links under `../tmp/` are local and unavailable
in a fresh checkout.

## Priority

- [x] Keep the Nextcloud chunk scan from holding back the Mac watchdog heartbeat. The check
      `nextcloud-temp-files` scanned both `IHV-UPLOAD` trees and `IHV` every 6 hours inside the
      60-second watchdog run, so no heartbeat went out until the scan ended. The gaps just
      before 02:00, 08:00, 14:00, and 20:00 UTC lasted 173 to 460 seconds from December 15
      to 16. Gaps over 180 seconds fail `IHVChirpStackArchiveDeadmanStale`, as at 02:05 and
      14:07 UTC on December 16. The new LaunchAgent `com.ihv.nextcloud-temp-audit` runs the
      scan every 5 minutes, and the watchdog only reads its last verdict. We deployed both
      agents at 22:37 UTC on December 16 with our approval. The watchdog log on the Mac is also
      727 MB, because it adds one record each minute and nothing rotates it. Done December 17.
      The first fresh scan in the new agent started at 02:02:34 UTC with `"cached": false` and
      ended at about 02:07 UTC. It found no orphaned chunks. From 01:40 to 02:08 UTC the
      longest gap between watchdog runs was 66 seconds, and `IHVChirpStackArchiveDeadmanStale`
      did not fire.
      [Evidence](../tmp/tasks/dev/alert-audit-1216/README.md#mac-watchdog-heartbeat-gaps),
      [Deploy](../tmp/tasks/storage/watchdog-audit-agent-1216/README.md)

- [x] Rotate the Mac Studio watchdog logs. `chirpstack-archive-watchdog.log` was 727 MB on
      December 16, because launchd adds one record each minute and nothing rotates it. On
      December 17 we chose a new log each month, with the old months kept compressed. Before
      each agent module, `storage/macos/run-mac-watchdog.sh` now runs
      `storage.scripts.mac_watchdog.log_rotation`. It moves a log that began in an earlier
      month to `~/Library/Logs/ihv/archive/`, and a later run compresses it. The first run
      after the deploy moves the 727 MB log. Done December 19: we approved the deploy on
      December 18, and `storage/macos/deploy_mac_watchdog.sh` ran at 04:52 UTC. The first run
      moved the 751 MB log to `archive/`, and the next run compressed it to
      `chirpstack-archive-watchdog.2026-08-21_to_2026-12-19.log.gz`, 24.9 MB. The next runs
      passed all 27 checks. [Rollout](../tmp/tasks/dev/simplify-pass-1218/README.md#rollout)

- [x] Restore the daily ChirpStack service-state backup on the Mac Studio. Its run at 09:20 UTC
      on December 8 failed within 55 seconds, before the Redis upload. West S3 has no December
      8 Redis or Mosquitto file. So both Mac Studio deadman checks fail each minute, and
      `chirpstack-archive-backup-east` fails each hour with "different UTC days". The database
      dumps of 09:08 and 09:10 UTC arrived, so Docker, the disk, and S3 worked. The cause is in
      `~/Library/Logs/ihv/ihv-chirpstack-service-state-backup.log` on the Mac, and namespace
      access cannot read it. The run at 09:20 UTC on December 9 passed. Both deadman checks
      passed at 09:36 UTC, and `chirpstack-archive-backup-east` verified the December 9 Redis
      and Mosquitto files at 09:43 UTC. The cause of the December 8 failure stays on the Mac.
      [Evidence](../tmp/tasks/sensors/chirpstack-deadman-1208/README.md#recovery-on-december-9)
- [x] Clear the Mac archive delivery backlog. From 09:22:59 UTC on December 10, each
      `chirpstack-archive` heartbeat fails `delivery-backlog`, and the cluster dead-man fails
      each minute. The backlog cleared at 14:11 UTC on December 11 and returned at 09:23:58 UTC
      on December 12. The sensor API and InfluxDB still got current data from all 25 devices.
      But ThingsBoard stored no LoRaWAN reading newer than 11:17 UTC on December 12. A faulty
      rule-engine Pod rejected part of the LoRaWAN messages, and the failed rows then blocked
      every later ThingsBoard row. We saved an extra archive backup and restarted the Pod at
      03:40 UTC on December 14. All 145 failed rows then succeeded. Done December 14. The
      replay sent the remaining rows, and both alerts cleared: the ThingsBoard freshness alert
      after 11:29:30 UTC and `delivery-backlog` after 11:34:30 UTC. The `chirpstack-archive`
      heartbeat at 11:49 UTC had no failed check.
      [Evidence](../tmp/tasks/sensors/chirpstack-backlog-1214/README.md#drain-end)
- [WAIT] Keep failed ThingsBoard rows from blocking the later rows. The replay claims the
  oldest due row of a sink first, so on December 12 the 145 failed rows took every ThingsBoard
  claim for about 40 hours. We approved the build and the replay restart on December 18. Wait:
  the subitem. [Evidence](../tmp/tasks/sensors/chirpstack-backlog-1214/README.md#cause)
  - [x] Claim rows without an attempt before retried rows within each sink, each group in event
        order. A test on a real PostgreSQL 18 ledger shows that later untried rows get the
        claim and that retried rows fill a claim the untried rows leave open. The compose file
        names the new image tag `untried-first-20261214`.
  - [WAIT] On the Mac Studio, build `ihv/chirpstack-local-archive:untried-first-20261214` from
    the runtime bundle, install the overlay with the new tag, and recreate only
    `chirpstack-local-replay`. Then check that the replay claims new ThingsBoard rows while a
    retried row is due. Done December 19 except the check: image `8131a1288e2a` from the bundle
    of `d1bf5b7fb`, and replay recreated at 04:55 UTC. Replay is healthy and delivers each
    batch, and the archive writer still runs `sink-fairness-20261002` until its next recreate.
    Wait: a retried row that is due, for the check.
    [Rollout](../tmp/tasks/dev/simplify-pass-1218/README.md#rollout)
- [x] Alert when LoRaWAN data stops reaching a sink, and on each failed Mac watchdog check. On
      December 12 a rule-engine Pod dropped LoRaWAN messages for 40 hours. Only the first
      deadman failure sent an alert, and we found the fault by chance. Prometheus stays the
      only sender. We approved the Mac Studio deploys on December 13.
      [Plan and evidence](../tmp/tasks/sensors/lorawan-delivery-alerts-1214/README.md)
  - [x] Alert when ThingsBoard stores no LoRaWAN reading for 30 minutes. The query runs on the
        CloudNativePG exporter. Live at 06:13 UTC on December 14, and its first email went out
        at 06:21 UTC.
  - [x] Add per-sink delivery checks to the Mac watchdog: `delivery-thingsboard`,
        `delivery-influxdb`, and `delivery-postgres-http`. Live at 06:39 UTC on December 14.
  - [x] Send the summary and exit code of each failed check in the Mac watchdog heartbeat. The
        watchdog went live at 07:07 UTC on December 14.
  - [x] Export watchdog metrics from the sensor API, and alert on each failed check in
        Prometheus. Sensor image `4912bc02` went live at 07:19 UTC on December 14, and the
        rules at 07:20 UTC. The first `IHVLoRaWANDeliveryFailing` email went out at 07:24 UTC.
        `ihv-alert-audit` runs the same image, and the audit CLI works again.
  - [x] Enable ThingsBoard rule-engine metrics and alert on rule failures. The rolling restart
        ended at 07:39:44 UTC on December 14, and the scrape and three rules went live at
        07:59:59 UTC. Both Prometheus replicas scrape both Pods.
- [x] Alert when a rule-engine Pod stops consuming messages without timeouts. Such a Pod adds
      no failed or timed-out count, and a rule node that sends a message to its Failure branch
      counts a success. `IHVThingsBoardRuleEngineStalled` fires when one Pod processes no Main
      message in 15 minutes while another Pod still processes, for 10 minutes. On December 14
      each Pod processed at least 64 Main messages in every 10 minutes, and the expression
      returned no series over 13 hours. Live at 19:57 UTC on December 14.
      [Evidence](../tmp/tasks/sensors/lorawan-delivery-alerts-1214/README.md#follow-ups)

- [x] Decode matric frames with a CR and a legacy checksum. SDI-12-LS-US915-1 (P) and -2 (Cc)
      send `0.0 9.5\rv6` below 10 °C, and the parser rejected that shape. The public API,
      charts, and API exports lost every reading below 10 °C for P and Cc: 526 frames in 30
      days, all with a valid legacy checksum. The parser now accepts the shape as a partial
      frame only after its legacy checksum passes. A replay of 30 days changed none of the
      33,401 frames that decoded before. API image `7f3b352f` went live at 01:26 UTC on
      December 5. From 12:07 to 18:26 UTC on December 4, P now has 75 readings from 9.1 to 9.9
      °C, and before it had none. The Sensor Data notebooks get the fix with their next image.
      [Evidence](../tmp/tasks/sensors/matric-below-10c-1205/README.md)

## Firmware and fleet recovery

- [SKIP] Obtain supported local readbacks of TEROS22 logger commands, DATACUT, and timing.
  Qualify the 6,371-row source-framing cohort before changing parsing or interpreting those
  values. Recover only supported temperatures. Preserve missing values and quality flags. The
  local source-control record was not kept. Blocker: the readbacks need a person with local
  access to the installed logger.

- [SKIP] Obtain the four installed TEROS22 configuration readbacks. Verify power and radio
  capacity, qualify complete scheduled capture on one unit, and pass release checks before
  activation. Commission each new unit. Preserve missing-temperature flags, calibration
  uncertainty, and Google reports.
  [Commissioning procedure](chirpstack/TEROS22_COMMISSIONING.md). The local prepared-fix record
  was not kept. Blocker: the readbacks need a person with local access to each installed unit.

- [SKIP] Investigate PurpleAir A/B particulate disagreement with physical inspection and a
  colocated reference. Keep both channels and estimate variants separate. Preserve Google
  reports and retained agreement evidence. The local diagnosis record was not kept. Blocker:
  the check needs a physical inspection and a colocated reference instrument at the site.

- [SKIP] Obtain fresh NFC settings and colocated CO2 reference measurements for P, B North, and
  F before interpreting slope effects or applying a correction. Preserve original values and
  Google reports. The local offset diagnosis record was not kept. Blocker: NFC readings and
  reference measurements need a person at each sensor with a reference instrument.

- [SKIP] Explain unequal report counts using exact installed timer readbacks. Distinguish RF
  loss from forwarding. Add shared observation-count tables to both report paths. Preserve
  values, quality exclusions, sampling evidence, and Google reports. The local report-count
  diagnosis record was not kept. Blocker: the timer readbacks need a person with local access
  to the installed devices.

- [WAIT] Test a read-only bridge from the Govee account to IHV MQTT for the H5901 timer and
  H5044 gateway. Check which events the timer exposes through the
  [Govee MQTT event API](https://developer.govee.com/reference/subscribe-device-event). If
  watering events are missing, check the account stream from the
  [H5901 hardware test](https://github.com/lasswellt/govee-homeassistant/issues/135). Run a
  short watering cycle from the app. Compare valve open and close timestamps and any reported
  water volume with the app history. Publish verified fields on a dedicated IHV MQTT topic.
  Wait: our Govee API key and a short watering cycle run from the Govee app.

- [x] Add soil probe depth history to the
      [PostGIS sensor catalog](../map/SCHEMA.md#sensor-record). Key depth by DevEUI and probe
      channel, with a stable key for single probes. Add an assigned depth of 18 in (45.72 cm)
      to each probe's historical deployment. At deployment or redeployment, record the new
      depth and the actual UTC timestamp. Use the prior depth before that timestamp and the new
      depth from that timestamp onward. Prevent overlapping depth periods. Expose `depth_cm`
      through the public API and [export scripts](sensor-exports/README.md). Join each reading
      by its observation time. Test both sides of a redeployment and the exact transition time.
      The [design](../tmp/tasks/sensors/probe-depth-history-1204/README.md) stores change
      points, so periods cannot overlap.
  - [x] Add one depth lookup and a repository depth file with the 24 probes at 45.72 cm.
        `sensors/inventory/probe_depths.py` reads `sensors/data/probe_depths.json`.
  - [x] Add `depth_cm` to the export and snapshot commands.
  - [x] Add the catalog table, its audit rows, and a command that records a redeployment.
        `sensors/inventory/probe_depth_record.py` updates the depth file, and
        `load-probe-depths` loads it into `map_catalog_probe_depths` without deletes. The full
        schema plan ran twice in a throwaway Pod with the live catalog image (PostGIS 3.6.4,
        PostgreSQL 18.6). Read-only queries showed that the live audit table matches the plan.
        See [Probe Depth History](../map/SCHEMA.md#probe-depth-history) and the
        [PostGIS check](../tmp/tasks/sensors/probe-depth-history-1204/postgis-ddl-check-1204.log).
  - [x] Load the depth table in the live catalog. Run `load-probe-depths` in a Dagster Pod,
        then check the 24 rows and their audit rows. Job `ihv-load-probe-depths-1204` on
        Dagster image `b2fa1f73` inserted 24 rows at 01:57 UTC on December 5. The only schema
        change since the running Dagster image was the new table. A read-only check found 12
        devices at 45.72 cm from the historical start and 24 matching audit rows.
        [Load](../tmp/tasks/sensors/probe-depth-history-1204/README.md#live-load)
  - [x] Add `depth_cm` to the public API rows and its clients. The API adds it behind
        `include_depth=true`, like `include_quality`, so older notebook images and checkouts
        keep working. API image `70c7ca17` is live, and the export requests the API value, so
        each reading has one depth source.
  - [x] Let Sensor Data notebooks request depths with `include_depth=True`. The same image also
        carries the matric parser fix for local decoding. Hub release 51 serves image
        `f4a5977e` from 08:00 UTC on December 5.
        [Deploy check](../tmp/tasks/sensors/probe-depth-history-1204/README.md#notebook-image)

- [SKIP] Upgrade SDI-12-LS-US915-1, -2, and -3 from firmware 1.2.0 to 1.3.2. Use the genuine
  Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool. Back up each configuration and
  prepare rollback before upgrading one device at a time. Blocker: each upgrade needs a person
  at the device with the LA66 OTA adapter.
  [Firmware audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/sensors/dragino-firmware-audit-2026-10-16/README.md)
  - [SKIP] Qualify full decoded configuration capture on bench SDI-12, SE01 and SE0X sensors
    before updating the fleet. Map the remaining fields and qualify nondefault SDI tables,
    other models, and recovery. See the
    [full-flash qualification](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-full-flash.md).
    Blocker: the bench sensors need a person with the LA66 adapter.
  - [ ] Reconcile the older Apogee SDI-6 alias with the new SDI-12-LS-US915-6 inventory
        identity. Preserve historical measurements, firmware records and credentials by DevEUI.
        See the
        [bench record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/la66-config-capture/docs/validation/2026-10-17-la66-bench.md).
        The deployed Apogee UV device (`a8404117585fd05d`) and the bench SDI-12 sensor (DevEUI
        ending `B1F0`) share the name. A rename changes live ChirpStack and ThingsBoard
        records, and past InfluxDB readings keep the old name. On December 20 we decided that
        the deployed sensor keeps the name, and the bench node is `SDI-12-LS bench B1F0` in our
        records. [Decisions](../tmp/tasks/dev/decisions-1220/README.md)
  - [WAIT] Configure those three upgraded SDI nodes. Enable synchronized datalog, status
    reporting, and PNACKMD=1; verify device ACKs, status packets, confirmed uplinks, empty
    queues, and a recent locally stored record. Wait: the three firmware upgrades above.

- [SKIP] Resolve the four SE0X-LS devices. Their deployed 1.0.0 firmware has no documented
  history protocol. Obtain a vendor-supported firmware/protocol and validate it. Undocumented
  Dragino commands should not be tried on the live fleet. Blocker: Dragino has not supplied a
  supported firmware or history protocol.

- [SKIP] Resolve the two SenseCAP S2103 devices. The S2107 offline 0x7f protocol does not apply
  to S2103. Obtain an explicit supported firmware/storage contract. Blocker: the vendor has not
  supplied a supported firmware or storage contract.

- [SKIP] Qualify the inactive RAK seismic prototype before future deployment. Exclude it from
  active-fleet delivery, RF-loss and recovery completion criteria. Configure its current
  credentials, verify joining and telemetry, and validate persistent buffering before
  deployment. Blocker: the prototype needs a person to power it and check it on a bench.

- [SKIP] Add gateway-level protection for devices that cannot buffer. Commission a second,
  independently powered and connected gateway with overlapping RF coverage. Blocker: the site
  needs a second gateway with its own power and network link.

- [SKIP] Confirm DLOS8N repeater mode works with an LA66 in its USB port. Component
  requirements, firmware evidence and bench acceptance belong in the
  [gateway tracker](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/TODO.md).
  Use the [local repeater guide](dragino-gateway/REPEATER.md) for the deployment plan and
  [Kona guide](kona/README.md) for access and captured receiver settings. Keep Kona unchanged
  and use DLOS8N as a dedicated repeater. Service changes and reboots are authorized. Use LA66
  P2P v1.2.4 with bootloader v1.4 preserved and the pinned vendor USB candidate. Blocker: no
  management access to the DLOS8N. The offline work through October 21 is done, and each
  remaining step needs the device.
  - [SKIP] Implement transparent uplink forwarding with the original LoRaWAN frame bytes and
    unchanged Kona. Use the verified group-zero path without extra relay or P2P group bytes.
    Downlinks, OTAA completion and acknowledgments are deferred. Use an already joined sensor
    with unconfirmed uplinks for initial acceptance. See the
    [transmit plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/transparent-uplink.md).
    Blocker: no management access to the DLOS8N.
  - [SKIP] Install the complete helper, including radio.lua, ownership.lua and semtech.lua, and
    repeat native recovery/live checks. Blocker: no management access to the DLOS8N.
  - [SKIP] Enable and qualify boot startup after management access returns. Blocker: no
    management access to the DLOS8N.
  - [SKIP] Qualify physical USB reconnect, sustained operation and sole-path application
    delivery. Downlinks remain deferred. Blocker: no management access to the DLOS8N.

Use the [firmware procedure](FIRMWARE.md), [fleet guide](CHIRPSTACK.md#live-fleet), and
[component development records](DRAGINO_DEVELOPMENT.md) for the supported scope and remaining
bench checks. Component implementation work stays in the component repository's tracker.

## Sensor databases

- [/] Prevent invalid Timescale PGDATA permissions while the writer container runs. At each
  mount, the kubelet fsGroup pass writes mode `2770`. Spilo startup repairs it to `2700` on all
  three Pods. The October 16 outage needs a second change after startup. On December 20 we
  chose option 2, a guard in `ihv-timescaledb-spilo`. Test it on the standbys, then move the
  writer at the restart window that night, or at the next approved window.
  [Decisions](../tmp/tasks/dev/decisions-1220/README.md) On December 20 the guard went into the
  image source, and a local PostgreSQL 16 test passed.
  [Guard](../tmp/tasks/sensors/timescale-pgdata-guard-1220/README.md) The operator CRD has no
  `fsGroupChangePolicy`, so each tenant prevention changes the writer image. Preserve PVC
  contents, ownership, SQL readiness, and role guards. See the
  [record](../tmp/tasks/sensors/timescale-pgdata-1204/README.md). The outage came back on
  December 15: the writer served no SQL from about 09:06 to 18:10 UTC. At 18:10 UTC we ran the
  two Spilo mode commands in the running container, without a restart. The writer became the
  leader on timeline 77, and both standbys stream it.
  [Repair](../tmp/tasks/sensors/timescale-pgdata-1215/README.md) On December 18 a sidecar CPU
  change restarted the writer on `rci-tide-cpu-04.sdsu.edu` at 17:55 UTC. Spilo set PGDATA to
  `2700` at start, and the writer is the leader on timeline 80.
  [Restart](../tmp/tasks/dev/timescaledb-sidecar-cpu-1218/README.md)

- [x] Decide whether `IHVWorkloadMemoryCritical` subtracts active file cache for the native
      ThingsBoard PostgreSQL Pods. On December 16 we chose the Kafka estimate for every CNPG
      `postgres` container, in the warning and the critical alert.
      [Change](../tmp/tasks/dev/postgres-active-file-1216/README.md)

- [ ] Stop the memory underuse warning on the West TimescaleDB writer, or resize the writer.
      `IHVPodMemoryUnderutilized` started to fire for `thingsboard-timescaledb-0` at 11:47 UTC
      on December 7. In 14 days its memory use was 2.35 to 4.39 GiB of the 16 GiB request, with
      no restart. On September 9 the 16 GiB size was kept for the database cache. The alert
      already skips the 10 GiB standbys. Choices: let the alert skip the writer too, or resize
      it at its next approved restart. At 12 GiB the alert can still fire.
      [Evidence](../tmp/tasks/sensors/timescale-memory-1208/README.md) On December 20 we chose
      to resize the writer to 12 GiB at the restart window that night.
      [Decisions](../tmp/tasks/dev/decisions-1220/README.md)

- [x] Explain and qualify InfluxDB full-restore behavior for the five restored-only
      measurements in the July 27–August 3 window. The September 28 restore contains 89,013
      extra Flux records. Preserve the backup and current data. Prove the delete or index
      mechanism and a safe recovery procedure before relying on restored historical coverage.
      Result: damaged live field metadata hid the rows, and the restore was correct. The
      October 4 recovery proved this and repaired production. On December 4 the live July
      counts matched the restore exactly.
      [Check](../tmp/tasks/sensors/influx-restore-fidelity-1204/README.md)

## Analysis and dashboards

- [x] Load long chart windows in full. ATMOS reports every 30 seconds, so a window longer than
      about 7 days exceeds the 20,000 readings that the map chart reads in four pages. The API
      returns the oldest readings first, so the chart loses the newest readings and warns.
      Return interval summaries from the public API for the chart interval, and decode matric
      frames before they are summarized.
      [Window check](../tmp/tasks/map/sensor-verify-1205/README.md#partial-history)
  - [x] Add `/anonymous/v1/summaries` to the public API. Return the count, mean, minimum,
        maximum, and first and last times of each alias in each interval, aligned to the window
        start. Decode ATMOS and matric frames before they are summarized. Stream the standby
        response, and give summaries a separate, smaller query limit.
        [Live check](../tmp/tasks/dev/map-chart-summaries/README.md)
  - [x] Load the map chart from summaries. Merge the loaded intervals into a coarser interval
        without a new read, and read again for a finer one.
        [Live check](../tmp/tasks/dev/map-chart-summaries/README.md#frontend-deploy-december-5)

- [SKIP] Qualify EM500-CO2 temperature correction beside a colocated, aspirated air reference.
  Confirm local exposure, wind and timestamp meaning. Set the acceptance tolerance before
  fitting. Reserve whole dates and separate sensors for any transfer claim. Keep raw readings
  and operational calculations unchanged until qualification. See the
  [qualification plan](SOLAR_TEMPERATURE.md#qualification-before-derived-readings). Blocker:
  the site has no colocated, aspirated air reference beside the EM500-CO2 sensors.

- [x] Consider static `device_meta` enrichment for historical Flux queries through
      `tmp/write_influxdb_device_meta.py`. Preserve ingestion behavior.
      [Dashboard plan](dashboard/DASHBOARD.md) Result: not needed. No Flux dashboard reads
      InfluxDB. The export tool joins `data/device_block_map.json` in Python, and the public
      API joins inventory fields at read time. A `device_meta` write would add unread data to
      the production bucket.

## Legacy devices and shared cleanup

- [x] Review and clean EM300-DI references in project documentation, inventory and health
      audits. We confirm no current or future deployment at IHV. Remove active-fleet
      expectations from maintained guides and exclude it from IHV missing-device or outage
      findings. Review `CHIRPSTACK.md`, `dashboard/README.md`, audit tooling and related
      inventory entries. Keep dated historical evidence clearly labeled. Retire unused
      integration and inventory entries through the existing retirement scope. Do not schedule
      further source reconciliation or recovery work for this device. Result: The repository no
      longer has EM300-DI tooling or a full-history backfill for it. The shared inventory
      policy excludes it. The guides label its record historical.
      [Historical record](CHIRPSTACK.md#historical-em300-di-record)

- [WAIT] Regenerate `data/device_block_map.json`, `../GIS/data/IHV Sensors.csv`, and
  `dashboard/thingsboard/device_health.json` from live reads, so the EM300-DI entry leaves
  them. Review every unrelated change in each diff before the commit. The public sensor list
  drops the EM300-DI name with the next API image after that. Wait: our ThingsBoard credential
  file at `_private/credentials/thingsboard-credentials.secret.yaml`. The generators read it,
  and this checkout has none.

- [WAIT] Delete the EM300-DI ChirpStack device and application, and its ThingsBoard device and
  integrations. The repository no longer uses them. Wait: our explicit approval for each live
  object.
