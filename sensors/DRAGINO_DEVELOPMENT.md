# Dragino development records

Use the GitLab repositories below for component source, development records, validation results
and open work. Keep deployment policy and fleet procedures in this IHV repository. General
instructions belong in [FIRMWARE.md](FIRMWARE.md). Dated hardware results belong with the
component that produced them.

## Android source maintenance

The
[prototype removal](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-22-unused-prototype.md)
removes an unregistered Bluetooth draft and its exclusive resources. The active Bluetooth
owner, LA66 reader and registered LoRaWAN console remain. Its 36 deleted-file lint exceptions
are removed, with 226 existing entries retained. This cleanup does not change firmware,
configuration coverage or the tablet's installed build. Component validation and remaining
qualification stay in that record and the app tracker.

## Repository index

| Component                       | Branch and maintained records                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Combined Android app            | [Build and use](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/unified-android-app.md), [integration validation](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-17-unified-android-app.md), [open work](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/TODO.md)                                                                                                                                                |
| Internal-flash bench test       | [Procedure and current evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-full-flash.md), [verifier](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/tools/verify_flash_readback.py). SDI-12 sensor B1F0 qualification and read-only diagnostics.                                                                                                                                                                                                       |
| Android reader                  | [Reader instructions](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/la66-config-capture/Android/configReader/README.md), [coverage analysis](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/la66-config-capture/docs/configuration-coverage.md), [bench results](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/la66-config-capture/docs/validation/2026-10-17-la66-bench.md), [open work](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/la66-config-capture/TODO.md) |
| Android vendor 1.10.0 reference | [Recovery and limits](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/android-v1.10.0-recovery/reference/android-v1.10.0/README.md). The reader branch also retains this reference.                                                                                                                                                                                                                                                                                                                                                                    |
| LA66 firmware                   | [Source plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66/-/blob/ihv-planning/IHV_PLAN.md), [adapter installation](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66/-/blob/ihv-planning/docs/ihv/2026-10-17-ota-dongle-install.md), [IHV hardware and image inventory](la66/README.md)                                                                                                                                                                                                                                                                         |
| Desktop vendor v1.2 source      | [Source and plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager/-/blob/ihv-planning/IHV_PLAN.md)                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Recovered Mac v1.1              | [Recovery branch](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager/-/tree/mac-v1.1-recovery)                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| Recovered Windows v1.5          | [Recovery and verification](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager/-/blob/windows-v1.5-recovery/reference/windows-v1.5/README.md)                                                                                                                                                                                                                                                                                                                                                                                                                     |
| DLOS8/DLOS8N image builder      | [Vendor downloads and manifests](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/reference/dlos8-downloads/README.md), [research](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/reference/dlos8-downloads/RESEARCH.md), [validation](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/reference/dlos8-downloads/VALIDATION.md)                                                                                  |
| Gateway package feed            | [Development plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-packages/-/blob/ihv-planning/IHV_PLAN.md)                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| Gateway packet forwarder        | [Development plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/IHV_PLAN.md)                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |

These links name development branches. The upstream default branches retain their imported
baselines. Use a commit permalink when citing an exact tested source revision. A recovered
source reference does not establish a buildable application or hardware compatibility.

## Record each development slice

1. Update the component instructions, open work and dated validation record in its GitLab
   repository.
2. Record the source revision, artifact hashes, commands, outcomes, warnings and unverified
   behavior.
3. Commit and push the owned slice, then verify its remote revision and referenced files.
4. Link the component record from the relevant IHV guide and update this index when its
   location changes.

Keep current requirements in the owning repository's TODO or plan. Keep completed results in
its changelog or dated validation record. Local logs and before-state snapshots can remain in
ignored `tmp/tasks/sensors/`. A fresh checkout must be able to read the nonsecret conclusions
through the GitLab records without those local files.

Keep OTA passwords, LoRaWAN keys, raw configuration dumps, serial traces and private
inventories outside Git. Publish redacted metadata, hashes and conclusions. Check every copied
artifact before committing it. Do not copy an entire local task directory into a source
repository.

## Current qualification boundary

The diagnostic reader completed two matching 256 KiB internal-flash passes on the bench SDI-12
sensor with DevEUI ending `B1F0` and US915 v1.3.2. Its label says SDI-12-LS-US915-6, but the
deployed Apogee UV device (`a8404117585fd05d`) holds that name in ChirpStack and InfluxDB. Our
records call the bench sensor `SDI-12-LS bench B1F0`. The exact vendor application and v1.4
bootloader match. The offline map now matches 46 named fields against the saved BLE baseline,
including the default-only newline result. The default SDI table matches the earlier capture.
See the
[qualified scope and evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-full-flash.md).
See the
[field-map guide](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/sdi12-v132-field-map.md)
for the fourteen remaining non-slot fields and query-state limits. The normal app button still
reads 1,408 bytes. Full decoded coverage, nondefault tables, other sensor profiles, general
reply correlation, and restore remain open.

The revised bench reader recovered one missing reply before advancing to another address. The
cause of the missing replies and the earlier USB port-open failure remains unresolved. Continue
the
[Android open work](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/TODO.md).
No sensor firmware was upgraded. Gateway download research does not qualify a gateway image for
deployment. Continue the checks in each component record before relying on those results.

The
[fresh BLE and PIN record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-fresh-ble-pin.md)
records 105 freshly read fields and the Dragino Tools 0.3.6 PIN-input repair. The
[DR recheck](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-dr-recheck.md)
finds an unchanged 1,408-byte LA66 window. A post-reset BLE printout matches all 46 mapped
fields against the earlier qualified full image. The earlier DR mismatch cleared without a
flash change. Its cause remains unproven. Full configuration coverage remains unverified.

The
[SDI-12 query-source report](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/sdi12-v132-query-sources.md)
extends the offline comparison to 48 fields. It distinguishes saved NWKID and image identity
from twelve remaining runtime, hardware and hybrid queries. The exact DR trace separates
configured and effective values. Counter persistence, RX overrides and recovery remain open.

The
[counter audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/sdi12-v132-counter-persistence.md)
traces direct MIB setters and conventional flash-controller references. Bootloader v1.4 startup
clears the application counter and join-state RAM locations. A later RAM read cannot recover
their pre-reset contents. Persistence and session recovery remain unverified.

The
[SE01-LS-5 baseline](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-se01-ls5-ble.md)
contains 57 authenticated BLE fields from C8FF before an OTA reset. It reports SE01-LS US915
v1.3.2. The fresh
[SE01 flash comparison](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-se01-flash.md)
qualifies two matching complete 256 KiB LA66 passes and the exact installed vendor application.
The separate SE01 field map and Device info rendering remain open. Dragino Tools 0.3.7 also
replaces the separate connection banner with connected devices pinned to the top of discovery
and current status in each row. See the
[device-list validation](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-discovery-rows.md).
The list checks use synthetic connection snapshots. Live radio transitions remain unqualified.

The
[0.3.8 live Bluetooth record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-live-discovery.md)
qualifies C8FF connect, rescan, foreground disconnect and reconnect through the complete
corrected check. The first live run exposed a duplicate native client after disconnect. A
pending/active request guard and the saved auto-connect flag prevent that repeated-request
case. Out-of-range loss, cancellation and broader Bluetooth ownership remain open. This does
not extend LA66 configuration coverage.

The
[0.3.9 console refactor](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-console-refactor.md)
consolidates Bluetooth console I/O and complete-response collection. It accepts fragmented
protocol markers and the start notice in C8FF's saved response. Offline replay preserves all 57
fields at six chunk sizes. The matching APKs are installed on the SM-X110. Native Device info
checks pass with zero console sends. All 92 prior files remain present, with app-owned data
unchanged. Only the Android-namespaced IDSCount counter changes from 9 to 2. Fresh live sensor
verification remains open. This change does not extend decoded LA66 coverage.

The
[0.4.0 navigation integration](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-integrated-navigation.md)
replaces Home, Bluetooth Overview and bottom tabs with Devices, Device info, Settings, Logs and
LA66. Devices opens first and owns foreground discovery. The four Bluetooth pages share one
connection. Logs refreshes on entry and closes a pending delete dialog when hidden. Language
selection recreates the Bluetooth host. LA66 keeps its shared reader and busy guards. Live
sensor ownership during language changes and launcher re-entry remains open. This change does
not extend configuration coverage.

The
[0.4.1 settings update](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-app-settings.md)
adds App settings for language choices and app version. The former Settings page is Sensor
console. Its actions now read Restart sensor and Show AT commands or Show sensor controls. The
view switch sends no commands and works while disconnected. Restart still requires the existing
connection and confirmation. Language changes retain the existing saved preference and
disconnect Bluetooth. Live sensor lifecycle qualification remains open.

The
[0.4.2 console log update](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-console-log.md)
gives live output its own visible local controls. Format, pause, save and clear work without
Bluetooth. Portrait stacks the form and log. Landscape puts them side by side. Pause drops new
responses as before, with a correct Resume action and a visible notice. Saved output keeps the
decoded packet order and existing private storage path. Version 0.4.3 gives the structured
command form its own owner.

The
[0.4.3 command form record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-18-command-form.md)
covers command ownership, disconnected preparation, input validation and dialog cleanup. The
installed build passes native checks and retains app-owned private data. Physical sensor and
configuration coverage limits remain. Commit and push directly to the project forks without
merge requests or pull requests.

The
[0.4.4 read feedback record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-19-read-feedback.md)
covers Bluetooth Device info progress, deadline and failure feedback. It clears prior fields
when a new attempt starts and retires local callbacks on retry. Wire response correlation and
full configuration coverage remain unqualified. The LA66 reader is unchanged.

See the
[Settings and scan feedback record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-19-scan-feedback.md)
for the rightmost Settings tab and timed discovery progress in Dragino Tools 0.4.5.

See the
[saved-log browsing record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-19-saved-logs.md)
for filename search, date/size labels and the in-app preview in Dragino Tools 0.4.6.

See the
[Settings documentation links record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/ihv-android-tools/docs/validation/2026-10-19-settings-links.md)
for the app guide, firmware guide and Dragino wiki links in Dragino Tools 0.4.7. These links
open in the device's default browser.

## DLOS8N and LA66 repeater work

The
[gateway qualification guide](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/la66-repeater.md)
separates the public USB serial relay from the current generic image's SPI relay indicators.
See the
[inspection record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-la66-repeater.md)
and
[gateway open work](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/TODO.md).
The
[forwarder tracker](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/TODO.md)
owns source parsing and encoder follow-ups. No gateway/adapter pairing is hardware-qualified
yet.

The
[live EC25 checkpoint](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-ec25-detection.md)
confirms modem enumeration and driver binding. It also records the installed gateway release,
USB device paths and three file hashes. Cellular service and LA66 relay operation remain open.

The
[LA66 P2P installation](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66/-/blob/ihv-planning/docs/ihv/2026-10-20-p2p-install.md)
records the vendor image, private full-flash backup, application readback and unchanged
bootloader. P2P v1.2.4 now runs on the adapter. Restore OTA DONGLE v1.1 for sensor capture.
Gateway USB relay qualification remains open.

The
[USB relay artifact record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-usb-relay-artifacts.md)
identifies a pinned precompiled vendor candidate and companion libraries. Its static
dependencies resolve against the reference system libraries. The
[configuration reference](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/la66-usb-relay-configuration.md)
covers both gateway roles and the shared radio channel. Source mapping and runtime behavior
remain unverified. The artifact record also compares alternatives with an unchanged upstream
gateway. Dragino's simple raw repeater supports fixed radio settings and uplinks only.

The
[deployment preparation](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-repeater-deployment-prep.md)
records verified local recovery and candidate bundles, the live channel and managed-service
handoff requirements. Kona is the selected upstream receiver. Its SSH endpoint is now recorded
in [the Kona guide](kona/README.md). Relay compatibility remains open. Keep current DLOS8N
gateway service running until a maintenance window or separate test gateway is available.

The [local repeater guide](dragino-gateway/REPEATER.md) now owns IHV deployment requirements.
It records the instruction to keep Kona unchanged, the DLOS8N service constraint, the channel
mismatch and unqualified integration options. The [Kona guide](kona/README.md) records verified
SSH identity and read-only software/configuration findings. Raw private captures stay local.
