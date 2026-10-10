"""Prepare the current sensor notebook and writable checkpoints in a persistent home."""

from datetime import datetime, timezone
from pathlib import Path
import os
import shutil
import sys
import tempfile

RELEASE_NOTEBOOK = "sensor-data-export.ipynb"


def _checkpoints_writable(checkpoints: Path) -> bool:
    """Check directory traversal and each existing checkpoint's access."""

    def raise_error(error: OSError) -> None:
        raise error

    try:
        for directory, _, files in os.walk(checkpoints, onerror=raise_error):
            if not os.access(directory, os.R_OK | os.W_OK | os.X_OK):
                return False
            if any(not os.access(Path(directory) / name, os.R_OK | os.W_OK) for name in files):
                return False
    except PermissionError:
        return False
    return True


def prepare_home(source: Path, home: Path) -> Path:
    """Refresh the notebook and retain originals when checkpoint access needs repair."""
    checkpoints = home / ".ipynb_checkpoints"
    if checkpoints.is_dir() and not _checkpoints_writable(checkpoints):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = home / f".ipynb_checkpoints.backup-{stamp}"
        with tempfile.TemporaryDirectory(
            prefix=".checkpoint-repair-", dir=home
        ) as repair_directory:
            replacement = Path(repair_directory) / "checkpoints"
            inaccessible = []

            def copy_readable(src: str, dst: str) -> str:
                if not os.access(src, os.R_OK):
                    inaccessible.append(src)
                    return dst
                return shutil.copyfile(src, dst)

            def skip_unreadable(directory: str, names: list[str]) -> list[str]:
                skipped = [
                    name
                    for name in names
                    if (Path(directory) / name).is_dir()
                    and not os.access(Path(directory) / name, os.R_OK | os.X_OK)
                ]
                inaccessible.extend(str(Path(directory) / name) for name in skipped)
                return skipped

            if os.access(checkpoints, os.R_OK | os.X_OK):
                shutil.copytree(
                    checkpoints,
                    replacement,
                    copy_function=copy_readable,
                    ignore=skip_unreadable,
                )
            else:
                inaccessible.append(str(checkpoints))
                replacement.mkdir()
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
            if inaccessible:
                print(
                    f"Checkpoint repair retained inaccessible originals in {backup}.",
                    file=sys.stderr,
                )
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


def seed_analysis_notebook(source: Path, home: Path) -> Path:
    """Install the analysis notebook once without replacing saved user edits."""
    destination = home / "sensor-data-analysis.ipynb"
    if destination.exists():
        return destination
    with tempfile.NamedTemporaryFile(
        dir=home, prefix=".sensor-analysis-", delete=False
    ) as tmp:
        staged = Path(tmp.name)
        try:
            with source.open("rb") as incoming:
                shutil.copyfileobj(incoming, tmp)
            tmp.flush()
            try:
                os.link(staged, destination)
            except FileExistsError:
                pass
        finally:
            staged.unlink(missing_ok=True)
    return destination


if __name__ == "__main__":
    prepare_home(
        Path("/opt/ihv/notebooks/sensor-notebooks/influx-sensor-export.ipynb"), Path.home()
    )
    seed_analysis_notebook(
        Path("/opt/ihv/notebooks/sensor-notebooks/sensor-data-analysis.ipynb"), Path.home()
    )
