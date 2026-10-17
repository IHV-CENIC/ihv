# Dragino source fork and improvement plan

## Result

Created six private GitLab development repositories in the `ihv-cenic` group. Its namespace
path is `ihv-cenic1`, with group ID `9025`. Each project has an `ihv-planning` branch with
`IHV_PLAN.md`. The original default branches retain their source baselines.

| Source                                                                      | IHV development project                                                                       | Role                                                                      |
| --------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| [dragino/LA66](https://github.com/dragino/LA66)                             | [LA66](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66)                                | Module firmware and host examples                                         |
| [dragino/LA66_Mobile_App](https://github.com/dragino/LA66_Mobile_App)       | [Android app](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app)              | USB/BLE application with an existing BLE `AT+CFG` path                    |
| Vendor v1.2 source archive                                                  | [Desktop Sensor Manager](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager)    | Original Python source, Qt UI, configuration maps, and OTA frequency file |
| [dragino/openwrt_lede-18.06](https://github.com/dragino/openwrt_lede-18.06) | [Gateway image builder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06) | OpenWrt build tree                                                        |
| [dragino/dragino-packages](https://github.com/dragino/dragino-packages)     | [Gateway packages](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-packages)                | Package feed and its branch history                                       |
| [dragino/dragino_fwd_src](https://github.com/dragino/dragino_fwd_src)       | [Gateway forwarder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder)              | Packet forwarding and optional LA66 relay                                 |

## Source and import verification

The five GitHub imports preserve all 18 upstream branch/tag references. Their commit IDs match
GitHub. These are cross-platform development copies, with no native GitHub fork link. See the
[import verification](evidence/import-verification.json).

The downloaded v1.2 archive contains original `OTA_Update.py` source. It includes the
configuration-memory read found in the Mac v1.1 bytecode. The desktop project contains five
original source/support files. Their hashes match the archive. This source import starts a new
Git history because the archive has none. See the
[desktop source provenance](evidence/desktop-source-provenance.json).

The repaired Mac app uses vendor v1.1 code. The available original source is v1.2. Compare
those versions before reusing packaging or claiming identical behavior. The
[archive inspection](evidence/downloaded-source-inspection.json) records which downloads
contain source. The [public source search](evidence/desktop-source-search.json) found no
separate desktop source repository in the inspected trees.

Each planning branch contains one documentation commit. The
[planning commit record](evidence/planning-commits.json) includes its URL and successful
content readback. The desktop planning branch also contains `VENDOR_SOURCE.json` with source
hashes. Preserve upstream attribution. Keep credentials and private configuration dumps outside
Git.

The stock configuration-update routine modifies, erases, and writes after reading. It cannot
serve as a read-only backup. The public Android source supplies BLE `AT+CFG`, but no inspected
OTA upgrade routine. See the
[Mac inspection](../la66-ota-runbook-2026-10-16/evidence/configuration-readback-inspection.json)
and
[Android scan](../la66-ota-runbook-2026-10-16/evidence/public-mobile-source-inspection.json).

## Gateway qualification

The photographed gateway board is DLOS8N-v2.0.0. Verify the deployed release and build profile
before selecting image-builder, package-feed, and forwarder revisions. A source fork does not
prove image compatibility. Build on a case-sensitive filesystem because `.config.FULL` and
`.config.full` coexist in the source. Preserve the existing local source checkouts and their
uncommitted files. No gateway access or deployment was needed for these imports.

## First slice: capture configuration without changing settings

The output must identify the device, firmware, capture time, transport, and configuration
coverage. Save raw responses and a readable summary in private storage. Distinguish server
registration from settings read directly from the sensor.

Use the documented BLE `AT+CFG` path as the reference. Investigate a small host-side LA66
reader as a separate transport. Permit only the handshake and verified read operations. Exclude
erase, flash, configuration-write, and remote-reset operations from the backup path.

Verify response identity, lengths, checksums, timeouts, and address bounds. Record the exact
memory layout supported by each model and firmware. Reject unknown layouts. Do not call a raw
memory block a full backup until its coverage is verified against the console dump.

Qualification requires one physically accessible sensor. Compare repeated LA66 reads with the
BLE dump before trying another model. Confirm normal telemetry afterward. A sensor reset or
reactivation is still needed for the private OTA connection.

Stop this slice if coverage needs undocumented settings or sensor firmware changes. Use the
documented console backup for the immediate upgrade. Keep further protocol work separate.

## Later improvements

- Add repeatable builds, focused protocol tests, and versioned host artifacts.
- Separate USB/BLE transports from device operations and screen code.
- Add inventory-based selection and explicit credential handling.
- Export configuration with coverage checks and before/after comparisons.
- Improve firmware selection, image validation, failure logs, and recovery guidance.

Prioritize those changes after the first backup passes qualification. Decide Android support
and desktop packaging from the selected source and measured build effort.

## Current operational state

The maintained [firmware guide](../../../../sensors/FIRMWARE.md) contains server-export and
Android BLE backup instructions. A private server snapshot for the first candidate exists. The
full sensor-settings dump remains pending physical access. No sensor reset, configuration
write, or firmware transfer was performed during this investigation.
