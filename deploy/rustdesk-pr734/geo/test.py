"""Isolated test only: local synthetic peers and injected CN loopbacks."""

import os
import socket
import sys
import time

L = "desk.example.org:31117"
G = "relay.example.org:32117"


def tg(a, b):
    with socket.create_connection(("127.0.0.1", 31115), 2) as s:
        s.sendall(f"tg {a} {b}\n".encode())
        return s.recv(256).decode().strip('"\n ')


def check(a, b, expect):
    got = tg(a, b)
    print(a, b, got, flush=True)
    assert got == expect, (got, expect)


def field(n, b):
    assert len(b) < 128 and n < 16
    return bytes([8 * n + 2, len(b)]) + b


def frame(data):
    return (len(data) * 4 + 1).to_bytes(2, "little") + data


def readframe(s):
    s.settimeout(3)

    def read(n):
        b = b""
        while len(b) < n:
            d = s.recv(n - len(b))
            assert d
            b += d
        return b

    h = read(1)
    return read(int.from_bytes(h + read(h[0] & 3), "little") >> 2)


def peer(a, b, expect, id, manual=None):
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as ctrl,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as dst,
    ):
        ctrl.bind((a, 0))
        dst.bind((b, 0))
        dst.settimeout(3)
        addr = ("127.0.0.1", 31116)
        ident = field(1, str(id).encode())
        dst.sendto(
            field(15, ident + field(2, os.urandom(16)) + field(3, os.urandom(32))), addr
        )
        assert dst.recv(2048).startswith(b"\x82\x01")
        dst.sendto(field(6, ident), addr)
        assert dst.recv(2048).startswith(b"\x3a")
        ctrl.connect(addr)
        req = field(
            8, ident + field(3, b"test-only") + field(6, b"1.5.5") + b"\x40\x01"
        )
        ctrl.sendall(bytes([len(req) * 4]) + req)
        msg = dst.recv(2048)
        assert msg[0] in [74, 98] and field(2, expect.encode()) in msg, msg
        assert msg[2] == 10 and msg[3] < 128
        target = msg[2 : 4 + msg[3]]
        value = (manual or expect).encode()
        with socket.create_connection(addr, 3, source_address=(b, 0)) as peer_tcp:
            import uuid

            token = field(2, str(uuid.uuid4()).encode())
            reply = (
                target
                + token
                + field(3, value)
                + field(4, str(id).encode())
                + field(7, b"1.5.5")
            )
            peer_tcp.sendall(frame(bytes([154, 1, len(reply)]) + reply))
            answer = readframe(ctrl)
            assert (
                answer.startswith(bytes([154, 1]))
                and token in answer
                and field(3, value) in answer
            ), answer
        with socket.create_connection(addr, 3, source_address=(a, 0)) as ctrl2:
            ask = ident + token + field(4, value) + field(6, b"test-only")
            ctrl2.sendall(frame(bytes([146, 1, len(ask)]) + ask))
            forwarded = dst.recv(2048)
            assert (
                forwarded.startswith(bytes([146, 1]))
                and token in forwarded
                and field(4, value) in forwarded
            )
        print(
            "Offer / RelayResponse / RequestRelay",
            a,
            b,
            expect,
            "override",
            manual,
            flush=True,
        )


a, b = "223.5.5.5", "119.29.29.29"
for i in range(30):
    try:
        if tg(a, b):
            break
    except OSError:
        pass
    time.sleep(0.3)
if sys.argv[1] == "fallback":
    check(a, b, G)
    peer("127.0.0.2", "127.0.0.3", G, 123456799)
else:
    check(a, b, L)
    check(b, a, L)
    check("::ffff:" + a, "114.114.114.114", L)
    check("240e::1", "240e::2", L)
    for x in [
        "192.0.2.1",
        "198.51.100.1",
        "10.10.1.1",
        "2001:db8::1",
        "::1",
        "8.8.8.8",
        "203.0.113.1",
    ]:
        check(a, x, G)
        check(x, a, G)
    check("192.0.2.1", "198.51.100.1", G)
    if sys.argv[1] == "wire":
        for i, (x, y, r) in enumerate(
            [(2, 3, L), (3, 2, L), (2, 4, G), (4, 2, G), (4, 5, G), (2, 2, L)]
        ):
            peer(f"127.0.0.{x}", f"127.0.0.{y}", r, 123456710 + i)

        peer("127.0.0.2", "127.0.0.3", L, 123456788, G)
