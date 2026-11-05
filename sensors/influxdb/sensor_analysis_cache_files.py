"""Store cache identities and atomic JSON tables without changing frame metadata."""

from pathlib import Path
from typing import cast
from uuid import uuid4
import hashlib
import inspect
import io
import json

import pandas as pd


def _key(value: object) -> str:
    """Hash sorted JSON inputs for a stable cache directory name."""
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _stat(path: Path) -> dict:
    """Read resolved path and filesystem metadata used to detect changed inputs."""
    stat = path.stat()
    return {
        "path": str(path.resolve()),
        "bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "ctime_ns": stat.st_ctime_ns,
        "inode": stat.st_ino,
    }


def _json(path: Path, value: object) -> None:
    """Replace JSON through a unique sibling file, propagating write failures."""
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def _function_version(*functions) -> str:
    """Bind a stage version to the exact source of its implementation functions."""
    return _key([inspect.getsource(function) for function in functions])


def _frame_write(frame: pd.DataFrame, path: Path) -> None:
    """Store a table with nanosecond values, index units and its column name."""
    _json(
        path,
        {
            "table": json.loads(
                frame.to_json(orient="table", date_unit="ns", double_precision=15)
            ),
            "index_unit": frame.index.unit
            if isinstance(frame.index, pd.DatetimeIndex)
            else None,
            "columns_name": frame.columns.name,
        },
    )


def _frame_read(path: Path) -> pd.DataFrame:
    """Restore a saved table, its datetime index units and its column name."""
    saved = json.loads(path.read_text())
    frame = pd.read_json(io.StringIO(json.dumps(saved["table"])), orient="table")
    if saved["index_unit"] is not None:
        frame.index = cast(pd.DatetimeIndex, frame.index).as_unit(saved["index_unit"])
    frame.columns.name = saved["columns_name"]
    return frame
