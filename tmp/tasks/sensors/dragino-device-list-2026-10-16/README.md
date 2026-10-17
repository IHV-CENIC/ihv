# Dragino desktop device list - 2026-10-16

Added the [generator](../../../../sensors/generate_dragino_device_list.py) and
[tests](../../../../tests/test_generate_dragino_device_list.py). The
[firmware guide](../../../../sensors/FIRMWARE.md#generate-a-desktop-device-list) includes
usage.

The generator reads the GIS inventory. It selects the supported project Dragino families,
merges probe rows by DevEUI, and writes one row per transmitter. It rejects invalid or
conflicting identities and preserves existing output files. Credential fields stay empty. The
operator enters the shipped OTA password after selecting a device.

## Import proof

The generated local file contains 14 transmitters. The actual vendor v1.1 import function
loaded all 14 identities with blank passwords. The check used file-dialog and widget stubs. It
loaded no serial objects or transfer code. The
[proof record](evidence/vendor-import-proof.json) contains the source and output hashes.

The importer reads seven comma-terminated fields and skips the header. It takes the DevEUI from
field two and the password suffix from field seven. This check applies to the rebuilt Mac v1.1
utility. Other desktop versions need a separate import check.

## Validation

All 14 generator and inventory tests pass with warnings treated as errors. Scoped Ruff, Mypy,
Markdown, and prose checks pass. The actual generator produced the ignored local output.

The repository lint gate is pending. Its formatting check has reported an unrelated task file.
The full aggregate command also formats unrelated files, so it was not run against this shared
dirty workspace. No firmware transfer or live configuration change was made.
