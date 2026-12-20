"""Send bounded AMQP batches and acknowledge only verified archive permits.

Run this module in an isolated native helper. Configuration arrives on stdin and
contains existing credentials. Payloads leave only through the private stdout stream.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import sys
from typing import Any, TextIO

import pika


def run_agent(config: dict[str, Any], incoming: TextIO, outgoing: TextIO) -> None:
    """Archive a fixed number of messages with at most 250 held deliveries."""
    limit = config["limit"]
    if type(limit) is not int or not 0 <= limit <= 1_000_000:
        raise ValueError("Archive record limit is outside the admitted range.")
    connection = pika.BlockingConnection(
        pika.ConnectionParameters(
            host=config["host"],
            port=int(config["port"]),
            credentials=pika.PlainCredentials(config["username"], config["password"]),
            heartbeat=60,
            socket_timeout=10,
            blocked_connection_timeout=10,
            connection_attempts=1,
            client_properties={"connection_name": "ihv-verified-queue-archive"},
        )
    )
    completed = 0
    index = 1
    try:
        channel = connection.channel()
        channel.basic_qos(prefetch_count=250)
        while completed < limit:
            state = channel.queue_declare(queue=config["queue"], passive=True).method
            if state.consumer_count != 0:
                raise ValueError("Another consumer is using the archive source queue.")
            rows = []
            body_bytes = 0
            last_tag = None
            for _ in range(min(250, limit - completed)):
                method, properties, body = channel.basic_get(config["queue"], auto_ack=False)
                if method is None or properties is None or body is None:
                    raise ValueError("Source queue ended before the captured record count.")
                if len(body) > 65536:
                    raise ValueError("Source body exceeds the admitted archive size.")
                rows.append(
                    {
                        "exchange": method.exchange,
                        "routing_key": method.routing_key,
                        "body_b64": base64.b64encode(body).decode(),
                        "body_sha256": hashlib.sha256(body).hexdigest(),
                        "properties_b64": base64.b64encode(
                            b"".join(properties.encode())
                        ).decode(),
                        "redelivered_at_capture": method.redelivered,
                    }
                )
                last_tag = method.delivery_tag
                body_bytes += len(body)
                if body_bytes >= 1024**2:
                    break
            if last_tag is None:
                raise ValueError("Source batch has no delivery tag to acknowledge.")
            raw = (
                b"\n".join(
                    json.dumps(row, sort_keys=True, separators=(",", ":")).encode()
                    for row in rows
                )
                + b"\n"
            )
            data = gzip.compress(raw, compresslevel=1, mtime=0)
            digest = hashlib.sha256(data).hexdigest()
            outgoing.write(
                json.dumps(
                    {
                        "type": "batch",
                        "index": index,
                        "count": len(rows),
                        "sha256": digest,
                        "data": base64.b64encode(data).decode(),
                    }
                )
                + "\n"
            )
            outgoing.flush()
            line = incoming.readline(4097)
            if not line or len(line) > 4096 or not line.endswith("\n"):
                raise ValueError("Archive permit is missing or exceeds the size limit.")
            if json.loads(line) != {"ack_index": index, "sha256": digest}:
                raise ValueError("Archive permit does not match the held batch.")
            channel.basic_ack(delivery_tag=last_tag, multiple=True)
            # This synchronous method confirms that preceding ack frames were processed.
            channel.queue_declare(queue=config["queue"], passive=True)
            outgoing.write(
                json.dumps({"type": "acked", "index": index, "count": len(rows)}) + "\n"
            )
            outgoing.flush()
            completed += len(rows)
            index += 1
        outgoing.write(json.dumps({"type": "done", "records": completed}) + "\n")
        outgoing.flush()
    finally:
        if connection.is_open:
            connection.close()


def main() -> None:
    """Read private configuration and run the bounded archive protocol."""
    config = json.loads(sys.stdin.readline())
    run_agent(config, sys.stdin, sys.stdout)


if __name__ == "__main__":
    main()
