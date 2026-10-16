# Dragino sensor firmware audit - 2026-10-16

## Result

Three recorded devices need upgrades: `SDI-12-LS-US915-1`, `-2`, and `-3`, from 1.2.0 to 1.3.2.
Their sites are P (soil matric), Cc (soil matric), and I (ATMOS 41 weather station). The other
seven SDI-12 and SE01 nodes match their latest public releases. The four SE0X nodes have no
verified newer public release; their history-support question remains open.

## Scope and evidence

Use the [general OTA procedure](../../../../sensors/FIRMWARE.md) for field work. The
[device inventory](../../../../GIS/IHV%20Sensors.csv) records firmware in its
`Firmware version` column. Keep the dated upgrade findings in this audit.

Compare the 14 recorded Dragino sensor nodes with public Dragino releases. This audit uses
repository records and retained packets. It does not query devices, transmit downlinks, install
software, or flash the LA66 or sensors. The recorded versions can be stale.

Installed-version baseline:

- [Fleet guide](../../../../sensors/CHIRPSTACK.md#live-fleet): SDI-12 units 1-3 are 1.2.0,
  units 4-6 are 1.3.2, all four SE01 units are 1.3.2, and all four SE0X units are 1.0.0.
- [Existing upgrade and history notes](../../../../TODO.md#notes): SDI-12 units 1-3 already
  require upgrades to at least 1.3.0 for the documented datalog workflow. SE0X history support
  remains unresolved.
- [Device locations and identities](../../../../sensors/device_block_map.json).
- [Recorded inventory](evidence/recorded-inventory.json): includes all 14 nodes. Seven firmware
  values and their US915 band are independently decoded from retained FPort 5 status packets
  dated 2026-08-04. The other seven versions rely on the fleet guide.
- [Retained status packet source](../chirpstack/evidence/dragino-datalog-rollout.json).

## Recorded devices

| Device            | Block / use                           | DevEUI             | Recorded firmware | Evidence                |
| ----------------- | ------------------------------------- | ------------------ | ----------------- | ----------------------- |
| SDI-12-LS-US915-1 | P: Soil Matric Sensor - P             | `a8404111f05c5ef9` | 1.2.0             | Guide                   |
| SDI-12-LS-US915-2 | Cc: Soil Matric Sensor - Cc           | `a8404185fc5c53fe` | 1.2.0             | Guide                   |
| SDI-12-LS-US915-3 | I: Weather Station - I                | `a8404166ab5c5efb` | 1.2.0             | Guide                   |
| SDI-12-LS-US915-4 | B North: Soil Matric Sensor - B North | `a840415a365f1055` | 1.3.2             | Guide + retained status |
| SDI-12-LS-US915-5 | F: Soil Matric Sensor - F             | `a840412d525f1056` | 1.3.2             | Guide + retained status |
| SDI-12-LS-US915-6 | I: UV Sensor                          | `a8404117585fd05d` | 1.3.2             | Guide + retained status |
| SE01-LS-1         | Cc: Soil Sensor - Cc                  | `a8404169155dcab2` | 1.3.2             | Guide + retained status |
| SE01-LS-2         | P: Soil Sensor - P                    | `a84041d4915dcaab` | 1.3.2             | Guide + retained status |
| SE01-LS-3         | B North: Soil Sensor - B North        | `a8404101e35dd92b` | 1.3.2             | Guide + retained status |
| SE01-LS-4         | F: Soil Sensor - F                    | `a840412f365dd933` | 1.3.2             | Guide + retained status |
| SE0X-LS-1         | P: Soil Sensor (Quad) - P             | `a84041d7245dcd90` | 1.0.0             | Guide                   |
| SE0X-LS-2         | Ca: Soil Sensor (Quad) - Ca           | `a840418ea85dcd91` | 1.0.0             | Guide                   |
| SE0X-LS-3         | F: Soil Sensor (Quad) - F             | `a840417c755dd3cf` | 1.0.0             | Guide                   |
| SE0X-LS-4         | B North: Soil Sensor (Quad) - B North | `a84041d8ec5dcd94` | 1.0.0             | Guide                   |

## Public release comparison

Public release folders were inspected on 2026-10-16. "Latest" means the highest version visible
in the product's official linked release folder, not a private or unreleased image. See the
[release research and changelogs](../dragino-firmware-releases-2026-10-16.md).

| Recorded group            | Count | Recorded version | Latest public version         | Disposition                                                      |
| ------------------------- | ----: | ---------------- | ----------------------------- | ---------------------------------------------------------------- |
| SDI-12-LS-US915 units 1-3 |     3 | 1.2.0            | 1.3.2                         | Upgrade candidates; existing datalog prerequisite                |
| SDI-12-LS-US915 units 4-6 |     3 | 1.3.2            | 1.3.2                         | No version upgrade indicated                                     |
| SE01-LS units 1-4         |     4 | 1.3.2            | 1.3.2                         | No version upgrade indicated                                     |
| SE0X-LS units 1-4         |     4 | 1.0.0            | v1.0, published under SE0X-LB | No newer release verified; retain model and history-support hold |

The release sources are Dragino's linked
[SDI-12 1.3.2 folder](https://www.dropbox.com/scl/fo/27mhtx0klc118v9q0k43t/AGIx_soBZlfZOhcM3mHfvaw/SDI12-LB_v1.3.2?rlkey=7rcus10u87db8d694klek5lka&dl=0),
[SE01 1.3.2 folder](https://www.dropbox.com/scl/fo/jeqm3rt7te7ihpmmhuyap/AHURDk3pnWkinNkkpyrMP44/SE01-LS_v1.3.2?rlkey=c9aji0yapfknmln6vy4j8yxc7&dl=0),
and
[SE0X firmware folder](https://www.dropbox.com/scl/fo/ztlw35a9xbkomu71u31im/AJgzNhFjiR23LRZOSa--OO0/LoRaWAN%20End%20Node/SE0X-LB/Firmware?rlkey=ojjcsw927eaow01dgooldq3nu&dl=0).

## Why prioritize SDI-12 units 1-3

Dragino's SDI-12 changelog records datalog support in 1.3, a PNACKMD fix in 1.3.1, and the
NEWLINE command plus a DATACUT '+' input fix in 1.3.2. The PNACKMD datalog feature is
documented for `DATAUP=0`. These are reasons to target 1.3.2 rather than stop at the older
1.3.0 minimum. The ATMOS 41 node uses a distinct SDI-12 command and payload configuration, so
validate that configuration during the first-device plan before changing it.

SE01 1.3.2 fixes a battery-voltage error; all four recorded SE01 devices already have that
version. SE0X is a distinct four-probe family with model byte `0xF9`; a SE01, SE02, or SE04
version number is not evidence of compatibility. Dragino's datasheet documents the LS solar
variant, but the shared public firmware folder is labeled SE0X-LB. Confirm the exact image's
power-variant compatibility during flash preparation. No firmware substitution or new history
command is qualified by this audit.

## Upgrade preparation

The suggested sequence for these candidates is SDI-12 unit 1, then unit 2, then the ATMOS 41
node. Change the sequence if field access requires it. Verify each device before continuing.

The LA66 uses a separate OTA dongle image before it can update sensors over private LoRa.
Sensor images must match the exact family and region. The OTA workflow uses images without a
bootloader and requires each sensor's DevEUI and OTA password. Keep passwords outside this
report. See
[Dragino's OTA instructions](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/).

The visible release files include generic names such as `US915.bin`. This version comparison
does not establish that a particular binary excludes the bootloader or is ready for OTA. Verify
the image packaging and the LA66 bootloader before selecting the flashing artifact.

Before field work, refresh the installed version and capture the current configuration,
including SDI-12 commands, payload settings, reporting intervals, region, and network settings.
Retain a matching rollback image. Upgrade one device first and verify sensor readings, joining,
decoded values, and delivery before continuing. For the three old SDI-12 nodes, complete the
existing datalog validation in the TODO after upgrading. A firmware change alone does not prove
historical timestamp correctness or recover previously lost data.
