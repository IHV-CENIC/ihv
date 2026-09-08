"""Parse metadata envelopes and validate raw Bolt bytes before storage or health checks."""

import re
import urllib.request
from email.parser import BytesParser
from email.policy import default as default_policy

BOLT_MAGIC = b"\xed\xda\x0c\xed"
MAX_METADATA_BYTES = 64 * 1024 * 1024


def parse_metadata(content_type: str, body: bytes) -> dict[str, bytes]:
    """Reject malformed envelopes, duplicate parts, and unsafe snapshot filenames."""
    if len(body) > MAX_METADATA_BYTES:
        raise RuntimeError("metadata response exceeds 64 MiB")
    if "\r" in content_type or "\n" in content_type:
        raise RuntimeError("invalid metadata content type")
    message = BytesParser(policy=default_policy).parsebytes(
        b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body
    )
    if not message.is_multipart() or message.defects:
        raise RuntimeError("invalid multipart metadata response")
    parts: dict[str, bytes] = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition") or part.get_filename()
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise RuntimeError("invalid metadata part name")
        if name in parts or part.is_multipart():
            raise RuntimeError("duplicate or nested metadata part")
        payload = part.get_payload(decode=True)
        if part.defects or not isinstance(payload, bytes):
            raise RuntimeError("invalid metadata part payload")
        parts[name] = payload
    if "kv" not in parts:
        raise RuntimeError("metadata response has no kv part")
    return parts


def fetch_metadata(host: str, token: str) -> dict[str, bytes]:
    """Download and split the primary's live metadata backup.

    The read stops one byte past ``MAX_METADATA_BYTES`` so an oversized response is
    rejected by the parser rather than held in memory.

    Args:
        host: Scheme and authority of the InfluxDB server.
        token: InfluxDB API token with backup permission.

    Returns:
        Each multipart section keyed by name, including the ``kv`` Bolt payload.

    Raises:
        RuntimeError: If the response is not valid multipart, or is too large.
        urllib.error.URLError: If the server is unreachable.
    """

    request = urllib.request.Request(
        f"{host}/api/v2/backup/metadata", headers={"Authorization": f"Token {token}"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return parse_metadata(
            response.headers.get("Content-Type", ""), response.read(MAX_METADATA_BYTES + 1)
        )


def verify_bolt(data: bytes) -> bool:
    """Apply the snapshot contract to extracted kv or decompressed kv.gz bytes."""
    if not data:
        raise RuntimeError("bolt payload empty")
    if len(data) < 4096:
        raise RuntimeError(f"bolt suspiciously small: {len(data)} bytes")
    if len(data) > MAX_METADATA_BYTES:
        raise RuntimeError("bolt payload exceeds 64 MiB")
    if BOLT_MAGIC not in data[:65536]:
        raise RuntimeError("bolt magic not found in the first 65536 bytes")
    if len(data.replace(b"\x00", b"")) < 1024:
        raise RuntimeError("bolt is effectively all zeros - refusing to store")
    return True
