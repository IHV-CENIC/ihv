"""Report legacy ThingsBoard HTTP origins in nrp-thingsboard."""

import sys
from pathlib import Path

# Preserve filename invocation without requiring PYTHONPATH.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from security.diagnostics.transport_hardening.origin_inventory import report_origin_inventory

report_origin_inventory("nrp-thingsboard")
