#!/bin/bash
# Generate a candidate locally. Review the diff, then re-run isolated tests before deploying.
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/apnic" "$tmp/out"; rmdir "$tmp"' EXIT
curl --proto '=https' --proto-redir '=https' --max-time 90 -fsSL https://ftp.apnic.net/stats/apnic/delegated-apnic-latest -o "$tmp/apnic"
grep -m1 '^2|apnic|' "$tmp/apnic"
python3 ranges.py "$tmp/apnic" > "$tmp/out"
wc -l "$tmp/out"
cp "$tmp/out" cn.candidate
