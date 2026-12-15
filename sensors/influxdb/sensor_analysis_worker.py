"""Coordinate detached sensor preparation through one source lock and job receipts."""

from dataclasses import asdict
from pathlib import Path
from uuid import uuid4
import argparse
import fcntl
import json
import os
import subprocess
import sys
import time

from sensors.influxdb import sensor_csv_analysis as analysis
from sensors.influxdb.sensor_analysis_cache_files import _json


def prepare_background(cache, selection, minimum_daily_hours, hash_source):
    """Join or start preparation and read the completed generation under its lock.

    Closing the caller leaves the detached worker and its source lock active.
    A different selection waits for the current generation, then starts its own.
    """
    request = {
        "source": str(cache.source),
        "root": str(cache.root),
        "selection": asdict(selection),
        "minimum_daily_hours": minimum_daily_hours,
        "hash_source": hash_source,
    }
    request = json.loads(json.dumps(request))
    lock_path = cache.directory / "prepare.lock"
    state_path = cache.directory / "worker.json"
    while True:
        cache._unchanged()
        lock = lock_path.open("a+")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.close()
            state = json.loads(state_path.read_text()) if state_path.exists() else None
            process = None
        else:
            job_dir = cache.directory / "jobs" / uuid4().hex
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
            cache.progress(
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
                    cache.progress(text.rstrip())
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
                result = json.loads(result_path.read_text()) if result_path.is_file() else None
            finally:
                probe.close()
            if finished:
                break
            if time.monotonic() - last_update >= 15:
                cache.progress(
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
            raise RuntimeError(f"Preparation stopped. Rerun cell 8 to resume. Log: {log_path}")
        if result["status"] != "complete":
            raise RuntimeError(f"Preparation failed: {result['error']}. Log: {log_path}")
        cache._unchanged()
        return result.get("source_hash")


def main():
    """Run one preparation request while retaining the inherited source lock."""
    from sensors.influxdb.sensor_csv_analysis_cache import AnalysisCache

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
