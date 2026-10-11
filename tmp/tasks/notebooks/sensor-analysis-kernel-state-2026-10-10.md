# Analysis notebook kernel-state recovery

The user reported `NameError: run_dir` in `Cell In[1]`. The live kernel was new and idle. Its
ID was `93b737a7-2744-491a-a4a8-a33000a4cc41`. It had none of the required variables:
`run_dir`, `dataset`, `selection`, `source_hash`, `analysis`, or `pl`. Saved output showed
earlier runs. That output does not restore Python variables.

Added setup checks to the inventory and decode cells. Added a recovery note and decode progress
messages. Updated the notebook source and generated file. Applied the checks and note in the
live editor. Preserved the CSV choice and saved output. This repair did not restart the kernel
or scan the CSV again.

To recover, select cell 10 and choose **Run > Run All Above Cells**. Wait for cell 8 to
complete. Then run cell 10.

Validation: 28 focused tests passed. Ruff passed after formatting the new print statement. The
missing-state test checks both stages in an empty namespace. Both raise `RuntimeError` with
recovery steps. The CSV and working files stayed unchanged. The saved notebook and repository
template were updated. The deployed image was not changed.
