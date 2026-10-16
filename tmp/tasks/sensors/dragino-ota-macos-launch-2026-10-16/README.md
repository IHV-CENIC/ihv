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

The repair moved the vendor runtime into Resources and corrected its relative library link.
A shell launcher uses Application Support for working files. The vendor executable bytes
remain unchanged. A local ad-hoc signature seals the bundle.

The [installation record](evidence/installation.json) records the hash and paths. The
[signature check](evidence/installed-signature.txt) passes deep, strict validation.

## Current limit

macOS displays this warning:

```text
Apple could not verify “OTA_Update” is free of malware that may harm your Mac or compromise your privacy.
```

The local signature does not provide Apple notarization. Gatekeeper remains enabled.
Quarantine has not been removed. Approval for this application is pending. The computer-use
tool requires confirmation before the security override.

The open command returned success. The updater window has not been verified. No serial
session, sensor command, or firmware transfer was started. After approved launch, verify
the main window, the LA66 port list, and the bundle signature again.

See [the general firmware guide](../../../../sensors/FIRMWARE.md) for sensor update steps.
