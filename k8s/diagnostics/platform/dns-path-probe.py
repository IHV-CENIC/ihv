import concurrent.futures
import json
import socket
import struct
import time

ENDPOINTS: list[str] = []


def check(task):
    address, transport, attempt = task
    ident = 1000 + attempt
    qname = (
        b"".join(
            bytes([len(x)]) + x.encode()
            for x in "kubernetes.default.svc.cluster.local".split(".")
        )
        + b"\x00"
    )
    payload = struct.pack("!HHHHHH", ident, 256, 1, 0, 0, 0) + qname + struct.pack("!HH", 1, 1)
    t = time.monotonic()
    try:
        with socket.socket(
            socket.AF_INET, socket.SOCK_DGRAM if transport == "udp" else socket.SOCK_STREAM
        ) as s:
            s.settimeout(2)
            if transport == "udp":
                s.sendto(payload, (address, 53))
                data = s.recv(4096)
            else:
                s.connect((address, 53))
                s.sendall(struct.pack("!H", len(payload)) + payload)
                length = s.recv(2)
                if len(length) != 2:
                    raise RuntimeError("short DNS header")
                size = struct.unpack("!H", length)[0]
                data = b""
                while len(data) < size:
                    chunk = s.recv(size - len(data))
                    if not chunk:
                        raise RuntimeError("short DNS response")
                    data += chunk
            rid, flags, questions, answers, _, _ = struct.unpack("!HHHHHH", data[:12])
            ok = rid == ident and flags & 15 == 0 and answers > 0
            result = {"ok": ok, "rcode": flags & 15, "answers": answers}
    except Exception as e:
        result = {"ok": False, "error": str(e)}
    return {
        "address": address,
        "transport": transport,
        "attempt": attempt,
        "seconds": round(time.monotonic() - t, 3),
        **result,
    }


tasks = [(a, t, i) for a in ENDPOINTS for t in ["udp", "tcp"] for i in range(3)]
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    rows = list(pool.map(check, tasks))
for row in rows:
    print(json.dumps(row), flush=True)
raise SystemExit(any(not r["ok"] for r in rows))
