from pathlib import Path

"""Convert APNIC delegated data to sorted inclusive address ranges."""

import collections
import ipaddress as ip
import sys

rows = collections.defaultdict(list)
for line in Path(sys.argv[1]).read_text().splitlines():
    f = line.strip().split("|")
    if (
        len(f) < 7
        or f[1] != "CN"
        or f[6] not in ("allocated", "assigned")
        or f[2] not in ("ipv4", "ipv6")
    ):
        continue
    a = ip.ip_address(f[3])
    b = a + ((int(f[4]) if a.version == 4 else 2 ** (128 - int(f[4]))) - 1)
    if not (a.is_global and b.is_global):
        raise ValueError(line)
    rows[a.version].append((a, b))
for v in (4, 6):
    if len(rows[v]) < 1000:
        raise ValueError("incomplete registry")
    last = None
    for a, b in sorted(rows[v]):
        if last and a <= last:
            raise ValueError("overlap")
        print(a, b)
        last = b
