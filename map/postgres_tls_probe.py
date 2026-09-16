"""Check PostgreSQL server identity and certificate lifetime without database credentials."""

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
from http.client import HTTPConnection
import json
import math
from pathlib import Path
import socket
import ssl
import struct
import sys


@dataclass(frozen=True)
class CertificateStatus:
    """Describe the verified server certificate without retaining key material."""

    expires_at: str
    remaining_seconds: float
    fingerprint_sha256: str


def check_reload_health(host: str, port: int, *, timeout: float = 5) -> None:
    """Require a fresh successful reload check from the database sidecar.

    This endpoint has no credentials. The independent TLS check verifies server
    identity. HTTP failures, malformed responses, and stale checks fail closed.
    """
    connection = HTTPConnection(host, port, timeout=timeout)
    try:
        connection.request("GET", "/healthz")
        response = connection.getresponse()
        body = response.read(16385)
        if response.status != 200 or len(body) > 16384:
            raise RuntimeError("The certificate reload health endpoint failed.")
        payload = json.loads(body)
        if not isinstance(payload, dict):
            raise RuntimeError("The certificate reload health response is invalid.")
        age = payload.get("age_seconds")
        if (
            payload.get("healthy") is not True
            or isinstance(age, bool)
            or not isinstance(age, (float, int))
            or not math.isfinite(age)
            or not 0 <= age <= 90
        ):
            raise RuntimeError("The certificate reload check is stale or failed.")
    finally:
        connection.close()


def check_certificate(
    host: str,
    ca_file: Path,
    *,
    port: int = 5432,
    minimum_validity_days: float = 21,
    timeout: float = 5,
    connect_host: str | None = None,
) -> CertificateStatus:
    """Negotiate PostgreSQL TLS and verify trust, hostname, and remaining validity.

    Args:
        host: Server DNS name used for both connection and identity verification.
        ca_file: Trusted CA certificate bundle.
        port: PostgreSQL TCP port.
        minimum_validity_days: Minimum remaining lifetime before the check fails.
        timeout: Timeout for each socket operation. Callers must bound total runtime.
        connect_host: Optional network address. Identity checks still use host.

    Returns:
        Public certificate identity and remaining lifetime.

    Raises:
        ValueError: A numeric limit is invalid.
        OSError: Connection or TLS verification fails.
        RuntimeError: TLS is refused or certificate lifetime is too short.
    """
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("The socket timeout must be positive and finite.")
    if not math.isfinite(minimum_validity_days) or minimum_validity_days < 0:
        raise ValueError("The validity threshold must be nonnegative and finite.")
    if not 1 <= port <= 65535:
        raise ValueError("The TCP port must be between 1 and 65535.")
    context = ssl.create_default_context(cafile=str(ca_file))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    with socket.create_connection((connect_host or host, port), timeout=timeout) as connection:
        connection.sendall(struct.pack("!II", 8, 80877103))
        if connection.recv(1) != b"S":
            raise RuntimeError("PostgreSQL did not accept TLS.")
        with context.wrap_socket(connection, server_hostname=host) as secured:
            certificate = secured.getpeercert()
            encoded = secured.getpeercert(binary_form=True)
            expiry = certificate.get("notAfter") if certificate else None
            if not isinstance(expiry, str) or not encoded:
                raise RuntimeError("The server certificate has no usable expiry date.")
            expires = ssl.cert_time_to_seconds(expiry)
            remaining = expires - datetime.now(timezone.utc).timestamp()
            if remaining < minimum_validity_days * 86400:
                raise RuntimeError(
                    "The server certificate expires within the configured validity window."
                )
            status = CertificateStatus(
                expires_at=datetime.fromtimestamp(expires, timezone.utc).isoformat(),
                remaining_seconds=remaining,
                fingerprint_sha256=hashlib.sha256(encoded).hexdigest(),
            )
            try:
                with secured.unwrap():
                    pass
            except OSError:
                # The certificate is verified. Some peers omit TLS close notification.
                pass
            return status


def main() -> int:
    """Print public certificate status, or return failure for a health check."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--ca-file", required=True, type=Path)
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--minimum-validity-days", type=float, default=21)
    parser.add_argument("--timeout", type=float, default=5)
    parser.add_argument("--reload-health-port", type=int)
    args = parser.parse_args()
    try:
        status = check_certificate(
            args.host,
            args.ca_file,
            port=args.port,
            minimum_validity_days=args.minimum_validity_days,
            timeout=args.timeout,
        )
        if args.reload_health_port is not None:
            check_reload_health(args.host, args.reload_health_port, timeout=args.timeout)
    except (OSError, RuntimeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(json.dumps(asdict(status), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
