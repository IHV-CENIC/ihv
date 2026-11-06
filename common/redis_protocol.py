"""Encode Redis commands and parse scalar RESP replies on caller-owned streams."""

from __future__ import annotations

from typing import BinaryIO, TYPE_CHECKING

if TYPE_CHECKING:
    from io import BufferedRWPair


def redis_scalar_command(stream: BinaryIO | BufferedRWPair, *parts: str) -> str | int:
    """Write UTF-8 command tokens and parse one integer or simple-string reply.

    The caller owns the open binary stream, connection deadlines and authentication.
    This function flushes once and does not retry or close the stream. Redis errors,
    truncated lines and unsupported reply prefixes raise ``RuntimeError``. Invalid
    integers and invalid UTF-8 simple strings keep their parser exceptions.
    """

    encoded = [part.encode("utf-8") for part in parts]
    stream.write(f"*{len(encoded)}\r\n".encode("ascii"))
    for part in encoded:
        stream.write(f"${len(part)}\r\n".encode("ascii"))
        stream.write(part + b"\r\n")
    stream.flush()

    prefix = stream.read(1)
    payload = stream.readline()
    if not payload.endswith(b"\r\n"):
        raise RuntimeError("Redis returned a truncated response")
    value = payload[:-2]
    if prefix == b":":
        return int(value)
    if prefix == b"+":
        return value.decode("utf-8")
    if prefix == b"-":
        message = value.decode("utf-8", errors="replace")
        raise RuntimeError(f"Redis command failed: {message}")
    raise RuntimeError(f"Unexpected Redis response prefix: {prefix!r}")


__all__ = ["redis_scalar_command"]
