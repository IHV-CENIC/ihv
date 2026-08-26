# IHV - TODO Tasklist

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- thingsboard/chirpstack:
  - generate chirpstack.json: export all sensor configurations and document in this file
  - matric sensor parsing - review product documentation and confirm configuration in
    thingsboard/chirpstack is accurate

- configure chirpstack to integrate with sage node

- Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the SDI-12
  and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical measurement
  keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with duplicate and
  conflict rejection. Do not issue 0x31 history requests until this is complete; the current
  risk is recording recovered observations as new data. See
  [CHIRPSTACK.md (line 482)](/Users/josephording/Downloads/ihv/CHIRPSTACK.md:482).

- Upgrade SDI-12-LS-US915-1, -2, and -3 from firmware 1.2.0 to at least 1.3.0. Use the genuine
  Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one device at a time
  with configuration backup and rollback readiness.

- Configure those three upgraded SDI nodes. Enable synchronized datalog, status reporting, and
  PNACKMD=1; verify device ACKs, status packets, confirmed uplinks, empty queues, and a recent
  locally stored record.

- `EM300-DI` is a legacy device outside the IHV project scope. Retain its existing audit
  evidence and tooling until it is retired, but do not schedule further source reconciliation
  or recovery work. Remove the device and its remaining integration and inventory entries in a
  future legacy-device retirement.

- Resolve the four SE0X-LS devices. Their deployed 1.0.0 firmware has no documented history
  protocol. Obtain a vendor-supported firmware/protocol and validate it, or replace the four
  nodes with storage-capable models. Undocumented Dragino commands should not be tried on the
  live fleet.

- Resolve the two SenseCAP S2103 devices. The S2107 offline 0x7f protocol does not apply to
  S2103. Obtain an explicit supported firmware/storage contract from Seeed or replace both
  devices with models offering persistent offline buffering.

- Decide the RAK seismic prototype’s status. If it remains part of the fleet, make it join
  successfully and implement a persistent firmware ring buffer containing original timestamps,
  sequence IDs, payloads, bounded replay, and acknowledgement-based deletion. Otherwise remove
  it from the production inventory.

- Add gateway-level protection for devices that cannot buffer. Commission a second,
  independently powered and connected gateway with overlapping RF coverage. This is the only
  immediate way to survive a failure of the sole gateway without replacing every unsupported
  endpoint.

- Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
  counter, FPort, raw payload, and receive metadata. This prevents another situation where only
  sink-arrival timestamps survive and canonical backfill becomes impossible.

- shade - quantify sunlight dappling in rgb imagery
- look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side of
  leaf = less green

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

## Pending Tasks

## Maintenance

- [x] Make the external ChirpStack archive deadman resilient to transient public-route/TLS
      failures without masking stale or missing heartbeats.

- [x] Use PostgreSQL `clock_timestamp()` for Mac Studio receipt freshness and cover concurrent
      inserts.

- [x] Restore the Mac Studio nightly reconciliation payload's complete Python dependency
      closure and verify the deployed job.

- [x] Harden the Mac Studio nightly upload against external-disk stalls with disk-idle
      prevention, stage timestamps, bounded watchdogs, and post-sync APFS verification.

- [x] Restore stable ThingsBoard telemetry and archive delivery after the Valkey node failure.

- [x] Retire the original ThingsBoard Valkey generation after a cluster administrator proves
      Pod `943526c4-13fd-4dbc-b3af-7fbf3d8cba67` is stopped and its RWO CSI attachment is
      detached. Keep PVC `data-thingsboard-native-valkey-0` through the rollback window; do not
      force-delete the stuck writer or remove its claim based only on namespace-level state.

- [x] Restore full ThingsBoard Kafka replication after cluster-side recovery of
      `gp-engine.hpc.okstate.edu`. Broker 1 was unready while brokers 0 and 2 retained the
      KRaft quorum and all partitions; old-process and RWO-detachment proof was required before
      replacing the stateful ordinal.

- [x] Reconcile ThingsBoard-created Kafka topic `min.insync.replicas` overrides with the
      three-broker durability contract. The live brokers default to 2, but 246 of 247 topics
      explicitly override the value to 1; identify the ThingsBoard topic-creation owner, update
      existing topics with a rollback plan, and add regression and live verification coverage.
