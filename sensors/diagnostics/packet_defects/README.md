# Packet defect diagnostics

These scripts preserve the Atmos frame recovery and packet defect investigation. They use fixed
devices and evidence paths under `tmp/task-packet-defects/`.

`recover-atmos.py` owns replay preflight, delivery, and bounded readback attempts.
`verify-atmos.py` reads the recovery report and checks the stored values again. Both use
`telemetry_comparison.mismatched_telemetry_keys` for exact timestamp matching and comparison
against the normalizer output.

Expected numbers accept stored numeric strings with relative and absolute tolerances of `1e-9`.
Expected booleans and other values use exact string comparison. Any matching row at the
original timestamp satisfies a key. Missing or mismatched keys retain the expected-key order.
Extra keys do not affect the result.
