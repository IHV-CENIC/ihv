# Dragino gateway investigation

Collected 2026-09-18 for the DLOS8N solar-powered LoRa relay investigation.

See [solar power calculations](SOLAR-POWER-CALCULATIONS.md) for the photographed 20 W / 88.8 Wh
kit, LA66 relay estimates, and battery/solar calculations.

## Contents

- `research/`: hardware/firmware findings, follow-up component notes, source and download
  manifests.
- `photos/originals/`: copies of the 12 board HEIC originals and solar-kit HEIC. Originals in
  Photos were left intact.
- `photos/board-jpeg/`: twelve numbered JPEG previews and reference images;
  `photos/photo-index.json` maps numbers to original filenames.
- `photos/uart-header.png`: supplied close-up showing GND, RXD, TXD, 3V3.
- `documents/`: datasheets, schematics, pinout extracts, and comparison documents.
- `fcc/`: available FCC report. The report concerns the original DLOS8, not proof of DLOS8N/NR
  hardware equivalence.
- `reference-pages/`: downloaded HTML snapshots; linked images/assets are not necessarily
  embedded. The download manifest retains original URLs and retrieval failures.
- `source/openwrt_lede-18.06/`: full clone of Dragino's firmware repository.
- `source/dragino_fwd_src/`: full clone of the separate forwarder/relay implementation.
- `source/dragino-packages/`: full clone of Dragino's package repository; its default branch is
  not asserted to be the firmware's selected feed branch.

The nested repositories are ignored by the parent repository and retain their own Git history
and GitHub origins. See `research/repository-manifest.json` for exact checked-out revisions.
Dependencies/toolchains have not been fetched, and no firmware has been built or flashed.

## macOS checkout limitation

The firmware repository tracks both `.config.FULL` and `.config.full`. This volume is
case-insensitive, so both cannot coexist correctly in the checkout. Both committed blobs are
preserved under `research/firmware-config-collision/`. Use a case-sensitive filesystem/Linux
environment before building; do not treat the current checkout as build-ready.

## Missing original attachments

The two saved FCC HTML files and their asset directories, and `LA66_USB-30.jpg`, were no longer
at the user-supplied Downloads paths when this collection was created. See
`research/file-provenance.json`. Source links and prior observations are retained; fresh
downloads are not represented as recovered originals.

The research note was copied from `sensors/chirpstack/` rather than moved because the original
has both staged and unstaged changes. Its existing Git state was preserved.
