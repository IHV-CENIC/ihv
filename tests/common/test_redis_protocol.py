"""Characterize Redis scalar command bytes, replies, and parser failures."""

from io import BytesIO

import pytest

from common.protocols.redis_protocol import redis_scalar_command


class Duplex:
    """Keep request bytes separate from the supplied server reply."""

    def __init__(self, reply: bytes) -> None:
        """Initialize the reply reader and an empty request buffer."""
        self.reply = BytesIO(reply)
        self.request = bytearray()
        self.flushes = 0

    def write(self, data: bytes) -> int:
        """Retain bytes sent to the server."""
        self.request.extend(data)
        return len(data)

    def read(self, count: int) -> bytes:
        """Read the requested reply prefix."""
        return self.reply.read(count)

    def readline(self) -> bytes:
        """Read one reply line, including its terminator."""
        return self.reply.readline()

    def flush(self) -> None:
        """Count command flushes so parser errors cannot hide a retry."""
        self.flushes += 1


@pytest.mark.parametrize(
    "reply,expected",
    [(b"+OK\r\n", "OK"), (b":12\r\n", 12), (b":-3\r\n", -3), (b"+\xc3\xa9\r\n", "é")],
)
def test_scalar_reply_and_utf8_command_encoding(reply, expected):
    """Count UTF-8 bytes in command tokens and decode the supported scalar replies."""
    stream = Duplex(reply)
    assert redis_scalar_command(stream, "AUTH", "synthetic-µ") == expected
    assert stream.request == b"*2\r\n$4\r\nAUTH\r\n$12\r\nsynthetic-\xc2\xb5\r\n"
    assert stream.flushes == 1


@pytest.mark.parametrize(
    "reply,message",
    [
        (b"", "Redis returned a truncated response"),
        (b"+partial", "Redis returned a truncated response"),
        (b"-ERR bad\r\n", "Redis command failed: ERR bad"),
        (b"-ERR \xff\r\n", "Redis command failed: ERR �"),
        (b"*2\r\n", "Unexpected Redis response prefix: b'*'"),
        (b"$3\r\nabc\r\n", "Unexpected Redis response prefix: b'$'"),
    ],
)
def test_parser_errors_do_not_retry_or_accept_other_reply_types(reply, message):
    """Keep truncated, error, and unsupported replies on the existing failure path."""
    stream = Duplex(reply)
    with pytest.raises(RuntimeError) as caught:
        redis_scalar_command(stream, "LLEN", "rq:queue:import")
    assert str(caught.value) == message
    assert stream.request == b"*2\r\n$4\r\nLLEN\r\n$15\r\nrq:queue:import\r\n"
    assert stream.flushes == 1


@pytest.mark.parametrize(
    "reply,error", [(b":bad\r\n", ValueError), (b"+\xff\r\n", UnicodeDecodeError)]
)
def test_malformed_scalar_values_keep_their_parser_errors(reply, error):
    """Propagate malformed integer and UTF-8 replies without a transport retry."""
    stream = Duplex(reply)
    with pytest.raises(error):
        redis_scalar_command(stream, "PING")
    assert stream.flushes == 1
