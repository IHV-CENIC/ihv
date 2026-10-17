# IHV plan: LA66 module firmware

## Source baseline

This development copy preserves the vendor baseline on `main`. IHV planning starts on
`ihv-planning`. Preserve upstream attribution and record source commits for future changes.

Upstream: [vendor repository](https://github.com/dragino/LA66)

GitLab project: [IHV development copy](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66)

Imported baseline commit: `6a1c46cb84b8b2b94a8f0688cea4713afa4fe1c7`.

## First bounded slice

1. Record the toolchain and establish a baseline build from the imported commit.
2. Identify which source produces the adapter application and which produces the OTA dongle.
3. Compare the source with the official dongle and bootloader release artifacts.
4. Document the serial commands and private OTA packet formats that the host uses.
5. Define compatibility checks for adapter revision, application, and bootloader.

Do not assume this tree contains the shipped OTA dongle or sensor bootloader source. Verify
that relationship before proposing firmware changes. Keep bootloader recovery separate from
normal application updates.

## Later improvements

Add protocol documentation and repeatable build artifacts first. Consider improved serial
errors, status reporting, and host compatibility after the baseline is established.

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

- [Android LA66 and BLE application](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app)
- [Dragino gateway image builder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06)
- [Dragino gateway package feed](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-packages)
- [Dragino gateway packet forwarder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder)
- [Desktop Dragino Sensor Manager](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager)
