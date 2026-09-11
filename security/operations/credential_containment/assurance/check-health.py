"""Run containment assurance and preserve this diagnostic's health report destination."""

from pathlib import Path
import sys

# Preserve filename invocation when the repository is absent from the import path.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from security.operations.credential_containment.health_assurance import run_health_assurance

run_health_assurance("assurance/health.json")
