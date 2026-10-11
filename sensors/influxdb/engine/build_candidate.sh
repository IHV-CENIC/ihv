#!/usr/bin/env bash
set -euo pipefail

# Run in the pinned upstream Linux/amd64 cross-builder. Publish only the output layer.
: "${WORK_DIR:=/work}"
: "${PATCH_PATH:=/controls/idle-queue.patch}"
export GOPATH="${WORK_DIR}/gopath"
mkdir -p "${WORK_DIR}"
cd "${WORK_DIR}"
[[ "$(go env GOOS)" == linux && "$(go env GOARCH)" == amd64 ]]
[[ "$(go env GOVERSION)" == go1.25.10 ]]
[[ "$(go env GOPATH)" != "$(go env GOROOT)" ]]
[[ ! -e source && ! -e engine-layer.tar.gz ]]
printf '%s  %s\n' \
    3131854387237c36fd58077906a4303268b8213aaac1d8973d8a0aa62e4dc2cc \
    "${PATCH_PATH}" | sha256sum -c -
curl -fLsS --max-time 60 \
    https://codeload.github.com/influxdata/influxdb/tar.gz/d4fa1941fd4adb29a556e774de426dfbab72f346 \
    -o source.tar.gz
printf '%s  source.tar.gz\n' \
    0d6d47516cd385285e878dac92e04b534667788449cf42e7bf6a96bb050c368f | sha256sum -c -
mkdir source
tar -xzf source.tar.gz -C source --strip-components=1
cd source
printf '%s  tsdb/engine/tsm1/engine.go\n' \
    0cf6ec653a15c46d259ec374568fa53d8fda04cda15166cead71e8ac54c3018a | sha256sum -c -
patch --batch --fuzz=0 -p1 <"${PATCH_PATH}"
printf '%s  tsdb/engine/tsm1/engine.go\n' \
    5608bb95e6892a86f8eea6ad8c97e3fe3dc9e3616e085d91a354edde80b5bd69 | sha256sum -c -
curl -fLsS --max-time 60 \
    https://github.com/influxdata/ui/releases/download/OSS-v2.9.0/build.tar.gz -o ui.tar.gz
printf '%s  ui.tar.gz\n' \
    9cb2df818f1f5badc23e051f51eef7e8b143540233947606eadad309f395bb0e | sha256sum -c -
mkdir -p static/data
tar -xzf ui.tar.gz -C static/data
curl -fLsS --max-time 30 \
    https://raw.githubusercontent.com/influxdata/openapi/8b5f1bbb2cd388eb454dc9da19e3d2c4061cdf5f/contracts/oss.json \
    -o static/data/swagger.json
printf '%s  static/data/swagger.json\n' \
    47f91c7d44de1ce56c02390fde14d13ca82060b3e74d018de8c1e4b86b27e264 | sha256sum -c -
go generate ./static
export CC
CC="$(xcc linux x86_64)"
export CGO_ENABLED=1
export PKG_CONFIG="${PWD}/scripts/pkg-config.sh"
rustlib="$(find_rustlib_path x86_64-unknown-linux-musl)"
build_date="$(date -u +'%Y-%m-%dT%H:%M:%SZ')"
go build -tags assets,sqlite_foreign_keys,sqlite_json,static_build,noasm \
    -buildmode=pie \
    -ldflags "-s -w -X main.version=2.9.1-ihv.1 -X main.commit=d4fa1941-ihv-881aae4a -X main.date=${build_date} -linkmode=external -extld=${CC} -extldflags '-fno-PIC -static-pie -Wl,-z,stack-size=8388608 -L${rustlib} -Wl,-lunwind'" \
    -o "${WORK_DIR}/influxd" ./cmd/influxd
readelf -l "${WORK_DIR}/influxd" >"${WORK_DIR}/elf-program-headers.txt"
readelf -d "${WORK_DIR}/influxd" >"${WORK_DIR}/elf-dynamic.txt"
if grep -q INTERP "${WORK_DIR}/elf-program-headers.txt" ||
    grep -q NEEDED "${WORK_DIR}/elf-dynamic.txt"; then
    echo 'The candidate requires a dynamic runtime library.' >&2
    exit 1
fi
"${WORK_DIR}/influxd" version | tee "${WORK_DIR}/version.txt"
grep -F '2.9.1-ihv.1' "${WORK_DIR}/version.txt"
go version -m "${WORK_DIR}/influxd" >"${WORK_DIR}/go-build-info.txt"

server_pid=''
cleanup() {
    if [[ -n "${server_pid}" ]]; then
        kill "${server_pid}" 2>/dev/null || true
        wait "${server_pid}" 2>/dev/null || true
    fi
}
trap cleanup EXIT
mkdir "${WORK_DIR}/preflight"
"${WORK_DIR}/influxd" \
    --bolt-path="${WORK_DIR}/preflight/influxd.bolt" \
    --sqlite-path="${WORK_DIR}/preflight/influxd.sqlite" \
    --engine-path="${WORK_DIR}/preflight/engine" \
    --http-bind-address=127.0.0.1:8099 >"${WORK_DIR}/server.log" 2>&1 &
server_pid=$!
ready=0
for _ in $(seq 1 60); do
    kill -0 "${server_pid}"
    if curl -fLsS --max-time 2 http://127.0.0.1:8099/ready >"${WORK_DIR}/ready.json"; then
        ready=1
        break
    fi
    sleep 1
done
[[ "${ready}" == 1 ]]
curl -fLsS --max-time 10 http://127.0.0.1:8099/health >"${WORK_DIR}/health.json"
grep -Eq '"status"[[:space:]]*:[[:space:]]*"pass"' "${WORK_DIR}/health.json"
grep -F '2.9.1-ihv.1' "${WORK_DIR}/health.json"
curl -fLsS --max-time 10 http://127.0.0.1:8099/ >"${WORK_DIR}/index.html"
cmp static/data/build/index.html "${WORK_DIR}/index.html"
asset_url="$(sed -n 's/.*<script[^>]*src="\([^" ]*\.js\)"[^>]*>.*/\1/p' static/data/build/index.html)"
[[ "${asset_url}" == /* && "${asset_url}" != //* && "${asset_url}" != *'..'* &&
    "${asset_url}" != *$'\n'* && "${asset_url}" != */._* ]]
asset="static/data/build/${asset_url#/}"
[[ -f "${asset}" ]]
curl -fLsS --max-time 10 "http://127.0.0.1:8099/${asset#static/data/build/}" \
    >"${WORK_DIR}/ui-sample.js"
cmp "${asset}" "${WORK_DIR}/ui-sample.js"
curl -fLsS --max-time 10 http://127.0.0.1:8099/api/v2/swagger.json >"${WORK_DIR}/swagger.json"
cmp static/data/swagger.json "${WORK_DIR}/swagger.json"
cleanup
server_pid=''

mkdir -p "${WORK_DIR}/overlay/usr/local/bin"
install -m 0755 "${WORK_DIR}/influxd" "${WORK_DIR}/overlay/usr/local/bin/influxd"
tar -czf "${WORK_DIR}/engine-layer.tar.gz" -C "${WORK_DIR}/overlay" usr
cd "${WORK_DIR}"
sha256sum engine-layer.tar.gz influxd version.txt go-build-info.txt \
    elf-program-headers.txt elf-dynamic.txt health.json ready.json index.html ui-sample.js \
    swagger.json >build-sha256.txt
cat build-sha256.txt
printf '%s\n' IHV_INFLUX_COMPLETE_BINARY_PREFLIGHT_PASS
