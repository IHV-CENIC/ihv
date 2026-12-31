"""Fail a test at once when it looks up or connects to a host outside this machine.

A test that reaches a real service passes or fails with that service, and in CI a request to
a host that does not answer waits for its full timeout. On December 30, three rerun tests sent
a HEAD request to public S3, waited 30 s, and failed the CI test job. The guard refuses each
name lookup and each TCP or UDP connection to another host. Loopback addresses,
``localhost``, and Unix sockets stay open, so a test can still run a local server.

A refusal raises ``ExternalNetworkError``. It is not an ``OSError``, so the usual handlers of
a network failure do not hide it. A test that catches it anyway still fails after its call.
Subprocesses such as ``kubectl`` or ``git`` are outside the guard.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
import ipaddress
import socket
from typing import Any

import pytest


class ExternalNetworkError(RuntimeError):
    """A test tried to reach a host outside this machine."""


_LOCAL_NAMES = frozenset({"", "localhost", "localhost.localdomain", "ip6-localhost"})
_IP_FAMILIES = (socket.AF_INET, socket.AF_INET6)
_REFUSED: list[str] = []
_ORIGINALS: dict[str, Callable[..., Any]] = {}


def is_local_host(host: object) -> bool:
    """Return whether a host name or address stays on this machine.

    Args:
        host: A name or address as ``getaddrinfo`` or ``connect`` takes it, or None.

    Returns:
        True for None, the ``localhost`` names, and loopback or unspecified addresses.
    """
    if host is None:
        return True
    text = (host.decode() if isinstance(host, bytes) else str(host)).strip("[]").lower()
    if text in _LOCAL_NAMES or text.endswith(".localhost"):
        return True
    try:
        address = ipaddress.ip_address(text.split("%")[0])
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified


def _refuse(target: str) -> ExternalNetworkError:
    """Record one refused target and return the error that names it."""
    _REFUSED.append(target)
    return ExternalNetworkError(
        f"a test must not reach {target}: replace the call with a test double"
    )


def _getaddrinfo(host: object, *args: object, **kwargs: object) -> Any:
    """Look up only local names."""
    if not is_local_host(host):
        raise _refuse(str(host))
    return _ORIGINALS["getaddrinfo"](host, *args, **kwargs)


def _check_address(sock: socket.socket, address: Any) -> None:
    """Refuse an IP connection to another host."""
    if sock.family in _IP_FAMILIES and not is_local_host(address[0]):
        raise _refuse(f"{address[0]}:{address[1]}")


def _connect(sock: socket.socket, address: Any) -> None:
    """Connect only to this machine."""
    _check_address(sock, address)
    _ORIGINALS["connect"](sock, address)


def _connect_ex(sock: socket.socket, address: Any) -> int:
    """Connect only to this machine, and return the error number as ``connect_ex`` does."""
    _check_address(sock, address)
    return _ORIGINALS["connect_ex"](sock, address)


def pytest_configure(config: pytest.Config) -> None:
    """Install the guard in this test process."""
    _ORIGINALS.update(
        getaddrinfo=socket.getaddrinfo,
        connect=socket.socket.connect,
        connect_ex=socket.socket.connect_ex,
    )
    socket.getaddrinfo = _getaddrinfo
    socket.socket.connect = _connect  # type: ignore[method-assign]
    socket.socket.connect_ex = _connect_ex  # type: ignore[method-assign]


def pytest_unconfigure(config: pytest.Config) -> None:
    """Remove the guard."""
    if _ORIGINALS:
        socket.getaddrinfo = _ORIGINALS["getaddrinfo"]
        socket.socket.connect = _ORIGINALS["connect"]  # type: ignore[method-assign]
        socket.socket.connect_ex = _ORIGINALS["connect_ex"]  # type: ignore[method-assign]
        _ORIGINALS.clear()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Iterator[None]:
    """Fail a test that caught a refusal and went on."""
    _REFUSED.clear()
    result = yield
    if _REFUSED:
        raise ExternalNetworkError(
            f"the test tried to reach {', '.join(sorted(set(_REFUSED)))}"
        )
    return result
