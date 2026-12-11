"""Exercise the actual PostgreSQL TLS negotiation over local TCP connections."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import socket
import ssl
import struct
import threading

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
import pytest

from map.postgres.postgres_tls_probe import check_certificate
from map.postgres.postgres_tls_reload import CertificateFiles, CertificateReloader


def certificates(path, *, hostname="localhost", lifetime=timedelta(days=30)):
    now = datetime.now(timezone.utc)
    authority_key = ec.generate_private_key(ec.SECP256R1())
    authority_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TLS probe test CA")])
    authority = (
        x509.CertificateBuilder()
        .subject_name(authority_name)
        .issuer_name(authority_name)
        .public_key(authority_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=3))
        .not_valid_after(now + timedelta(days=60))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(authority_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(authority_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=None,
                decipher_only=None,
            ),
            critical=True,
        )
        .sign(authority_key, hashes.SHA256())
    )
    key = ec.generate_private_key(ec.SECP256R1())
    leaf = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)]))
        .issuer_name(authority_name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=2))
        .not_valid_after(now + lifetime)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(authority_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=None,
                decipher_only=None,
            ),
            critical=True,
        )
        .sign(authority_key, hashes.SHA256())
    )
    path.mkdir(exist_ok=True)
    ca_file, cert_file, key_file = [
        path / name for name in ("ca.pem", "server.pem", "key.pem")
    ]
    ca_file.write_bytes(authority.public_bytes(serialization.Encoding.PEM))
    cert_file.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key_file.chmod(0o600)
    return ca_file, cert_file, key_file, leaf.fingerprint(hashes.SHA256()).hex()


@contextmanager
def postgres_server(cert_file, key_file, *, response=b"S"):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_file, key_file)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(10)
    record = {}

    def serve():
        try:
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(10)
                request = b""
                while len(request) < 8:
                    chunk = connection.recv(8 - len(request))
                    if not chunk:
                        break
                    request += chunk
                record["request"] = request
                if response:
                    connection.sendall(response)
                if response == b"S":
                    with context.wrap_socket(connection, server_side=True) as secured:
                        record["startup"] = secured.recv(1024)
        except OSError as error:
            record["error"] = type(error).__name__
        finally:
            listener.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield listener.getsockname()[1], record
    finally:
        thread.join(12)
        assert not thread.is_alive()
        assert record["request"] == struct.pack("!II", 8, 80877103)


def test_valid_certificate_and_no_database_startup(tmp_path):
    """Return the leaf fingerprint and lifetime, and send no database startup message."""
    ca, cert, key, fingerprint = certificates(tmp_path)
    with postgres_server(cert, key) as (port, record):
        result = check_certificate("localhost", ca, port=port)
    assert result.fingerprint_sha256 == fingerprint
    assert 29 * 86400 < result.remaining_seconds <= 30 * 86400
    assert record["startup"] == b""


def test_local_connection_verifies_service_identity(tmp_path):
    """Verify the certificate's service name while the socket connects to a local address."""
    hostname = "map-postgis.ihv-cenic.svc"
    ca, cert, key, fingerprint = certificates(tmp_path, hostname=hostname)
    with postgres_server(cert, key) as (port, record):
        result = check_certificate(hostname, ca, port=port, connect_host="127.0.0.1")
    assert result.fingerprint_sha256 == fingerprint
    assert record["startup"] == b""


def test_local_connection_rejects_wrong_service_identity(tmp_path):
    """Reject a certificate for another service even when the local address answers."""
    ca, cert, key, _ = certificates(tmp_path, hostname="other.ihv-cenic.svc")
    with postgres_server(cert, key) as (port, _):
        with pytest.raises(ssl.SSLCertVerificationError):
            check_certificate(
                "map-postgis.ihv-cenic.svc", ca, port=port, connect_host="127.0.0.1"
            )


@pytest.mark.parametrize(
    "hostname,lifetime",
    [
        ("wrong.example", timedelta(days=30)),
        ("localhost", timedelta(hours=-1)),
    ],
)
def test_rejects_wrong_hostname_or_expired_certificate(tmp_path, hostname, lifetime):
    """Reject a certificate for the wrong host name or one that has expired."""
    ca, cert, key, _ = certificates(tmp_path, hostname=hostname, lifetime=lifetime)
    with postgres_server(cert, key) as (port, _):
        with pytest.raises(ssl.SSLCertVerificationError):
            check_certificate("localhost", ca, port=port)


def test_rejects_an_untrusted_authority(tmp_path):
    """Reject a leaf that the trusted CA file did not sign."""
    _, cert, key, _ = certificates(tmp_path / "server")
    other_ca, _, _, _ = certificates(tmp_path / "other")
    with postgres_server(cert, key) as (port, _):
        with pytest.raises(ssl.SSLCertVerificationError):
            check_certificate("localhost", other_ca, port=port)


def test_rejects_approaching_expiry(tmp_path):
    """Fail when the certificate expires inside the minimum validity window."""
    ca, cert, key, _ = certificates(tmp_path, lifetime=timedelta(hours=2))
    with postgres_server(cert, key) as (port, _):
        with pytest.raises(RuntimeError, match="validity window"):
            check_certificate("localhost", ca, port=port, minimum_validity_days=1)


@pytest.mark.parametrize("response", [b"N", b"X", b""])
def test_never_falls_back_to_plaintext(tmp_path, response):
    """Fail on a refused, unknown, or empty TLS answer, and never fall back to plaintext."""
    ca, cert, key, _ = certificates(tmp_path)
    with postgres_server(cert, key, response=response) as (port, _):
        with pytest.raises(RuntimeError, match="did not accept TLS"):
            check_certificate("localhost", ca, port=port)


@pytest.mark.parametrize(
    "limits",
    [
        {"timeout": 0},
        {"timeout": float("nan")},
        {"minimum_validity_days": -1},
        {"minimum_validity_days": float("nan")},
        {"port": 65536},
    ],
)
def test_rejects_invalid_limits_without_connecting(limits):
    """Reject a zero, NaN, or negative limit and an out-of-range port before connecting."""
    with pytest.raises(ValueError):
        check_certificate("localhost", Path("/unused"), **limits)


def test_reload_retries_until_the_new_leaf_is_served(tmp_path):
    """Request a reload on each check until the current leaf is served, then stop."""
    ca, cert, key, fingerprint = certificates(tmp_path / "current")
    _, old_cert, old_key, _ = certificates(tmp_path / "old")
    attempts = []

    def reload_database():
        attempts.append(True)
        return True

    reloader = CertificateReloader(
        CertificateFiles(cert, key, ca), "localhost", reload_database
    )
    # Trust the old authority too so failure tests leaf identity, not CA trust.
    ca.write_bytes(ca.read_bytes() + (tmp_path / "old" / "ca.pem").read_bytes())
    with postgres_server(old_cert, old_key) as (port, _):
        reloader.port = port
        with pytest.raises(RuntimeError, match="current certificate"):
            reloader.check()
    with postgres_server(cert, key) as (port, _):
        reloader.port = port
        assert reloader.check().fingerprint_sha256 == fingerprint
    with postgres_server(cert, key) as (port, _):
        reloader.port = port
        assert reloader.check().fingerprint_sha256 == fingerprint
    assert len(attempts) == 2


def test_reload_rejects_mismatched_key_before_request(tmp_path):
    """Reject a key that does not match the certificate before any reload request."""
    ca, cert, _, _ = certificates(tmp_path / "current")
    _, _, wrong_key, _ = certificates(tmp_path / "other")
    attempts = []
    reloader = CertificateReloader(
        CertificateFiles(cert, wrong_key, ca), "localhost", lambda: attempts.append(True)
    )
    with pytest.raises(ssl.SSLError):
        reloader.check()
    assert not attempts


def test_reload_rejects_database_refusal(tmp_path):
    """Fail when the database refuses the reload request."""
    ca, cert, key, _ = certificates(tmp_path)
    reloader = CertificateReloader(CertificateFiles(cert, key, ca), "localhost", lambda: False)
    with pytest.raises(RuntimeError, match="reload request"):
        reloader.check()


def test_reload_detects_projected_file_change_during_request(tmp_path):
    """Fail when a projected certificate file changes while the reload request runs."""
    ca, cert, key, _ = certificates(tmp_path)

    def reload_database():
        ca.write_bytes(ca.read_bytes() + b"\n")
        return True

    reloader = CertificateReloader(
        CertificateFiles(cert, key, ca), "localhost", reload_database
    )
    with postgres_server(cert, key) as (port, _):
        reloader.port = port
        with pytest.raises(RuntimeError, match="changed during"):
            reloader.check()
