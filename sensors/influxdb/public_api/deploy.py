"""Validate and apply the pinned public API image and its Kubernetes objects."""

from pathlib import Path
import sys

from common.io import kubectl

MANIFEST = Path(__file__).with_name("deployment.yaml")


def main() -> int:
    """Run server validation, then apply the same manifest text, and print each report.

    Returns:
        Zero after both applies, or one after kubectl fails. A failure writes all of the
        kubectl error text to standard error.
    """
    manifest = MANIFEST.read_text(encoding="utf-8")
    try:
        for options in (["--dry-run=server"], []):
            print(kubectl.run("apply", *options, "-f", "-", input_text=manifest), end="")
    except kubectl.KubectlError as error:
        sys.stderr.write(error.stderr or f"{error}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
