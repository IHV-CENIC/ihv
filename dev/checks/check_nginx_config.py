"""Validate the maintained map frontend Nginx server fragment."""

from __future__ import annotations

from functools import partial
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from common.io.subprocess_helpers import require_binary, run_text_command
from dev.tools.path_validation import (
    run_path_validation_command as _run_path_validation_command,
)

_UPSTREAM_HOST = re.compile(r"(https?://)[a-z][a-z0-9.-]*(?=[:/])")
_UPSTREAM_SERVER = re.compile(r"^(\s*server\s+)[a-z][a-z0-9.-]*(?=:[0-9]+;)", re.M)
# Nginx creates its temporary directories during ``nginx -t``. Debian builds them under
# /var/lib/nginx, which a non-root check cannot write, so each one moves under the prefix.
_TEMP_PATHS = "".join(
    f"{name}_temp_path {name}_temp;\n"
    for name in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi")
)


def testable_nginx_config(server_fragment: str, *, pid_path: Path) -> str:
    """Wrap a server fragment and replace upstream hostnames for offline validation.

    Nginx resolves each host in a ``proxy_pass`` URL and in an ``upstream`` block ``server``
    line when it loads the configuration. Cluster Service names do not resolve on a
    workstation, so both become ``127.0.0.1``. The temporary directories resolve under the
    ``nginx -p`` prefix.

    Args:
        server_fragment: Checkout-owned ``server`` configuration body.
        pid_path: Writable path for Nginx's syntax-check process.

    Returns:
        Standalone Nginx configuration suitable for ``nginx -t``.
    """

    local_fragment = _UPSTREAM_HOST.sub(r"\g<1>127.0.0.1", server_fragment)
    local_fragment = _UPSTREAM_SERVER.sub(r"\g<1>127.0.0.1", local_fragment)
    return f"pid {pid_path};\nevents {{}}\nhttp {{\n{_TEMP_PATHS}{local_fragment}\n}}\n"


def testable_nginx_options(config_path: Path) -> list[str]:
    """Return the Nginx options that load a ``testable_nginx_config`` file from its folder.

    Nginx logs to stderr instead of its compiled log path. The config's folder is the prefix,
    so the temporary directories of ``testable_nginx_config`` stay in that folder.

    Args:
        config_path: Configuration file that ``testable_nginx_config`` wrote.

    Returns:
        The ``-e``, ``-c``, and ``-p`` options for ``nginx``.
    """
    return ["-e", "stderr", "-c", str(config_path), "-p", f"{config_path.parent}/"]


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
            [nginx, "-t", *testable_nginx_options(config_path)],
        )
        if result.returncode:
            diagnostic = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"Nginx rejected {path}: {diagnostic}")


main = partial(
    _run_path_validation_command,
    description=__doc__,
    validator=validate_nginx_config,
)


if __name__ == "__main__":
    raise SystemExit(main())
