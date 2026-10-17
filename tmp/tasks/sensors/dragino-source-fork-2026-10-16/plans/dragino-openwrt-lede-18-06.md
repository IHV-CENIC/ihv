# IHV plan: Dragino gateway image builder

## Source baseline

This development copy preserves the vendor baseline on `master`. IHV planning starts on
`ihv-planning`. Preserve upstream attribution and record source commits for future changes.

Upstream: [vendor repository](https://github.com/dragino/openwrt_lede-18.06)

GitLab project:
[IHV development copy](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06)

Imported baseline commit: `d66a51c8ecd916f3cd76bc5ab4f3445314ea4f03`.

## First bounded slice

1. Match the gateway board revision, installed release, and selected build profile.
2. Record the compiler, kernel, package feeds, patches, and source revisions.
3. Establish a baseline build in a Linux environment with a case-sensitive filesystem.
4. Verify the image layout and recovery procedure for the exact board.
5. Compare built package versions with the installed gateway before proposing changes.

The IHV gateway board is marked DLOS8N-v2.0.0. Source availability does not prove that an image
matches that board or its installed release. The tree contains both `.config.FULL` and
`.config.full`. A case-insensitive checkout can lose one of those files.

The feed configuration uses Dragino packages as a separate repository. Determine which feed
branch each build profile selects before changing it.

## Later improvements

Pin feeds and toolchains. Add build provenance and repeatable image generation. Then evaluate
watchdog behavior, power-loss recovery, network recovery, and maintenance diagnostics. Qualify
all changes on spare hardware before proposing installation.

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
- [Dragino gateway package feed](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-packages)
- [Dragino gateway packet forwarder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder)
- [Desktop Dragino Sensor Manager](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager)
