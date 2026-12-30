#!/usr/bin/env python3
"""Small hbbr compatibility probe.
Only opens two transient TCP connections and sends a public-key RequestRelay.
No private keys, real RustDesk IDs, client files, or remote writes are used.
"""

import argparse
import json
import socket
import sys
import time
import uuid
from pathlib import Path


def recv_exact(sock, size):
    parts = bytearray()
    while len(parts) < size:
        chunk = sock.recv(size - len(parts))
        if not chunk:
            raise EOFError(f"expected {size} bytes, got {len(parts)}")
        parts.extend(chunk)
    return bytes(parts)


def connect(host, port, pair_uuid, key, interface):
    # Existing RequestRelay wire format: RendezvousMessage field 18,
    # RequestRelay.uuid field 2, RequestRelay.licence_key field 6.
    body = b"\x12\x24" + pair_uuid.encode() + b"\x32\x2c" + key
    payload = b"\x92\x01" + bytes([len(body)]) + body
    packet = (len(payload) * 4 + 1).to_bytes(2, "little") + payload
    failures = []
    for family, stype, proto, _, address in socket.getaddrinfo(
        host, port, type=socket.SOCK_STREAM
    ):
        sock = socket.socket(family, stype, proto)
        try:
            sock.settimeout(10)
            if interface:
                if sys.platform != "darwin" or family != socket.AF_INET:
                    raise ValueError("--interface supports macOS IPv4 only")
                sock.setsockopt(socket.IPPROTO_IP, 25, socket.if_nametoindex(interface))
            sock.connect(address)
            sock.sendall(packet)
            return sock
        except (OSError, ValueError, EOFError, AssertionError) as exc:
            failures.append(f"{address}: {exc}")
            sock.close()
    raise ConnectionError("; ".join(failures))


def probe(host, port, key, interface):
    pair_uuid = str(uuid.uuid4())
    sockets = []
    started = time.monotonic()
    try:
        a = connect(host, port, pair_uuid, key, interface)
        sockets.append(a)
        # Allow the first RequestRelay to register before pairing.
        time.sleep(0.3)
        b = connect(host, port, pair_uuid, key, interface)
        sockets.append(b)
        rtts = []
        for index in range(3):
            data = (f"rd-probe-dec30/{pair_uuid}/{index}/A>".encode() * 10)[:512]
            tick = time.monotonic()
            a.sendall(data)
            if recv_exact(b, len(data)) != data:
                raise ValueError("forward data mismatch")
            reply = data[::-1]
            b.sendall(reply)
            if recv_exact(a, len(reply)) != reply:
                raise ValueError("reverse data mismatch")
            rtts.append(round((time.monotonic() - tick) * 1000, 2))
        return {
            "endpoint": f"{host}:{port}",
            "ok": True,
            "pair_uuid": pair_uuid,
            "peers": [s.getpeername() for s in sockets],
            "local_addresses": [s.getsockname() for s in sockets],
            "payload_bytes_per_direction": 3 * len(data),
            "round_trip_ms": rtts,
            "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
        }
    finally:
        for sock in sockets:
            sock.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("endpoints", nargs="+")
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--interface", default="")
    args = parser.parse_args()
    key = args.key_file.read_bytes().strip()
    if len(key) != 44:
        raise ValueError("Expected the existing 44-byte public key")
    failed = False
    for endpoint in args.endpoints:
        host, raw_port = endpoint.rsplit(":", 1)
        try:
            result = probe(host, int(raw_port), key, args.interface)
        except (OSError, ValueError, EOFError, AssertionError) as exc:
            result = {
                "endpoint": endpoint,
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
            failed = True
        print(json.dumps(result), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
