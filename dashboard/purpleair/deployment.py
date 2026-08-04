"""Deploy the PurpleAir API collector's source, Secret, and bounded CronJob."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import stat
import subprocess


NAMESPACE = "ihv-cenic"
CONFIG_MAP_NAME = "ihv-purpleair-sync"
SECRET_NAME = "ihv-purpleair-sync"
PACKAGE_DIR = Path(__file__).parent
THINGSBOARD_DIR = PACKAGE_DIR.parent / "thingsboard"
CRONJOB_MANIFEST_PATH = PACKAGE_DIR / "k8s" / "purpleair-sync.yaml"
REQUIRED_ENVIRONMENT = {
    "PURPLEAIR_API_KEY",
    "PURPLEAIR_SENSOR_INDEX",
    "THINGSBOARD_URL",
    "THINGSBOARD_DEVICE_TOKEN",
    "INFLUXDB_URL",
    "INFLUXDB_ORG",
    "INFLUXDB_BUCKET",
    "INFLUXDB_TOKEN",
}

CONFIG_MAP_FILES = {
    "purpleair_init.py": PACKAGE_DIR / "__init__.py",
    "source.py": PACKAGE_DIR / "source.py",
    "telemetry.py": PACKAGE_DIR / "telemetry.py",
    "influxdb_sink.py": PACKAGE_DIR / "influxdb_sink.py",
    "sync.py": PACKAGE_DIR / "sync.py",
    "thingsboard_device_telemetry.py": (THINGSBOARD_DIR / "thingsboard_device_telemetry.py"),
    "thingsboard_telemetry_batches.py": (THINGSBOARD_DIR / "thingsboard_telemetry_batches.py"),
}


def _run_kubectl(args: list[str], *, input_text: str | None = None) -> str:
    """Run one captured kubectl operation and return standard output."""

    result = subprocess.run(
        ["kubectl", *args],
        check=True,
        capture_output=True,
        text=True,
        input=input_text,
    )
    return result.stdout


def _environment_names(path: Path) -> set[str]:
    """Validate a private collector environment and return its assignment names."""

    if not path.is_file():
        raise ValueError(f"PurpleAir environment file does not exist: {path}")
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ValueError("PurpleAir environment file must not be group/world accessible")
    names = {
        line.split("=", 1)[0]
        for line in path.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#") and "=" in line
    }
    missing = REQUIRED_ENVIRONMENT - names
    if missing:
        raise ValueError(f"PurpleAir environment is missing: {', '.join(sorted(missing))}")
    return names


def deploy(env_file: Path) -> None:
    """Apply the exact source ConfigMap, runtime Secret, and CronJob."""

    _environment_names(env_file)
    config_map_args = [
        "-n",
        NAMESPACE,
        "create",
        "configmap",
        CONFIG_MAP_NAME,
    ]
    config_map_args.extend(
        f"--from-file={key}={path}" for key, path in CONFIG_MAP_FILES.items()
    )
    config_map_args.extend(["--dry-run=client", "-o", "yaml"])
    config_map = _run_kubectl(config_map_args)
    _run_kubectl(["apply", "-f", "-"], input_text=config_map)

    secret = _run_kubectl(
        [
            "-n",
            NAMESPACE,
            "create",
            "secret",
            "generic",
            SECRET_NAME,
            f"--from-env-file={env_file}",
            "--dry-run=client",
            "-o",
            "yaml",
        ]
    )
    _run_kubectl(["apply", "-f", "-"], input_text=secret)
    _run_kubectl(["apply", "-f", str(CRONJOB_MANIFEST_PATH)])


def main() -> int:
    """Preview or apply the PurpleAir collector deployment."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path("tmp/purpleair.env"))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    report = {
        "apply": args.apply,
        "namespace": NAMESPACE,
        "configMap": CONFIG_MAP_NAME,
        "secret": SECRET_NAME,
        "cronJob": "ihv-purpleair-sync",
        "environmentFile": str(args.env_file),
    }
    if args.apply:
        deploy(args.env_file)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
