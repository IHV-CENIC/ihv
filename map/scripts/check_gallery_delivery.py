"""Capture bounded, body-free diagnostics for public capture-gallery delivery."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
ENDPOINTS = {
    "page": "https://map-ihv-cenic.nrp-nautilus.io/sources/",
    "script": "https://map-ihv-cenic.nrp-nautilus.io/sources/gallery.js",
    "manifest-proxy": "https://map-ihv-cenic.nrp-nautilus.io/sources/data/manifest.json",
    "manifest-origin": "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/SOURCES/manifest.json",
}
_MAX_BYTES = 4 * 1024 * 1024


def probe(url: str, *, manifest: bool) -> dict[str, Any]:
    """Read one size-limited response without returning its body, values or error text."""
    started = time.monotonic()
    result: dict[str, Any] = {}
    try:
        request = Request(url, headers={"User-Agent": "ihv-gallery-diagnostic/1"})
        try:
            response = urlopen(request, timeout=4)
        except HTTPError as error:
            response = error
        with response:
            result["status"] = response.status
            result["content_type"] = response.headers.get_content_type()
            body = response.read(_MAX_BYTES + 1)
        result.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
        if len(body) > _MAX_BYTES:
            result["error"] = "response-too-large"
        elif manifest:
            result["valid_manifest"] = False
            try:
                data = json.loads(body)
                if isinstance(data, dict) and isinstance(data.get("sets"), list):
                    result["valid_manifest"] = True
                    result["set_count"] = len(data["sets"])
            except (ValueError, UnicodeError):
                pass
    except Exception as error:
        result["error"] = type(error).__name__
    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return result


def collect() -> dict[str, Any]:
    """Bound each worker's entire lifetime and retain independent endpoint results."""
    started = time.monotonic()
    results: list[dict[str, Any]] = []
    for name in ENDPOINTS:
        attempt = time.monotonic()
        result: dict[str, Any]
        try:
            worker = subprocess.run(
                [sys.executable, "-m", "map.scripts.check_gallery_delivery", "--worker", name],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=6,
                check=False,
            )
            if worker.returncode:
                result = {"error": "worker-failure"}
            else:
                result = json.loads(worker.stdout)
                if not isinstance(result, dict):
                    raise ValueError("Invalid worker result")
        except subprocess.TimeoutExpired:
            result = {"error": "deadline"}
        except (ValueError, OSError):
            result = {"error": "worker-failure"}
        result["endpoint"] = name
        result["wall_seconds"] = round(time.monotonic() - attempt, 3)
        results.append(result)
    return {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "healthy": all(
            result.get("status") == 200
            and "error" not in result
            and result.get("valid_manifest", True)
            for result in results
        ),
        "probes": results,
    }


def main() -> int:
    """Print safe JSON evidence and fail when a selected endpoint is unhealthy."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=ENDPOINTS)
    args = parser.parse_args()
    if args.worker:
        print(
            json.dumps(
                probe(ENDPOINTS[args.worker], manifest=args.worker.startswith("manifest"))
            )
        )
        return 0
    result = collect()
    print(json.dumps(result, indent=2))
    return int(not result["healthy"])


if __name__ == "__main__":
    raise SystemExit(main())
