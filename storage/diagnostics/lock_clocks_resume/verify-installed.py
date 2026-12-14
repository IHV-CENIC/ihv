"""Verify the selected installed lock with the adjacent, standard-library probe.

Keep ``lock_contract_probe.py`` beside this script when copying the diagnostic.
The file-backed probe load leaves normal installed-module resolution unchanged.
"""

from __future__ import annotations

from pathlib import Path
import runpy

from storage.scripts.locks.s3_operation_lock import (
    acquire_operation_lock,
    release_operation_lock,
)


probe = runpy.run_path(str(Path(__file__).with_name("lock_contract_probe.py")))
probe["verify_durable_claim"](acquire_operation_lock, release_operation_lock)
print("Installed durable claim: survives three days, blocks report, releases explicitly: PASS")
