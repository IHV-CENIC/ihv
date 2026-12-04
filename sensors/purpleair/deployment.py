"""Deploy the PurpleAir API collector's Secret, Deployment, monitoring, and restart CronJob."""

from __future__ import annotations

import argparse
from pathlib import Path
import stat

from sensors.transport import kubectl_transport
from common.io.json_helpers import emit_json_report


NAMESPACE = "ihv-cenic"
SECRET_NAME = "ihv-purpleair-sync"
PACKAGE_DIR = Path(__file__).parent
MANIFEST_PATH = PACKAGE_DIR / "k8s" / "purpleair-sync.yaml"
RESTART_MANIFEST_PATH = PACKAGE_DIR / "k8s" / "purpleair-sync-restart.yaml"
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
    """Apply the runtime Secret, the Deployment with its monitoring, and the restart CronJob.

    Args:
        env_file: Mode-protected dotenv file used to render the Kubernetes Secret.

    Raises:
        ValueError: If ``env_file`` fails the collector environment contract.
        subprocess.CalledProcessError: If any kubectl operation fails.
    """

    _environment_names(env_file)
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
    kubectl_transport.apply_rendered_manifest(MANIFEST_PATH.read_text())
    kubectl_transport.apply_rendered_manifest(RESTART_MANIFEST_PATH.read_text())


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
        "secret": SECRET_NAME,
        "deployment": "ihv-purpleair-sync",
        "restartCronJob": "ihv-purpleair-sync-restart",
        "environmentFile": str(args.env_file),
    }
    if args.apply:
        deploy(args.env_file)
    emit_json_report(report, sort_keys=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
