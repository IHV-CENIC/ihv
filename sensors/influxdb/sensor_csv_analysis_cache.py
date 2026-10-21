"""Persist completed preparation stages and resume them outside notebook kernels.

Source identity uses path and filesystem metadata, not a full-file checksum on
each rerun. Optional SHA-256 is calculated once per identity. Unique attempt
directories and last-written receipts prevent partial results being reused.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import cast
from uuid import uuid4
import argparse
import fcntl
import hashlib
import inspect
import io
import json
import os
import subprocess
import sys
import time

import pandas as pd
import polars as pl

from . import sensor_csv_analysis as analysis
from . import sensor_csv_decoding as decoding

PARTITION_BATCH_ROWS = 100_000


def _key(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _stat(path: Path) -> dict:
    stat = path.stat()
    return {
        "path": str(path.resolve()),
        "bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "ctime_ns": stat.st_ctime_ns,
        "inode": stat.st_ino,
    }


def _json(path: Path, value: object) -> None:
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def _function_version(*functions) -> str:
    return _key([inspect.getsource(function) for function in functions])


def _frame_write(frame: pd.DataFrame, path: Path) -> None:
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
    saved = json.loads(path.read_text())
    frame = pd.read_json(io.StringIO(json.dumps(saved["table"])), orient="table")
    if saved["index_unit"] is not None:
        frame.index = cast(pd.DatetimeIndex, frame.index).as_unit(saved["index_unit"])
    frame.columns.name = saved["columns_name"]
    return frame


class AnalysisCache:
    """Cache native rows, inventory, selections, daily decoding, and summaries.

    Cache reuse validates source, settings, code versions, and artifact metadata.
    Filesystem identity does not detect edits that preserve all checked metadata.
    Caches are derived data; the original CSV is never written or replaced.
    """

    def __init__(self, source: Path, root: Path, *, progress=print):
        self.source = source.expanduser().resolve()
        self.identity = _stat(self.source)
        self.root = root.expanduser().resolve()
        if self.root == self.source or self.source in self.root.parents:
            raise ValueError("Cache directory must be separate from the source CSV.")
        self.directory = self.root / _key(self.identity)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.progress = progress

    def _unchanged(self):
        if _stat(self.source) != self.identity:
            raise RuntimeError(
                "Source CSV changed. Rerun configuration for a new cache identity."
            )

    def _stage(self, name, identity, build, *, verbose=True):
        self._unchanged()
        identity = json.loads(
            json.dumps(
                {"format": 1, "polars": pl.__version__, "inputs": identity}, sort_keys=True
            )
        )
        directory = self.directory / name / _key(identity)
        directory.mkdir(parents=True, exist_ok=True)
        complete = directory / "complete.json"
        reused = False
        try:
            receipt = json.loads(complete.read_text())
            if receipt["identity"] != identity or not isinstance(receipt["details"], dict):
                raise ValueError("Cache receipt does not match this stage.")
            files = {name: Path(item["path"]) for name, item in receipt["files"].items()}
            if not files or not all(
                directory in path.parents
                and path.is_file()
                and _stat(path) == receipt["files"][name]
                for name, path in files.items()
            ):
                raise ValueError("Cache artifacts are missing or changed.")
        except (OSError, ValueError, KeyError, TypeError):
            if verbose:
                self.progress(f"Running: {name}. Completed stages will be retained.")
            attempt = directory / uuid4().hex
            attempt.mkdir()
            files, details = build(attempt)
            self._unchanged()
            receipt = {
                "identity": identity,
                "files": {name: _stat(path) for name, path in files.items()},
                "details": details,
            }
            _json(complete, receipt)
            if verbose:
                self.progress(f"Completed: {name}.")
        else:
            reused = True
            if verbose:
                self.progress(f"Cached: {name}.")
        return files, {**receipt["details"], "cache_hit": reused}

    def source_hash(self) -> str:
        """Calculate SHA-256 only when this source identity has no completed hash."""

        def build(directory):
            path = directory / "sha256.txt"
            path.write_text(analysis.sha256_file(self.source))
            return {"hash": path}, {}

        files, _ = self._stage("source-hash", {}, build)
        return files["hash"].read_text()

    def read(self, selection: analysis.CsvSelection) -> analysis.CsvDataset:
        """Read the CSV once, then inventory and select from cached Parquet."""
        start, stop = selection.bounds()

        def native(directory):
            path = directory / "native.parquet"
            analysis.scan_sensor_csv(self.source).sink_parquet(
                path, compression="zstd", row_group_size=100_000, engine="streaming"
            )
            return {"native": path}, {}

        native_files, _ = self._stage(
            "csv-conversion",
            [_function_version(analysis.scan_sensor_csv), analysis.REQUIRED],
            native,
        )
        native_path = native_files["native"]

        def inventory(directory):
            path = directory / "inventory.json"
            _frame_write(analysis.inventory_sensor_rows(pl.scan_parquet(native_path)), path)
            return {"inventory": path}, {}

        inventory_files, _ = self._stage(
            "inventory",
            [
                _stat(native_path),
                _function_version(analysis.inventory_sensor_rows, _frame_write),
            ],
            inventory,
        )
        counts = _frame_read(inventory_files["inventory"])

        def selected(directory):
            path = directory / "selected-native.parquet"
            analysis.select_sensor_rows(pl.scan_parquet(native_path), selection).sink_parquet(
                path, compression="zstd", row_group_size=100_000, engine="streaming"
            )
            rows = pl.scan_parquet(path).select(pl.len()).collect().item()
            if not rows:
                raise ValueError("No selected observations. Check dates and filters.")
            return {"selected": path}, {"rows": rows}

        selected_files, details = self._stage(
            "selection",
            [
                _stat(native_path),
                asdict(selection),
                _function_version(analysis.select_sensor_rows),
                analysis.SOIL.pattern,
                analysis.NUMERIC,
                analysis.MATRIC_DEVICES,
                analysis.RAW,
                analysis.DIRECT,
                analysis.FLAG,
                analysis.ATMOS41_DEVICE,
            ],
            selected,
        )
        path = selected_files["selected"]
        return analysis.CsvDataset(
            pl.scan_parquet(path),
            counts,
            {
                "source": str(self.source),
                "bytes": self.identity["bytes"],
                "mtime_ns": self.identity["mtime_ns"],
                "source_stat_unchanged": True,
                "rows_scanned": int(counts.rows.sum()),
                "rows_selected": details["rows"],
                "invalid_timestamps": int(counts.invalid_timestamps.sum()),
                "start_utc": start.isoformat(),
                "stop_utc": stop.isoformat(),
                "working_file": str(path),
                "native_file": str(native_path),
                "cache_directory": str(self.directory),
                "selection": asdict(selection),
            },
        )

    def decode(self, dataset: analysis.CsvDataset) -> tuple[pl.LazyFrame, list[Path]]:
        """Checkpoint UTC days without splitting exact-time keys or fault joins."""
        self._unchanged()
        if dataset.receipt.get("cache_directory") != str(self.directory):
            raise ValueError("Dataset belongs to a different source cache. Rerun cell 8.")
        selected_path = Path(cast(str, dataset.receipt["working_file"]))

        def partition(directory):
            # A single partitioned sink can buffer all days until its writers
            # flush. Limit live frames and write closed fragments instead.
            rows, batch_count = 0, 0
            total = dataset.receipt["rows_selected"]
            for batch_count, offset in enumerate(range(0, total, PARTITION_BATCH_ROWS), 1):
                # Slice pushdown reads only the relevant Parquet row groups.
                # It also bounds scan prefetch, before Python receives a frame.
                batch = (
                    dataset.raw.slice(offset, PARTITION_BATCH_ROWS)
                    .with_columns(
                        pl.col("time").dt.strftime("%Y-%m-%d").alias("__ihv_cache_day")
                    )
                    .collect(engine="streaming")
                )
                for (day,), frame in batch.partition_by(
                    "__ihv_cache_day", as_dict=True, include_key=False
                ).items():
                    day_dir = directory / ("day=" + day)
                    day_dir.mkdir(exist_ok=True)
                    frame.write_parquet(
                        day_dir / f"{batch_count:06d}.parquet", compression="zstd"
                    )
                rows += batch.height
                if batch_count % 10 == 0 or rows == total:
                    self.progress(f"Partitioned {rows:,}/{total:,} rows in bounded batches.")
            if rows != total:
                raise RuntimeError("Partitioned row count does not match selected data.")
            paths = sorted(directory.rglob("*.parquet"))
            return {str(i): path for i, path in enumerate(paths)}, {
                "rows": rows,
                "batches": batch_count,
                "batch_rows": PARTITION_BATCH_ROWS,
            }

        native_days, _ = self._stage(
            "daily-partitions",
            [_stat(selected_path), _function_version(partition), PARTITION_BATCH_ROWS],
            partition,
        )
        days: dict[str, list[Path]] = {}
        for path in native_days.values():
            days.setdefault(path.parent.name, []).append(path)
        version = _key(
            {
                name: analysis.sha256_file(Path(analysis.__file__).with_name(name))
                for name in (
                    "sensor_csv_analysis.py",
                    "sensor_csv_decoding.py",
                    "matric_response.py",
                    "sensor_notebook_sources.py",
                )
            }
        )
        decoded, reused = [], 0
        for i, (day, paths) in enumerate(sorted(days.items()), 1):

            def build(directory, paths=paths):
                path = directory / "decoded.parquet"
                decoding.decode_observations(
                    pl.scan_parquet(paths, hive_partitioning=False)
                ).sink_parquet(path, compression="zstd", engine="streaming")
                return {"decoded": path}, {}

            files, details = self._stage(
                "decode-" + day,
                [version, [_stat(path) for path in paths]],
                build,
                verbose=False,
            )
            decoded.append(files["decoded"])
            reused += int(details["cache_hit"])
            if not details["cache_hit"]:
                self.progress(
                    f"Completed {i}/{len(days)} decode batches ({day}); saved on disk."
                )
        self.progress(
            f"Decoded {len(days)}/{len(days)} batches: "
            f"{reused} reused, {len(days) - reused} built."
        )
        return pl.scan_parquet(decoded, hive_partitioning=False), decoded

    def aggregate(self, observations, paths, selection, *, minimum_daily_hours=18):
        """Reuse hourly and daily tables when data and aggregation settings match.

        Args:
            observations: Decoded rows produced by this cache.
            paths: Decoded artifact paths whose metadata identifies the input version.
            selection: Source selection used to construct the complete hourly grid.
            minimum_daily_hours: Required observed hours per series and local day.

        Returns:
            Hourly values, daily values, daily observed hours, and series metadata.
            Completed tables are read from disk. New tables receive a completion receipt.

        Raises:
            ValueError: If the analysis owner rejects the selection or daily hours.
            RuntimeError: If the source CSV changes before a stage can be reused.
        """
        names = ("hourly", "daily", "daily_hours", "metadata")

        def build(directory):
            frames = analysis.aggregate_channels(
                observations, selection, minimum_daily_hours=minimum_daily_hours
            )
            files = {name: directory / (name + ".json") for name in names}
            for name, frame in zip(names, frames):
                _frame_write(frame, files[name])
            return files, {}

        files, _ = self._stage(
            "aggregates",
            [
                [_stat(path) for path in paths],
                asdict(selection),
                minimum_daily_hours,
                _function_version(
                    analysis.aggregate_channels, analysis._join_metadata, _frame_write
                ),
                pd.__version__,
            ],
            build,
        )
        return tuple(_frame_read(files[name]) for name in names)

    def prepare(
        self, selection, *, minimum_daily_hours=18, hash_source=False, background=True
    ):
        """Prepare in a detached process, following its persistent log until done.

        Interrupting the notebook's wait leaves preparation running. One source
        lock prevents duplicate workers. A new kernel can join the same job.
        """
        if not background:
            return self._prepare(selection, minimum_daily_hours, hash_source)
        request = {
            "source": str(self.source),
            "root": str(self.root),
            "selection": asdict(selection),
            "minimum_daily_hours": minimum_daily_hours,
            "hash_source": hash_source,
        }
        request = json.loads(json.dumps(request))
        lock_path = self.directory / "prepare.lock"
        state_path = self.directory / "worker.json"
        while True:
            self._unchanged()
            lock = lock_path.open("a+")
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lock.close()
                state = json.loads(state_path.read_text()) if state_path.exists() else None
                process = None
            else:
                job_dir = self.directory / "jobs" / uuid4().hex
                job_dir.mkdir(parents=True)
                request_path = job_dir / "request.json"
                _json(request_path, request)
                log_path = job_dir / "progress.log"
                result_path = job_dir / "result.json"
                env = dict(os.environ)
                env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2])
                env["POLARS_MAX_THREADS"] = "2"
                for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
                    env[variable] = "1"
                state = {"request": request, "log": str(log_path), "result": str(result_path)}
                try:
                    _json(state_path, state)
                    with log_path.open("w") as log:
                        process = subprocess.Popen(
                            [
                                sys.executable,
                                "-u",
                                "-m",
                                __name__,
                                "--request",
                                str(request_path),
                                "--result",
                                str(result_path),
                                "--lock-fd",
                                str(lock.fileno()),
                            ],
                            stdin=subprocess.DEVNULL,
                            stdout=log,
                            stderr=subprocess.STDOUT,
                            env=env,
                            pass_fds=(lock.fileno(),),
                            start_new_session=True,
                        )
                except OSError as error:
                    _json(result_path, {"status": "failed", "error": str(error)})
                    raise
                finally:
                    lock.close()
                self.progress(
                    "Preparation runs outside the kernel. Its cache survives a kernel restart."
                )
            if state is None:
                time.sleep(0.5)
                continue
            offset, last_update = 0, time.monotonic()
            while True:
                log_path = Path(state["log"])
                if log_path.exists():
                    with log_path.open() as log:
                        log.seek(offset)
                        text = log.read()
                        offset = log.tell()
                    if text:
                        self.progress(text.rstrip())
                        last_update = time.monotonic()
                probe = lock_path.open("a+")
                try:
                    fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    finished = False
                else:
                    finished = True
                    # A joining caller may have observed the previous job during
                    # publication. Select the completed generation while holding
                    # the lock so another worker cannot replace it underneath us.
                    state = json.loads(state_path.read_text())
                    result_path = Path(state["result"])
                    result = (
                        json.loads(result_path.read_text()) if result_path.is_file() else None
                    )
                finally:
                    probe.close()
                if finished:
                    break
                if time.monotonic() - last_update >= 15:
                    self.progress(
                        "Still preparing; completed stages are saved. See " + str(log_path)
                    )
                    last_update = time.monotonic()
                time.sleep(0.5)
            if process is not None:
                process.wait()
            if state["request"] != request:
                continue  # Another selection held the source lock; now prepare this one.
            log_path = Path(state["log"])
            if result is None:
                raise RuntimeError(
                    f"Preparation stopped. Rerun cell 8 to resume. Log: {log_path}"
                )
            if result["status"] != "complete":
                raise RuntimeError(f"Preparation failed: {result['error']}. Log: {log_path}")
            self._unchanged()
            return result.get("source_hash")

    def _prepare(self, selection, minimum_daily_hours, hash_source):
        source_hash = self.source_hash() if hash_source else None
        dataset = self.read(selection)
        observations, paths = self.decode(dataset)
        self.aggregate(observations, paths, selection, minimum_daily_hours=minimum_daily_hours)
        return source_hash


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--lock-fd", type=int, required=True)
    args = parser.parse_args()
    # The inherited descriptor holds the parent's flock for the worker lifetime.
    with os.fdopen(args.lock_fd):
        try:
            request = json.loads(args.request.read_text())
            selection = analysis.CsvSelection(**request["selection"])
            cache = AnalysisCache(Path(request["source"]), Path(request["root"]))
            source_hash = cache._prepare(
                selection, request["minimum_daily_hours"], request["hash_source"]
            )
        except Exception as error:
            _json(args.result, {"status": "failed", "error": str(error)})
            raise
        else:
            _json(args.result, {"status": "complete", "source_hash": source_hash})


if __name__ == "__main__":
    main()
