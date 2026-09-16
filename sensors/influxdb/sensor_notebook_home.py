"""Prepare the current sensor notebook and writable checkpoints in a persistent home."""

from datetime import datetime, timezone
from pathlib import Path
import os
import shutil
import tempfile

RELEASE_NOTEBOOK = "sensor-data-export.ipynb"


def prepare_home(source: Path, home: Path) -> Path:
    """Refresh the current notebook and repair unwritable checkpoint directories."""
    checkpoints = home / ".ipynb_checkpoints"
    if checkpoints.is_dir() and not os.access(checkpoints, os.W_OK):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = home / f".ipynb_checkpoints.backup-{stamp}"
        with tempfile.TemporaryDirectory(prefix=".checkpoint-repair-", dir=home) as tmp:
            replacement = Path(tmp) / "checkpoints"
            shutil.copytree(checkpoints, replacement, copy_function=shutil.copyfile)
            for directory, _, files in os.walk(replacement):
                Path(directory).chmod(0o755)
                for name in files:
                    (Path(directory) / name).chmod(0o644)
            checkpoints.rename(backup)
            try:
                replacement.rename(checkpoints)
            except BaseException:
                backup.rename(checkpoints)
                raise
    destination = home / RELEASE_NOTEBOOK
    # Publish a complete current notebook atomically on every launch.
    with tempfile.NamedTemporaryFile(
        dir=home, prefix=".sensor-notebook-", delete=False
    ) as tmp:
        staged = Path(tmp.name)
        try:
            with source.open("rb") as incoming:
                shutil.copyfileobj(incoming, tmp)
            tmp.flush()
            os.replace(staged, destination)
        finally:
            staged.unlink(missing_ok=True)
    return destination


if __name__ == "__main__":
    prepare_home(
        Path("/opt/ihv/notebooks/sensor-notebooks/influx-sensor-export.ipynb"), Path.home()
    )
