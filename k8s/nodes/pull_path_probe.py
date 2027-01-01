"""Time each step of an image pull from the node of this Pod, against our two registries.

From December 28 to 31 pulls stalled on a few nodes, from our GitLab registry and from Docker
Hub at the same rate, while other nodes pulled the same images
(``tmp/tasks/dev/pull-stalls-0101/README.md``). The kubelet reports only ``context canceled``,
so this probe repeats the steps of a pull in a Pod on the node, and times each one:

- DNS: the addresses of the registry host, and the time to resolve them.
- TCP and TLS: the time to connect to the first address and to finish the handshake.
- Registry: the anonymous token, and the manifest of a pinned image (``TARGETS``).
- Blob: the redirect host of the largest layer, its own DNS, TCP, and TLS times, and the bytes
  of each second of the download. A download stalls when no byte comes for
  ``STALL_SECONDS``, like the 5-minute timeout of containerd, but shorter.

It also reads the MTU of each interface of the Pod. It prints one JSON document and exits 1
when a step failed or a download stalled. It uses only the standard library, so it runs in the
failure runtime image. The challenge parser follows ``dev.tools.dependency_audit``, which the
image does not have. ``k8s/config/README.md`` gives the command that runs it on a node.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import sys
import time
from typing import Any
from urllib.parse import urlencode, urlsplit

STALL_SECONDS = 15.0
MAX_SECONDS = 60.0
MAX_BYTES = 64_000_000
TIMEOUT_SECONDS = 10.0
ACCEPT = ", ".join(
    (
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    )
)
_CHALLENGE_PARAMETER = re.compile(r'(\w+)="([^"]*)"')


@dataclass(frozen=True)
class Target:
    """One registry, and a pinned image there whose largest layer the probe downloads."""

    name: str
    host: str
    repository: str
    reference: str


# The failure runtime and its base image: each node pulls both for our checks.
TARGETS = (
    Target(
        "gitlab",
        "gitlab-registry.nrp-nautilus.io",
        "ihv-cenic1/ihv/ihv-failure-runtime",
        "sha256:2783c09be6a2ab12d01640b82c4226edf505376fd8bce7c8b834291226a78156",
    ),
    Target(
        "dockerhub",
        "registry-1.docker.io",
        "library/python",
        "sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b",
    ),
)


@dataclass
class Connection:
    """The DNS, TCP, and TLS times of one host, in seconds."""

    host: str
    addresses: list[str] = field(default_factory=list)
    dns_seconds: float | None = None
    tcp_seconds: float | None = None
    tls_seconds: float | None = None
    tls_version: str = ""
    error: str = ""


@dataclass
class Download:
    """The bytes of each second of one blob download, and whether it stalled."""

    bytes: int = 0
    seconds: float = 0.0
    first_byte_seconds: float | None = None
    per_second: list[int] = field(default_factory=list)
    longest_gap_seconds: float = 0.0
    stalled: bool = False
    complete: bool = False


@dataclass
class Result:
    """The steps of one target."""

    target: str
    registry: Connection | None = None
    token_seconds: float | None = None
    manifest_seconds: float | None = None
    blob: str = ""
    blob_size: int = 0
    redirect_host: str = ""
    blob_connection: Connection | None = None
    download: Download | None = None
    error: str = ""


def parse_challenge(challenge: str) -> tuple[str, dict[str, str]]:
    """Return the realm and the other parameters of a Bearer challenge.

    Raises:
        LookupError: If the challenge is not a Bearer challenge with a realm.
    """
    parameters = dict(_CHALLENGE_PARAMETER.findall(challenge))
    realm = parameters.pop("realm", "")
    if not challenge.lower().startswith("bearer ") or not realm:
        raise LookupError(f"unsupported registry challenge: {challenge or 'none'}")
    return realm, parameters


def pick_blob(manifest: Mapping[str, Any]) -> tuple[str, int]:
    """Return the digest and size of the largest layer of an image manifest.

    Raises:
        LookupError: If the manifest has no layers.
    """
    layers = [layer for layer in manifest.get("layers") or [] if layer.get("digest")]
    if not layers:
        raise LookupError("the manifest has no layers")
    largest = max(layers, key=lambda layer: int(layer.get("size") or 0))
    return str(largest["digest"]), int(largest.get("size") or 0)


def amd64_manifest(index: Mapping[str, Any]) -> str:
    """Return the digest of the linux/amd64 manifest of an image index.

    Raises:
        LookupError: If the index has no linux/amd64 manifest.
    """
    for entry in index.get("manifests") or []:
        platform = entry.get("platform") or {}
        if platform.get("os") == "linux" and platform.get("architecture") == "amd64":
            return str(entry["digest"])
    raise LookupError("the index has no linux/amd64 manifest")


class Meter:
    """Count the bytes of a download by second, and find its longest gap without bytes."""

    def __init__(self, start: float) -> None:
        self.start = start
        self.last = start
        self.download = Download()

    def add(self, size: int, now: float) -> None:
        """Count ``size`` bytes that came at ``now``."""
        if size <= 0:
            return
        elapsed = now - self.start
        if self.download.first_byte_seconds is None:
            self.download.first_byte_seconds = round(elapsed, 3)
        self.tick(now)
        self.last = now
        second = int(elapsed)
        while len(self.download.per_second) <= second:
            self.download.per_second.append(0)
        self.download.per_second[second] += size
        self.download.bytes += size

    def tick(self, now: float) -> None:
        """Note the time ``now`` with no new byte, and the gap since the last byte."""
        gap = now - self.last
        self.download.longest_gap_seconds = round(
            max(self.download.longest_gap_seconds, gap), 3
        )
        self.download.seconds = round(now - self.start, 3)

    def stalled(self, now: float, stall_seconds: float) -> bool:
        """Return whether no byte came for ``stall_seconds`` until ``now``."""
        return now - self.last >= stall_seconds


def measure(
    chunks: Iterator[int | None],
    clock: Callable[[], float],
    *,
    size: int,
    stall_seconds: float = STALL_SECONDS,
    max_seconds: float = MAX_SECONDS,
    max_bytes: int = MAX_BYTES,
) -> Download:
    """Read a download chunk by chunk, where ``None`` is a read timeout, and measure it.

    The download ends at its size, at ``max_bytes`` or ``max_seconds``, or when it stalls.
    """
    meter = Meter(clock())
    for chunk in chunks:
        now = clock()
        if chunk:
            meter.add(chunk, now)
        else:
            meter.tick(now)
        if chunk == 0:
            meter.download.complete = True
            break
        if meter.stalled(now, stall_seconds):
            meter.download.stalled = True
            break
        if meter.download.bytes >= min(size or max_bytes, max_bytes):
            meter.download.complete = meter.download.bytes >= size > 0
            break
        if now - meter.start >= max_seconds:
            break
    return meter.download


def connect(
    host: str, timeout: float = TIMEOUT_SECONDS
) -> tuple[Connection, ssl.SSLSocket | None]:
    """Resolve ``host``, connect to its first address, and finish a TLS handshake."""
    result = Connection(host)
    try:
        start = time.monotonic()
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        result.dns_seconds = round(time.monotonic() - start, 4)
        result.addresses = list(dict.fromkeys(str(info[4][0]) for info in infos))
        family, _, _, _, address = infos[0]
        raw = socket.socket(family, socket.SOCK_STREAM)
        raw.settimeout(timeout)
        start = time.monotonic()
        raw.connect(address)
        result.tcp_seconds = round(time.monotonic() - start, 4)
        start = time.monotonic()
        secure = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
        result.tls_seconds = round(time.monotonic() - start, 4)
        result.tls_version = secure.version() or ""
        return result, secure
    except (OSError, IndexError) as error:
        result.error = f"{type(error).__name__}: {error}"
        return result, None


def _https(host: str, secure: ssl.SSLSocket) -> http.client.HTTPSConnection:
    """Return an HTTPS connection that uses the open socket ``secure``."""
    connection = http.client.HTTPSConnection(host, timeout=TIMEOUT_SECONDS)
    connection.sock = secure
    return connection


def _get(
    connection: http.client.HTTPSConnection, path: str, headers: Mapping[str, str]
) -> http.client.HTTPResponse:
    connection.request("GET", path, headers=dict(headers))
    return connection.getresponse()


def _chunks(response: http.client.HTTPResponse, secure: ssl.SSLSocket) -> Iterator[int | None]:
    """Yield the size of each read, ``None`` after a read timeout of 1 s, and 0 at the end."""
    secure.settimeout(1.0)
    while True:
        try:
            data = response.read1(65536)
        except TimeoutError:
            yield None
            continue
        yield len(data)
        if not data:
            return


def probe(target: Target, stall_seconds: float, max_seconds: float) -> Result:
    """Run each step of a pull of the largest layer of ``target``."""
    result = Result(target.name)
    result.registry, secure = connect(target.host)
    if secure is None:
        result.error = result.registry.error
        return result
    try:
        connection = _https(target.host, secure)
        response = _get(connection, "/v2/", {})
        response.read()
        headers = {"Accept": ACCEPT}
        if response.status == 401:
            realm, parameters = parse_challenge(response.getheader("www-authenticate") or "")
            query = {"scope": f"repository:{target.repository}:pull"}
            if "service" in parameters:
                query["service"] = parameters["service"]
            start = time.monotonic()
            token = _json_get(f"{realm}?{urlencode(query)}")
            result.token_seconds = round(time.monotonic() - start, 4)
            headers["Authorization"] = (
                f"Bearer {token.get('token') or token.get('access_token')}"
            )
        base = f"/v2/{target.repository}"
        start = time.monotonic()
        manifest = _manifest(connection, f"{base}/manifests/{target.reference}", headers)
        if manifest.get("manifests"):
            manifest = _manifest(
                connection, f"{base}/manifests/{amd64_manifest(manifest)}", headers
            )
        result.manifest_seconds = round(time.monotonic() - start, 4)
        result.blob, result.blob_size = pick_blob(manifest)
        response = _get(connection, f"{base}/blobs/{result.blob}", headers)
        location = response.getheader("location") or ""
        if response.status in {301, 302, 303, 307, 308} and location:
            response.read()
            parts = urlsplit(location)
            result.redirect_host = parts.hostname or ""
            result.blob_connection, blob_socket = connect(result.redirect_host)
            if blob_socket is None:
                result.error = f"blob host: {result.blob_connection.error}"
                return result
            path = parts.path + (f"?{parts.query}" if parts.query else "")
            secure.close()
            secure = blob_socket
            response = _get(_https(result.redirect_host, secure), path, {})
        if response.status != 200:
            raise LookupError(f"blob gave HTTP {response.status}")
        result.download = measure(
            _chunks(response, secure),
            time.monotonic,
            size=result.blob_size,
            stall_seconds=stall_seconds,
            max_seconds=max_seconds,
        )
    except (OSError, LookupError, ValueError, http.client.HTTPException) as error:
        result.error = f"{type(error).__name__}: {error}"
    finally:
        secure.close()
    return result


def _manifest(
    connection: http.client.HTTPSConnection, path: str, headers: Mapping[str, str]
) -> dict[str, Any]:
    response = _get(connection, path, headers)
    body = response.read()
    if response.status != 200:
        raise LookupError(f"manifest gave HTTP {response.status}")
    return dict(json.loads(body))


def _json_get(url: str) -> dict[str, Any]:
    """Return the JSON body of a GET on a new connection."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    _, secure = connect(host)
    if secure is None:
        raise LookupError(f"could not connect to {host}")
    try:
        response = _get(_https(host, secure), f"{parts.path}?{parts.query}", {})
        body = response.read()
        if response.status != 200:
            raise LookupError(f"{host} gave HTTP {response.status}")
        return dict(json.loads(body))
    finally:
        secure.close()


def read_mtus(root: Path = Path("/sys/class/net")) -> dict[str, int]:
    """Return the MTU of each network interface of this Pod."""
    mtus = {}
    for path in sorted(root.glob("*/mtu")):
        try:
            mtus[path.parent.name] = int(path.read_text().strip())
        except (OSError, ValueError):
            continue
    return mtus


def failed(results: Sequence[Result]) -> bool:
    """Return whether a step failed or a download stalled."""
    return any(
        result.error or result.download is None or result.download.stalled
        for result in results
    )


def main(argv: list[str] | None = None) -> int:
    """Probe each target and print the result as JSON."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--target", choices=[target.name for target in TARGETS], action="append"
    )
    parser.add_argument("--stall-seconds", type=float, default=STALL_SECONDS)
    parser.add_argument("--max-seconds", type=float, default=MAX_SECONDS)
    args = parser.parse_args(argv)
    chosen = [target for target in TARGETS if not args.target or target.name in args.target]
    results = [probe(target, args.stall_seconds, args.max_seconds) for target in chosen]
    document = {
        "node": os.environ.get("NODE_NAME", ""),
        "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "mtus": read_mtus(),
        "results": [asdict(result) for result in results],
    }
    print(json.dumps(document, indent=2, sort_keys=True), flush=True)
    return 1 if failed(results) else 0


if __name__ == "__main__":
    sys.exit(main())
