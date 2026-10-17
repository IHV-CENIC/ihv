# IHV plan: Android LA66 and BLE application

## Source baseline

This development copy preserves the vendor baseline on `main`. IHV planning starts on
`ihv-planning`. Preserve upstream attribution and record source commits for future changes.

Upstream: [vendor repository](https://github.com/dragino/LA66_Mobile_App)

GitLab project:
[IHV development copy](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app)

Imported baseline commit: `9588ef7c331ccf7b9e3839e80613938aed01b846`.

## First bounded slice

1. Record Gradle, Java, Android SDK, USB-library, and BLE-library requirements.
2. Build the imported application before changing its behavior.
3. Trace the existing BLE `AT+CFG` request and response-log path.
4. Add a private export that preserves complete responses and device identity.
5. Compare exported settings with the sensor manual and a complete console dump.

The public source contains BLE configuration and USB LoRaWAN operations. The inspected Java
sources contain no OTA upgrade routine. Treat LA66 OTA support as a separate feature whose
protocol must be verified.

## Later improvements

Separate transport, protocol, and screens. Improve permission handling, disconnect recovery,
credential storage, inventory selection, and log export. Keep read-only backup separate from
configuration writes and firmware transfer.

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
- [Dragino gateway image builder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06)
- [Dragino gateway package feed](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-packages)
- [Dragino gateway packet forwarder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder)
- [Desktop Dragino Sensor Manager](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager)
