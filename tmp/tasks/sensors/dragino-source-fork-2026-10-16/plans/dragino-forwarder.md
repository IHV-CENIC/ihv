# IHV plan: Dragino gateway packet forwarder

## Source baseline

This development copy preserves the vendor baseline on `main`. IHV planning starts on
`ihv-planning`. Preserve upstream attribution and record source commits for future changes.

Upstream: [vendor repository](https://github.com/dragino/dragino_fwd_src)

GitLab project:
[IHV development copy](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder)

Imported baseline commit: `f3145cb8a29d400a40801c84de01c6eaa809c3e1`.

## First bounded slice

1. Match the deployed forwarder version with an upstream commit and build configuration.
2. Record the concentrator model, HAL, regional plan, and gateway service settings.
3. Establish a baseline build with the matching gateway SDK.
4. Trace packet forwarding and optional LA66 serial-radio relay behavior.
5. Define offline packet and serial fixtures before changing runtime behavior.

The upstream README lists DLOS8N support. Optional relay code requires an attached serial LoRa
radio. That capability does not prove that the deployed gateway image includes it or that the
hardware is ready for relay operation.

## Later improvements

Improve serial reconnects, bounded retries, diagnostics, and packet accounting. Test duplicate
handling and uplink/downlink behavior before proposing changes. Keep relay changes separate
from the sensor-backup implementation.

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
- [Desktop Dragino Sensor Manager](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager)
