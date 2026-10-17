# Dragino OTA utility launch repair - 2026-10-16

The vendor application failed signature validation:

```text
code has no resources but signature indicates they must be present
```

All 1,646 installed files matched the supplied Mac v1.1 archive. The archive also lacked the
resource seal. This copy has a vendor package fault.

## Repair and preservation

Original backup:

```text
/Applications/OTA_Update.vendor-original-20261016T201639Z.backup
```

Installed repair:

```text
/Applications/OTA_Update.app
```

The repair moved the vendor runtime into Resources and corrected its relative library link. A
shell launcher uses Application Support for working files. The vendor executable bytes remain
unchanged. A local ad-hoc signature seals the bundle.

The [installation record](evidence/installation.json) records the hash and paths. The
[signature check](evidence/installed-signature.txt) passes deep, strict validation.

## Current limit

macOS displays this warning:

```text
Apple could not verify “OTA_Update” is free of malware that may harm your Mac or compromise your privacy.
```

The user approved this application. System Settings automation failed to keep its window
available. The repair then removed only the quarantine attribute within the installed app. The
system Gatekeeper setting was unchanged. The original backup was preserved.

The updater opens as **Dragino Sensor Management Toolv 1.1** and lists
`/dev/cu.usbserial-0001`. The OTA firmware screen is available. Its region default is EU868;
select US915 before a project update. The Intel runtime started through Rosetta. Initial
startup took more than a minute while Python loaded Qt libraries.

The [launch record](evidence/launch-acceptance.json) records these checks. The
[signature check after launch](evidence/post-launch-signature.txt) still passes. The vendor
executable hash remains unchanged. Port enumeration does not prove serial communication or
dongle firmware compatibility. No serial session, sensor command, or firmware transfer was
started.

See [the general firmware guide](../../../../sensors/FIRMWARE.md) for sensor update steps.
