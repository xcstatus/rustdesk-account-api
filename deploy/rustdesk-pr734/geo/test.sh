#!/bin/bash
set -eu
image="rustdesk-hbbs-pr734:$1"
name="cn-test-$$"
helper="$name-side"
cleanup(){ docker rm -f "$name" "$helper" >/dev/null 2>&1 || true; }
trap cleanup EXIT
# No published ports or internet access. The helper owns a disposable loopback namespace.
docker run -d --network none --add-host relay.example.org:127.0.0.1 --name "$helper" -v "$PWD/test.py:/test.py:ro" python:3.13-alpine sleep 600 >/dev/null
docker exec -d "$helper" python -m http.server 31117 -b 127.0.0.1
sleep 1
start(){
 docker run -d --name "$name" --network "container:$helper" --platform linux/amd64 --entrypoint /usr/local/bin/hbbs -e CN_RELAY="$1" -e TEST_HBBS=no -e UDP_PUNCH=N -e IPV6_PUNCH=N -e WEBRTC=N -v "$2:/etc/rustdesk/cn.txt:ro" "$image" -k test-only -p 31116 -r relay.example.org:32117 >/dev/null
}
check(){
 docker exec "$helper" python /test.py "$@" || { docker logs "$name" 2>&1|tail -22;exit 1; }
}
# get_servers resolves its configured hostname, add a local test-only hosts entry
run(){ start "$@"; }
run desk.example.org:31117 "$PWD/cn.txt"
check "${2:-normal}" baseline
docker rm -f "$name" >/dev/null
if [[ ${2:-normal} == fallback ]];then exit 0;fi
fixtures=$(mktemp -d)
trap 'cleanup; rm -f "$fixtures/cn.txt" "$fixtures/bad"; rmdir "$fixtures"' EXIT
# Add test-only loopback addresses without changing the production file.
python3 - "$fixtures" <<'PY'
import ipaddress,pathlib,sys
lines=pathlib.Path('cn.txt').read_text().splitlines()+['127.0.0.2 127.0.0.3']
lines.sort(key=lambda s:(ipaddress.ip_address(s.split()[0]).version,int(ipaddress.ip_address(s.split()[0]))))
pathlib.Path(sys.argv[1],'cn.txt').write_text('\n'.join(lines)+'\n')
PY
# Bind mounts must be absolute.
run desk.example.org:31117 "$fixtures/cn.txt"
check wire
docker exec "$helper" python -c 'import glob,os,signal
for f in glob.glob("/proc/[0-9]*/cmdline"):
 if b"http.server" in open(f,"rb").read().split(b"\0"):os.kill(int(f.split("/")[2]),signal.SIGTERM)'
sleep 16
check fallback
docker exec -d "$helper" python -m http.server 31117 -b 127.0.0.1
sleep 16
check normal
docker rm -f "$name" >/dev/null
echo bad >"$fixtures/bad"
run desk.example.org:31117 "$fixtures/bad"
check fallback
docker rm -f "$name" >/dev/null
run '' "$PWD/cn.txt"
check fallback
