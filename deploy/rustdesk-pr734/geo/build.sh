#!/bin/bash
# Patch an isolated copy of the prepared PR #734 build inputs.
set -euo pipefail
cd "$(dirname "$0")"
src=${PR734_SRC:?set PR734_SRC to the absolute path of the prepared PR source}
registry=${CARGO_REGISTRY:?set CARGO_REGISTRY to the absolute path of the offline registry}
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cp -R "$src"/{Cargo.toml,Cargo.lock,build.rs,.env,db_v2.sqlite3,LICENSE,src,tests,libs,vendor-git,.cargo} "$tmp/"
cp ../entrypoint.sh "$tmp/deploy-entrypoint.sh"
cp ../dockerignore "$tmp/.dockerignore"
cp ../Dockerfile "$tmp/"
patch -d "$tmp" -p1 <geo.patch
cp geo.rs "$tmp/src/"
docker buildx build --platform linux/amd64 --load \
  --build-context cargo_registry="$registry" \
  -t "rustdesk-hbbs-pr734:${1:-geo-20261230}" "$tmp"
