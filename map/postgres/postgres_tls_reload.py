"""Reload projected PostgreSQL certificates and verify the identity served locally.

The caller owns scheduling, database access, and health reporting. A failed check
raises an error and leaves the last verified digest unchanged for the next retry.
"""

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
from pathlib import Path
import ssl

from map.postgres.postgres_tls_probe import CertificateStatus, check_certificate


@dataclass(frozen=True)
class CertificateFiles:
    """Locate a server certificate, its private key, and the public trust bundle."""

    certificate: Path
    private_key: Path
    authority: Path

    def digest(self) -> str:
        """Hash all inputs without returning or logging private key contents."""
        digest = hashlib.sha256()
        for path in (self.certificate, self.private_key, self.authority):
            content = path.read_bytes()
            digest.update(len(content).to_bytes(8, "big"))
            digest.update(content)
        return digest.hexdigest()


class CertificateReloader:
    """Verify each reload before accepting a new set of projected certificate files.

    Use one caller thread. The reload callback must request PostgreSQL reload and
    return its boolean result. Each failed cycle must be retried by the caller.
    """

    def __init__(
        self,
        files: CertificateFiles,
        hostname: str,
        reload_database: Callable[[], bool],
        *,
        port: int = 5432,
        timeout: float = 5,
    ) -> None:
        """Keep local connection settings and a bounded database reload callback."""
        self.files = files
        self.hostname = hostname
        self.reload_database = reload_database
        self.port = port
        self.timeout = timeout
        self._verified_digest: str | None = None

    def check(self) -> CertificateStatus:
        """Reload changed files and check the certificate PostgreSQL actually serves.

        Returns:
            The public identity of the verified live certificate.

        Raises:
            OSError: A file, local connection, key pair, or TLS check fails.
            ValueError: Certificate encoding or connection limits are invalid.
            RuntimeError: Inputs change, reload fails, or the served leaf differs.
        """
        digest = self.files.digest()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.files.certificate, self.files.private_key)
        encoded = ssl.PEM_cert_to_DER_cert(self.files.certificate.read_text())
        expected_fingerprint = hashlib.sha256(encoded).hexdigest()
        if self.files.digest() != digest:
            raise RuntimeError("Certificate files changed during validation.")
        if digest != self._verified_digest and not self.reload_database():
            raise RuntimeError("PostgreSQL did not accept the reload request.")
        status = check_certificate(
            self.hostname,
            self.files.authority,
            port=self.port,
            timeout=self.timeout,
            minimum_validity_days=0,
            connect_host="127.0.0.1",
        )
        if status.fingerprint_sha256 != expected_fingerprint:
            raise RuntimeError("PostgreSQL does not serve the current certificate.")
        if self.files.digest() != digest:
            raise RuntimeError("Certificate files changed during the reload check.")
        self._verified_digest = digest
        return status
