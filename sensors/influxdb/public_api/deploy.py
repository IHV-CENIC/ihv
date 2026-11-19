"""Validate and apply the pinned public API image and its Kubernetes objects."""

from pathlib import Path
import subprocess

MANIFEST = Path(__file__).with_name("deployment.yaml")


def main() -> None:
    """Run server validation before applying the maintained manifest."""
    payload = MANIFEST.read_bytes()
    for options in (["--dry-run=server"], []):
        subprocess.run(["kubectl", "apply", *options, "-f", "-"], input=payload, check=True)


if __name__ == "__main__":
    main()
