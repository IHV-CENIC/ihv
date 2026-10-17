# IHV plan: Desktop Dragino Sensor Manager

## Source baseline

This development copy preserves the vendor baseline on `main`. IHV planning starts on
`ihv-planning`. Preserve upstream attribution and record source commits for future changes.

Upstream: vendor archive: Dragino Sensor Manager Utility - v1.2.rar

GitLab project:
[IHV development copy](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager)

Imported baseline commit: `f3fbe46e7b88482cb47e4418f994ec2e39cd4a68`.

## First bounded slice

1. Record a source build using PyQt5, pyserial, and func_timeout.
2. Extract a small protocol module from the configuration-update implementation.
3. Implement a backup path that cannot call erase, flash, or configuration-write operations.
4. Validate packet identity, length, checksum, address bounds, and bounded retries.
5. Compare one sensor read with its BLE `AT+CFG` dump before claiming full coverage.

The original `ThreadSerial2.get_application_config` reads sensor memory through the LA66. The
stock `run` method reads 11 blocks of 128 bytes from `0x0803F000`, then modifies and writes
configuration. Its fixed range and maps need verification for SDI-12 and SE01 firmware. Never
use the stock update routine as a backup operation.

The installed repaired Mac application uses vendor v1.1 code. This repository starts from
original v1.2 source supplied in a vendor archive. Compare versions before reusing packaging or
claiming identical behavior. These are original source files.

## Later improvements

Add repeatable Mac packaging with private writable data directories. Separate protocol and
transport from Qt screens. Replace executable configuration parsing with a validated data
format. Improve inventory import, private backup export, credential handling, firmware-image
checks, and transfer diagnostics. Keep backup and update actions distinct.

## Validation and operating limits

Record baseline build commands and results before implementation. Use focused offline tests for
protocol and export behavior. Keep device credentials and configuration dumps outside Git.

Sensor backup qualification requires physical access to one device. ChirpStack registration
alone is not a full internal configuration dump. Verify every required setting before a
firmware upgrade. Save raw read responses and report incomplete coverage explicitly.

This planning branch changes no runtime code. No sensor reset, configuration write, firmware
flash, or gateway deployment has been performed. Builds and hardware behavior remain
unqualified unless a later evidence record proves them.

## Related IHV repositories

- [LA66 module firmware](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66)
- [Android LA66 and BLE application](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app)
- [Dragino gateway image builder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06)
- [Dragino gateway package feed](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-packages)
- [Dragino gateway packet forwarder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder)

## Original source provenance

Vendor archive SHA-256: `e607a556cf5a3171d610bf40e07a4af03f85a63f2fe39e755fd6819c81f53f07`.

Initial vendor-source commit: `f3fbe46e7b88482cb47e4418f994ec2e39cd4a68`.

The initial commit contains the original Python file, Qt UI, two configuration maps, and OTA
frequency file. `VENDOR_SOURCE.json` records their hashes on this branch. Runtime libraries and
platform executables remain external artifacts.
