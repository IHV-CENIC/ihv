"""Deploy the PurpleAir API collector's source, Secret, and bounded CronJob."""

from __future__ import annotations

import argparse
from pathlib import Path
import stat

from dashboard import kubectl_transport
from scripts.json_helpers import emit_json_report


NAMESPACE = "ihv-cenic"
CONFIG_MAP_NAME = "ihv-purpleair-sync"
SECRET_NAME = "ihv-purpleair-sync"
PACKAGE_DIR = Path(__file__).parent
SCRIPTS_DIR = PACKAGE_DIR.parents[1] / "scripts"
HTTP_TRANSPORT_PATH = PACKAGE_DIR.parent / "http_transport.py"
INFLUXDB_DIR = PACKAGE_DIR.parent / "influxdb"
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
    "http_transport.py": HTTP_TRANSPORT_PATH,
    "json_helpers.py": SCRIPTS_DIR / "json_helpers.py",
    "numeric_values.py": SCRIPTS_DIR / "numeric_values.py",
    "scripts_init.py": SCRIPTS_DIR / "__init__.py",
    "time_helpers.py": SCRIPTS_DIR / "time_helpers.py",
    "purpleair_init.py": PACKAGE_DIR / "__init__.py",
    "source.py": PACKAGE_DIR / "source.py",
    "api_telemetry.py": PACKAGE_DIR / "api_telemetry.py",
    "telemetry_values.py": PACKAGE_DIR / "telemetry_values.py",
    "influxdb_sink.py": PACKAGE_DIR / "influxdb_sink.py",
    "influxdb_line_protocol.py": INFLUXDB_DIR / "line_protocol.py",
    "influxdb_write_transport.py": INFLUXDB_DIR / "write_transport.py",
    "sync.py": PACKAGE_DIR / "sync.py",
    "thingsboard_transport.py": THINGSBOARD_DIR / "thingsboard_transport.py",
    "thingsboard_device_telemetry.py": (THINGSBOARD_DIR / "thingsboard_device_telemetry.py"),
    "thingsboard_telemetry_batches.py": (THINGSBOARD_DIR / "thingsboard_telemetry_batches.py"),
}


def _environment_names(path: Path) -> set[str]:
    """Validate a private collector environment and return its assignment names.

    Args:
        path: Private dotenv file staged as the collector Secret.

    Returns:
        Assignment names present in the file.

    Raises:
        ValueError: If the file is absent, over-permissive, or missing a required assignment.
    """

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
    """Apply the exact source ConfigMap, runtime Secret, and CronJob.

    Args:
        env_file: Mode-protected dotenv file used to render the Kubernetes Secret.

    Raises:
        ValueError: If ``env_file`` fails the collector environment contract.
        subprocess.CalledProcessError: If any kubectl operation fails.
    """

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
    config_map = kubectl_transport.run(config_map_args)
    kubectl_transport.apply_rendered_manifest(config_map)

    secret = kubectl_transport.run(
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
    kubectl_transport.apply_rendered_manifest(secret)
    kubectl_transport.run(["apply", "-f", str(CRONJOB_MANIFEST_PATH)])


def main() -> int:
    """Preview or apply the PurpleAir collector deployment.

    Returns:
        Process exit status; zero after a successful preview or deployment.

    Raises:
        ValueError: If an applied environment file fails validation.
        subprocess.CalledProcessError: If an applied kubectl operation fails.
    """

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
    emit_json_report(report, sort_keys=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
