"""Validate the maintained map frontend Nginx server fragment."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from typing import Sequence

from ihv.subprocess_helpers import require_binary, run_text_command

_UPSTREAM_HOST = re.compile(r"(?<=http://)[a-z][a-z0-9-]*(?=:\d+)")


def testable_nginx_config(server_fragment: str, *, pid_path: Path) -> str:
    """Wrap a server fragment and replace cluster-only upstream hostnames.

    Args:
        server_fragment: Checkout-owned ``server`` configuration body.
        pid_path: Writable path for Nginx's syntax-check process.

    Returns:
        Standalone Nginx configuration suitable for ``nginx -t``.
    """

    local_fragment = _UPSTREAM_HOST.sub("127.0.0.1", server_fragment)
    return f"pid {pid_path};\nevents {{}}\nhttp {{\n{local_fragment}\n}}\n"


def validate_nginx_config(path: Path) -> None:
    """Run the installed Nginx parser against one server fragment.

    Args:
        path: Server-fragment path to validate.

    Raises:
        FileNotFoundError: If Nginx is unavailable or the source file cannot be read.
        RuntimeError: If Nginx rejects the configuration.
    """

    nginx = require_binary("nginx")
    with TemporaryDirectory(prefix="ihv-nginx-check-") as temporary_dir:
        temporary_path = Path(temporary_dir)
        config_path = temporary_path / "nginx.conf"
        config_path.write_text(
            testable_nginx_config(
                path.read_text(encoding="utf-8"),
                pid_path=temporary_path / "nginx.pid",
            ),
            encoding="utf-8",
        )
        result = run_text_command(
            [nginx, "-t", "-c", str(config_path), "-p", f"{temporary_path}/"],
        )
        if result.returncode:
            diagnostic = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"Nginx rejected {path}: {diagnostic}")


def main(argv: Sequence[str] | None = None) -> int:
    """Validate the supplied server fragment.

    Args:
        argv: Optional argument vector for tests and embedded callers.

    Returns:
        Zero after Nginx accepts the configuration.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    validate_nginx_config(args.path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
