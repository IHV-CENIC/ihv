"""Export the public measurement catalog into a hashed, resumable snapshot.

Run ``python -m sensors.reporting.fetch --help`` for the command interface.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import platform

import pandas as pd

from common.io.file_hashes import sha256_file
from common.io.json_helpers import load_json_object, write_json_object_atomically
from sensors.influxdb.public_client import load_public_readings
from sensors.influxdb.public_pages import DEFAULT_URL, measurement_catalog
from sensors.reporting.data import interval_windows


def main() -> None:
    """Fetch explicit bounds and publish a manifest only after every field completes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="Inclusive timestamp with timezone.")
    parser.add_argument("--stop", required=True, help="Exclusive timestamp with timezone.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--measurements", nargs="+", default=["all"])
    parser.add_argument("--base-url", default=DEFAULT_URL)
    parser.add_argument("--workers", type=int, choices=[1, 2, 3], default=3)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    windows = list(interval_windows(args.start, args.stop))
    catalog = measurement_catalog(args.base_url)
    measurements = catalog if args.measurements == ["all"] else args.measurements
    if not set(measurements) <= set(catalog) or len(measurements) != len(set(measurements)):
        parser.error("Select distinct names from the public measurement catalog.")
    config = dict(
        start=args.start,
        stop=args.stop,
        base_url=args.base_url,
        measurements=measurements,
        include_metadata=True,
        include_quality=True,
    )
    destination = args.output
    destination.mkdir(parents=True, exist_ok=True)
    manifest_path = destination / "manifest.json"
    manifest: dict = dict(
        config=config,
        complete=False,
        files={},
        started_at=datetime.now(timezone.utc).isoformat(),
        python=platform.python_version(),
        pandas=pd.__version__,
    )
    if manifest_path.exists():
        old = load_json_object(manifest_path)
        if not args.resume or old["config"] != config:
            parser.error("Output already exists. Resume only with the same configuration.")
        manifest = old
        manifest["complete"] = False
    write_json_object_atomically(manifest_path, manifest, sort_keys=False)

    def fetch(measurement: str) -> tuple[str, dict]:
        target = destination / f"{measurement}.csv.gz"
        receipt = manifest["files"].get(measurement)
        if receipt and target.is_file() and sha256_file(target) == receipt["sha256"]:
            return measurement, receipt
        # public_pages retries each transient failure, so a failure here is final.
        frames = [
            load_public_readings(
                (measurement,),
                start=start.isoformat(),
                stop=stop.isoformat(),
                base_url=args.base_url,
                include_metadata=True,
                include_quality=True,
            )
            for start, stop in windows
        ]
        frame = pd.concat(frames, ignore_index=True)
        if frame.duplicated(["time", "sensor", "measurement"]).any():
            raise ValueError(f"Duplicate source identities: {measurement}")
        temporary = target.with_suffix(".part")
        frame.to_csv(temporary, index=False, compression="gzip")
        temporary.replace(target)
        return measurement, dict(
            path=target.name,
            rows=len(frame),
            sha256=sha256_file(target),
            completed_at=datetime.now(timezone.utc).isoformat(),
        )

    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(fetch, m): m for m in measurements}
        for future in as_completed(futures):
            try:
                measurement, receipt = future.result()
                manifest["files"][measurement] = receipt
                print(f"{measurement}: {receipt['rows']} rows", flush=True)
            except Exception as exc:
                failures.append(dict(measurement=futures[future], error=str(exc)))
                print(f"FAILED {futures[future]}: {exc}", flush=True)
            write_json_object_atomically(manifest_path, manifest, sort_keys=False)
    manifest.update(
        complete=not failures,
        failures=failures,
        completed_at=datetime.now(timezone.utc).isoformat(),
    )
    write_json_object_atomically(manifest_path, manifest, sort_keys=False)
    if failures:
        raise SystemExit("Snapshot incomplete. Inspect manifest and resume the same command.")


if __name__ == "__main__":
    main()
