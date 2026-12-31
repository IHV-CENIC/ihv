"""Check that the network guard keeps tests on this machine, through real pytest runs."""

from pathlib import Path

import pytest

from dev.checks.pytest_network_guard import is_local_host

pytest_plugins = ["pytester"]
ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    ("host", "local"),
    [
        (None, True),
        ("", True),
        ("localhost", True),
        (b"localhost", True),
        ("api.localhost", True),
        ("127.0.0.1", True),
        ("127.8.0.1", True),
        ("::1", True),
        ("[::1]", True),
        ("0.0.0.0", True),
        ("s3-west.nrp-nautilus.io", False),
        ("169.254.169.254", False),
        ("10.0.0.1", False),
        ("fe80::1%lo0", False),
    ],
)
def test_only_loopback_names_and_addresses_are_local(host: object, local: bool) -> None:
    """The cloud metadata address and a private network address are not local."""
    assert is_local_host(host) is local


def test_the_guard_fails_each_test_that_reaches_another_host(pytester, monkeypatch) -> None:
    """A local server and a Unix socket pass. A lookup fails, also when the test catches it."""
    pytester.makeini("[pytest]\n")
    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    pytester.makepyfile(
        test_network="""
import socket
import socketserver
import threading
import urllib.request


def test_a_local_server():
    with socketserver.TCPServer(("127.0.0.1", 0), socketserver.BaseRequestHandler) as server:
        thread = threading.Thread(target=server.handle_request)
        thread.start()
        socket.create_connection(server.server_address, timeout=5).close()
        thread.join(5)


def test_a_unix_socket_pair():
    left, right = socket.socketpair()
    left.sendall(b"x")
    assert right.recv(1) == b"x"
    left.close()
    right.close()


def test_a_public_url():
    urllib.request.urlopen("https://s3-west.nrp-nautilus.io/", timeout=5)


def test_a_caught_connection():
    probe = socket.socket()
    try:
        probe.connect(("192.0.2.1", 80))
    except Exception:
        pass
    finally:
        probe.close()
"""
    )
    result = pytester.runpytest_subprocess(
        "-p", "dev.checks.pytest_network_guard", "-q", "-W", "error", timeout=60
    )
    result.assert_outcomes(passed=2, failed=2)
    result.stdout.fnmatch_lines(
        [
            "*must not reach s3-west.nrp-nautilus.io*",
            "*the test tried to reach 192.0.2.1:80*",
        ]
    )
