# IHV plan: Dragino gateway package feed

## Source baseline

This development copy preserves the vendor baseline on `master`. IHV planning starts on
`ihv-planning`. Preserve upstream attribution and record source commits for future changes.

Upstream: [vendor repository](https://github.com/dragino/dragino-packages)

GitLab project:
[IHV development copy](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-packages)

Imported baseline commit: `491112f54ae6f3526dedfbc5400c43e18888388a`.

## First bounded slice

1. Identify the feed branch selected by the gateway build profile.
2. Match package versions and patches to the installed gateway release.
3. Build one selected package with the matching SDK.
4. Verify package contents and service defaults without installing them on the gateway.
5. Record compatibility with the image-builder and forwarder repositories.

The feed has multiple branches. Its default branch alone does not define the packages used by a
gateway image. Preserve all imported branches and tags for comparison.

## Later improvements

Add focused package checks and reproducible builds. Review service lifecycle, network recovery,
diagnostic logs, and upgrade behavior before changing package defaults.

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
- [Dragino gateway packet forwarder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder)
- [Desktop Dragino Sensor Manager](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager)
