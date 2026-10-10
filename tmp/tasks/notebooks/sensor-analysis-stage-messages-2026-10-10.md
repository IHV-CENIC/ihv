# Analysis cell status messages

Status: complete. The user's current large-data run continues.

The analysis kernel was busy when the user reported that cell 8 had no output. Cell 6 was still
hashing the 11,855,031,765-byte source CSV. Its open file descriptor was at 11,349,786,624
bytes, or 95.7 percent, when checked. Cells 8 and 10 showed queued execution prompts. Later
checks confirmed that cell 6 completed with execution count 4 while cell 8 remained active and
the kernel remained busy.

Cell 8 inventories the full CSV and writes a filtered Parquet copy. This requires two full
scans. Its existing tables appear only after the read function returns. A `[*]` prompt can
represent an active or queued cell.

Added start and completion messages around source hashing and the inventory read in the
notebook generator and generated notebook. The inventory completion message reports scanned and
selected row counts. Updated both code cells in the user's open JupyterLab notebook through its
editors and saved them. This preserves the selected CSV and existing kernel. Submitted cell
code remains unchanged for the current run. Messages apply to future runs. No source CSV was
changed and no cell was submitted again.

Validation: 25 analysis and generation tests passed, including complete fixture runs. Ruff
format passed. The saved Hub code compiles and includes the messages. The selected CSV remains
`20261010T205636229309Z/sensor-data.csv`. The last status check showed a busy kernel, a
completed configuration cell, and an inventory cell with no results yet.

Screenshot:
`tmp/tasks/notebooks/sensor-analysis-stage-messages-2026-10-10/notebook-status.jpg`. The
deployed immutable image template remains unchanged. The saved Hub notebook and local producer
contain the messages. No restart or deployment was required.
