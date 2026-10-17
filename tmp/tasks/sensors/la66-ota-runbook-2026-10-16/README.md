# LA66 OTA firmware procedure - 2026-10-16

Created the maintained [firmware procedure](../../../../sensors/FIRMWARE.md). It covers version
checks, local utilities, adapter preparation, sensor updates, verification, and recovery. The
fleet guide and changelog link to it.

## Sources and inspection

The guide cites the official Dragino OTA, UART, LA66, model, and command manuals. It also uses
the supplied utility DOCX and cached packages. The
[package manifest](evidence/reference-inspection.json) records paths, sizes, hashes, UI modes,
and executable architectures. The
[extracted vendor instructions](evidence/vendor-utility-instructions.txt) preserve the local
DOCX text.

The cached Mac v1.1 archive contains an Intel x86-64 application. The cached Windows v1.5
archive contains an x86-64 PE executable. Both UI definitions expose OTA and UART firmware
screens. Both frequency files include US915. The two local v1.1 dongle images have identical
bytes. The reference folders remain unchanged and ignored by Git.

## Validation and limits

The draft passes the strict prose threshold at 0.63 findings per 100 words. All four owned
Markdown files pass formatting, Markdown, and prose checks. All 17 local links resolve. Both
shell examples pass syntax checks without execution. All eight inspected reference artifacts
retain their original hashes.

No vendor executable, serial session, live downlink, or firmware transfer was started. Mac
execution, Windows VM access, and end-to-end flashing remain unqualified. The guide requires an
explicitly identified application-only sensor image before OTA updating. The generic public
US915 filenames do not establish that layout. The existing history timestamp and `0x31`
restrictions remain in force.

## General-guide revision

The maintained guide now links to `GIS/IHV Sensors.csv` and its `Firmware version` column. It
uses reusable selection, transfer, and verification steps. The
[dated audit](../dragino-firmware-audit-2026-10-16/README.md) retains candidate devices and the
suggested update sequence. Package inspection results and hashes remain in this task record and
its evidence.

Earlier host enumeration identified a Silicon Labs CP2102 at `/dev/cu.usbserial-0001`. That
observation does not fix the port name for later sessions. The maintained guide requires fresh
discovery instead.

## Configuration backup revision

The guide now includes a read-only ChirpStack export and Android BLE console instructions. The
console steps capture identity, version, and `AT+CFG`, then export the response log. The backup
checklist covers radio, reporting, and every configured SDI-12 probe slot.

The documented server-export block ran against SDI-12-LS-US915-1. Its private snapshot contains
registration, profile and decoder, root keys, activation, and queue state. The snapshot uses
mode `600` inside a directory with mode `700`. No sensor configuration read or firmware update
was performed. The full sensor backup remains pending.

Static inspection found a configuration-memory read inside the Mac v1.1 update routine. The
routine subsequently erases and rewrites configuration. It cannot serve as a read-only backup
command. The [inspection record](evidence/configuration-readback-inspection.json) records its
memory range, block count, source hash, and limits. Model coverage remains unverified. No radio
command or reset was sent.

Scoped formatting, Markdown, local file links, shell syntax, embedded Python syntax, and strict
prose checks pass. The prose score is 1.32 findings per 100 words. The documented server export
completed through read-only API calls. The repository lint gate is recorded separately in
`/tmp/ihv-firmware-backup-make-lint.log`.
