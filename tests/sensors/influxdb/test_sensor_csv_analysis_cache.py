"""Protect resumable sensor preparation, cache reuse, and worker lifetime."""

from pathlib import Path
import fcntl
import json
import os
import subprocess
import sys
import time

import pandas as pd
import polars as pl
import pytest

from sensors.influxdb.notebook_generation import sensor_csv_analysis_notebook as documents
from sensors.influxdb import sensor_csv_analysis as analysis
from sensors.influxdb import sensor_csv_decoding as decoding
from sensors.influxdb import sensor_csv_analysis_cache as cache_module
from sensors.influxdb import sensor_analysis_worker as worker_module
from sensors.influxdb.sensor_csv_analysis_cache import AnalysisCache
from tests.support.sensor_csv_analysis_test_support import sensor_csv as sensor_csv


def test_notebook_restores_disk_cache_in_a_fresh_namespace(sensor_csv, tmp_path, monkeypatch):
    """Restore completed preparation after a kernel restart without reading the CSV again."""
    monkeypatch.setenv("IHV_SENSOR_CSV", str(sensor_csv))
    monkeypatch.setenv("IHV_SENSOR_ANALYSIS_OUTPUT", str(tmp_path / "out"))
    codes = [
        "".join(c["source"])
        for c in documents.render_analysis_notebook()["cells"]
        if c["cell_type"] == "code"
    ]
    first = {}
    for code in codes[:3]:
        exec(code, first)
    first["BACKGROUND_PREPROCESS"] = False
    first["display"] = lambda *_: None
    exec(codes[3], first)
    working = first["dataset"].receipt["working_file"]

    def fail_csv(*args, **kwargs):
        """Reject any CSV rescan after completed preparation has been restored."""
        raise AssertionError("A completed cache must not scan the CSV again")

    monkeypatch.setattr(pl, "scan_csv", fail_csv)
    second = {}  # Models a restarted kernel, including a different chart run directory.
    for code in codes[:3]:
        exec(code, second)
    second["BACKGROUND_PREPROCESS"] = False
    second["display"] = lambda *_: None
    for code in codes[3:6]:
        exec(code, second)
    assert second["dataset"].receipt["working_file"] == working
    assert second["run_dir"] != first["run_dir"]
    assert second["source_hash"] is None  # No mandatory full-file hashing pass.


def test_daily_cache_resume_matches_unpartitioned_decode(sensor_csv, tmp_path, monkeypatch):
    """Keep complete exact keys even when duplicate rows are far apart in CSV order."""
    from polars.testing import assert_frame_equal

    frame = pd.read_csv(sensor_csv, dtype=str, keep_default_na=False)
    next_day = frame.copy()
    next_day["timestamp"] = (
        pd.to_datetime(next_day.timestamp, utc=True) + pd.Timedelta(days=1)
    ).astype(str)
    pd.concat([frame, next_day], ignore_index=True).to_csv(sensor_csv, index=False)
    original = sensor_csv.read_bytes()
    selection = analysis.CsvSelection()
    cache = AnalysisCache(sensor_csv, tmp_path / "cache", progress=lambda _: None)
    dataset = cache.read(selection)
    reference = decoding.decode_observations(dataset.raw).collect(engine="streaming")
    decode = decoding.decode_observations
    calls = []

    def interrupted(raw):
        """Stop on the second day after retaining the first completed decode receipt."""
        calls.append(raw.select(pl.col("time").min()).collect().item())
        if len(calls) == 2:
            raise RuntimeError("interrupted after the first complete day")
        return decode(raw)

    monkeypatch.setattr(decoding, "decode_observations", interrupted)
    with pytest.raises(RuntimeError, match="interrupted"):
        cache.decode(dataset)
    first_day = list(cache.directory.glob("decode-*/*/complete.json"))
    assert len(first_day) == 1
    first_receipt = first_day[0].read_bytes()

    def resumed(raw):
        """Decode only the unfinished day when preparation resumes."""
        day = raw.select(pl.col("time").min()).collect().item()
        assert day == calls[1]  # The completed first day must not be decoded again.
        return decode(raw)

    monkeypatch.setattr(decoding, "decode_observations", resumed)
    new_cache = AnalysisCache(sensor_csv, tmp_path / "cache", progress=lambda _: None)
    observations, paths = new_cache.decode(new_cache.read(selection))
    assert len(paths) == 2
    assert first_day[0].read_bytes() == first_receipt
    assert_frame_equal(observations.collect(), reference, check_row_order=False)
    expected = analysis.aggregate_channels(reference.lazy(), selection, minimum_daily_hours=1)
    actual = new_cache.aggregate(observations, paths, selection, minimum_daily_hours=1)
    for a, b in zip(actual, expected):
        pd.testing.assert_frame_equal(a, b, check_freq=False)
    assert sensor_csv.read_bytes() == original


def test_disk_cache_hits_skip_expensive_work_and_changes_invalidate(
    sensor_csv, tmp_path, monkeypatch
):
    """Reuse complete stages and reject stale source or artifact identities."""
    cache = AnalysisCache(sensor_csv, tmp_path / "cache", progress=lambda _: None)
    selection = analysis.CsvSelection()
    dataset = cache.read(selection)
    observations, paths = cache.decode(dataset)
    tables = cache.aggregate(observations, paths, selection)

    def forbidden(*args, **kwargs):
        """Reject recomputation of a stage whose receipt remains valid."""
        raise AssertionError("Completed stages must be restored without recomputation")

    with monkeypatch.context() as patch:
        patch.setattr(pl, "scan_csv", forbidden)
        patch.setattr(decoding, "decode_observations", forbidden)
        patch.setattr(analysis, "to_pandas", forbidden)
        restarted = AnalysisCache(sensor_csv, tmp_path / "cache", progress=lambda _: None)
        restored = restarted.read(selection)
        obs, restored_paths = restarted.decode(restored)
        for a, b in zip(restarted.aggregate(obs, restored_paths, selection), tables):
            pd.testing.assert_frame_equal(a, b, check_freq=False)
        # Different filters still select from native Parquet; no CSV read is needed.
        narrowed = restarted.read(analysis.CsvSelection(blocks=("B North",)))
        assert narrowed.receipt["rows_selected"] == 1
        assert narrowed.receipt["working_file"] != restored.receipt["working_file"]
    old_path = Path(dataset.receipt["working_file"])
    Path(dataset.receipt["working_file"]).touch()
    rebuilt = cache.read(selection)
    assert Path(rebuilt.receipt["working_file"]) != old_path and old_path.exists()
    old_directory = cache.directory
    sensor_csv.touch()
    with pytest.raises(RuntimeError, match="Source CSV changed"):
        cache.read(selection)
    assert AnalysisCache(sensor_csv, tmp_path / "cache").directory != old_directory


def test_cache_unfinished_conversion_is_not_reused_and_hash_is_optional(
    sensor_csv, tmp_path, monkeypatch
):
    """Reject partial conversion artifacts and reuse an explicitly requested source hash."""
    cache = AnalysisCache(sensor_csv, tmp_path / "cache", progress=lambda _: None)
    selection = analysis.CsvSelection()
    sink = pl.LazyFrame.sink_parquet

    def incomplete(self, path, **kwargs):
        """Write an artifact and fail before its completion receipt is recorded."""
        sink(self, path, **kwargs)
        raise RuntimeError("lost completion before receipt")

    with monkeypatch.context() as patch:
        patch.setattr(pl.LazyFrame, "sink_parquet", incomplete)
        with pytest.raises(RuntimeError, match="lost completion"):
            cache.read(selection)
    unfinished = list(cache.directory.rglob("native.parquet"))
    assert len(unfinished) == 1 and not list(cache.directory.rglob("complete.json"))
    dataset = cache.read(selection)
    assert Path(dataset.receipt["native_file"]) != unfinished[0]
    assert unfinished[0].exists()
    expected_hash = analysis.sha256_file(sensor_csv)
    assert cache.source_hash() == expected_hash

    def forbid_hash(*args):
        """Reject a repeated source hash read after its receipt is saved."""
        raise AssertionError("Source checksum should be restored from its receipt")

    monkeypatch.setattr(cache_module, "sha256_file", forbid_hash)
    assert AnalysisCache(sensor_csv, tmp_path / "cache").source_hash() == expected_hash


def test_preparation_worker_survives_its_notebook_process(sensor_csv, tmp_path):
    """Terminate the waiting caller, then observe the real detached worker finish."""
    root = tmp_path / "cache"
    reservation = tmp_path / "reservation"
    allow_spawn = tmp_path / "allow_spawn"
    started = tmp_path / "started"
    release = tmp_path / "release"
    gate = tmp_path / "gated_worker.py"
    gate.write_text(
        "import os, sys, time\n"
        "from pathlib import Path\n"
        f"Path({str(started)!r}).touch()\n"
        f"while not Path({str(release)!r}).exists(): time.sleep(0.01)\n"
        "os.execv(sys.executable, [sys.executable, *sys.argv[1:]])\n"
    )
    script = tmp_path / "waiting_notebook.py"
    script.write_text(
        "from pathlib import Path\n"
        "import sys, time\n"
        "from sensors.influxdb import sensor_analysis_worker as module\n"
        "from sensors.influxdb.sensor_csv_analysis_cache import AnalysisCache\n"
        "from sensors.influxdb.sensor_csv_analysis import CsvSelection\n"
        "real_popen = module.subprocess.Popen\n"
        "def gated_popen(argv, **kwargs):\n"
        f"    Path({str(reservation)!r}).touch()\n"
        f"    while not Path({str(allow_spawn)!r}).exists(): time.sleep(0.01)\n"
        f"    return real_popen([sys.executable, {str(gate)!r}, *argv[1:]], **kwargs)\n"
        "module.subprocess.Popen = gated_popen\n"
        f"cache = AnalysisCache(Path({str(sensor_csv)!r}), Path({str(root)!r}))\n"
        "cache.prepare(CsvSelection())\n"
    )
    with (tmp_path / "caller.log").open("w") as log:
        caller = subprocess.Popen(
            [sys.executable, str(script)],
            stdout=log,
            stderr=log,
            env={**os.environ, "PYTHONPATH": str(Path.cwd())},
        )

        def wait_for(path):
            # This checks process handoff, not a computation latency SLA. Each
            # interpreter-start or completion phase gets its own bounded wait.
            """Wait for the requested worker evidence within the fixed test deadline."""
            deadline = time.monotonic() + 60
            while not path.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert path.exists(), log.name

        try:
            wait_for(reservation)
            states = list(root.glob("*/worker.json"))
            assert len(states) == 1
            state = json.loads(states[0].read_text())
            result = Path(state["result"])
            # The reservation is published before Popen. It cannot prove launch.
            assert not started.exists()
            assert not result.exists()
            allow_spawn.touch()
            wait_for(started)
            assert caller.poll() is None
            caller.terminate()
            caller.wait(timeout=5)
            # Hold the real child until its caller is gone, then execute the
            # unchanged worker command with its original session and lock FD.
            assert not result.exists()
            release.touch()
            wait_for(result)
            assert json.loads(result.read_text())["status"] == "complete"
        finally:
            allow_spawn.touch()
            release.touch()
            if caller.poll() is None:
                caller.kill()
                caller.wait(timeout=5)
    restored = AnalysisCache(sensor_csv, root, progress=lambda _: None)
    assert restored.read(analysis.CsvSelection()).receipt["rows_scanned"] > 0


def test_reconnect_reports_current_failure_instead_of_previous_success(
    sensor_csv, tmp_path, monkeypatch
):
    """A caller joining during publication must consume the completed generation."""
    cache = AnalysisCache(sensor_csv, tmp_path / "cache", progress=lambda _: None)
    selection = analysis.CsvSelection()
    request = {
        "source": str(cache.source),
        "root": str(cache.root),
        "selection": cache_module.asdict(selection),
        "minimum_daily_hours": 18,
        "hash_source": False,
    }
    request = json.loads(json.dumps(request))
    states = []
    for name, result in (
        ("previous", {"status": "complete", "source_hash": "old success"}),
        ("current", {"status": "failed", "error": "current worker failed"}),
    ):
        log = cache.directory / (name + ".log")
        log.write_text(name + "\n")
        output = cache.directory / (name + ".json")
        output.write_text(json.dumps(result))
        states.append({"request": request, "log": str(log), "result": str(output)})
    state_path = cache.directory / "worker.json"
    state_path.write_text(json.dumps(states[0]))
    attempts = 0

    def publication_race(file, operation):
        """Model a worker lock acquired before the current generation is published."""
        nonlocal attempts
        assert operation == fcntl.LOCK_EX | fcntl.LOCK_NB
        attempts += 1
        if attempts == 1:
            raise BlockingIOError("New worker holds the lock but has not published yet")
        state_path.write_text(json.dumps(states[1]))

    monkeypatch.setattr(worker_module.fcntl, "flock", publication_race)
    with pytest.raises(RuntimeError, match="current worker failed"):
        cache.prepare(selection)
    assert attempts == 2


def test_daily_partition_writes_are_bounded_and_preserve_cross_batch_keys(
    sensor_csv, tmp_path, monkeypatch
):
    """Bound partition writes while preserving exact keys across separate input batches."""
    from polars.testing import assert_frame_equal

    cache = AnalysisCache(sensor_csv, tmp_path / "cache", progress=lambda _: None)
    data = cache.read(analysis.CsvSelection())
    expected = (
        decoding.decode_observations(data.raw)
        .collect()
        .sort(["time", "device_name", "channel"])
    )
    write = pl.DataFrame.write_parquet
    heights = []

    def bounded_write(self, path, **kwargs):
        """Check every partition batch against the configured row limit."""
        heights.append(self.height)
        assert self.height <= 3, "Partition writer exceeded its memory batch limit"
        return write(self, path, **kwargs)

    monkeypatch.setattr(cache_module, "PARTITION_BATCH_ROWS", 3)
    monkeypatch.setattr(pl.DataFrame, "write_parquet", bounded_write)
    observations, _ = cache.decode(data)
    assert heights, "Partitioning must flush bounded frames instead of buffering all days"
    assert sum(heights) == data.receipt["rows_selected"]
    assert_frame_equal(
        observations.collect().sort(["time", "device_name", "channel"]), expected
    )
