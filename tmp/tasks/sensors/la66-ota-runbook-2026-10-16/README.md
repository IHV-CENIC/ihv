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
