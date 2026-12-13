#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
OUT_DIR="$ROOT/build"
GEN_DIR="$OUT_DIR/gen"
RUNTIME_TAR="${RUNTIME_TAR:-$ROOT/../runtime.tar}"
RUNTIME_LIB="${RUNTIME_LIB:-$ROOT/../runtime/usr/local/lib}"
LINK_DIR="${LINK_DIR:-${TMPDIR:-/tmp}/mini-stats-link}"
HOST_WORKER="${TMPDIR:-/tmp}/mini_stats_worker_host_$$"
HOST_APP_TEST="${TMPDIR:-/tmp}/test_stats_app_host_$$"
PIL_PYTHON="${PIL_PYTHON:-python3}"

READELF="${READELF:-$(command -v llvm-readelf || true)}"
if [ -z "$READELF" ] && [ -x "$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin/llvm-readelf" ]; then
  READELF="$HOME/Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin/llvm-readelf"
fi

WPID=""
MOCK_SOCK="/tmp/mini_stats_smoke_$$.sock"
MOCK_EXP="/tmp/mini_stats_smoke_$$.txt"
cleanup() {
  if [ -n "$WPID" ]; then
    kill "$WPID" 2>/dev/null || true
    wait "$WPID" 2>/dev/null || true
  fi
  rm -f "$HOST_WORKER" "$HOST_APP_TEST" "$MOCK_SOCK" "$MOCK_EXP"
}
trap cleanup EXIT

echo "[1/7] Stage 1: Running C host unit tests (-Wall -Wextra -Werror)..."
cc -Wall -Wextra -Werror -O2 -I"$ROOT/include" \
  "$ROOT/tests/test_stats_worker.c" \
  "$ROOT/src/stats_proto.c" \
  "$ROOT/src/stats_state.c" \
  "$ROOT/src/stats_ipc.c" \
  -lm -lpthread -o "${TMPDIR:-/tmp}/test_stats_worker_host_$$"
"${TMPDIR:-/tmp}/test_stats_worker_host_$$"
rm -f "${TMPDIR:-/tmp}/test_stats_worker_host_$$"

echo "[2/7] Stage 1: Running host mock daemon + --ctl end-to-end smoke test..."
cc -Wall -Wextra -Werror -O2 -DSTATS_NO_VMOST -I"$ROOT/include" \
  "$ROOT/src/mini_stats_worker.c" \
  "$ROOT/src/stats_proto.c" \
  "$ROOT/src/stats_state.c" \
  "$ROOT/src/stats_ipc.c" \
  -lm -o "$HOST_WORKER"

"$HOST_WORKER" --socket "$MOCK_SOCK" --export "$MOCK_EXP" --mock ign_off >/dev/null &
WPID=$!
sleep 0.25

"$HOST_WORKER" --help | grep -q -- '--ctl'
[ "$("$HOST_WORKER" --socket "$MOCK_SOCK" --ctl "PING")" = "PONG" ]
"$HOST_WORKER" --socket "$MOCK_SOCK" --ctl "SET_PAGE 3" | grep -q "OK PAGE=3"
TOK="$("$HOST_WORKER" --socket "$MOCK_SOCK" --ctl "CLEAR_PREPARE 0x18" | sed -n 's/^OK TOKEN=\([0-9A-F]*\) .*/\1/p')"
[ -n "$TOK" ]
"$HOST_WORKER" --socket "$MOCK_SOCK" --ctl "CLEAR_CONFIRM 0x18 $TOK" | grep -q "OK CLEARED ECU=0x18 BEFORE=1 AFTER=0"
"$HOST_WORKER" --socket "$MOCK_SOCK" --ctl "EXPORT_RAM" | grep -q "OK PATH=$MOCK_EXP"
[ -s "$MOCK_EXP" ]
kill "$WPID" 2>/dev/null || true
wait "$WPID" 2>/dev/null || true
WPID=""
rm -f "$MOCK_SOCK" "$MOCK_EXP"
echo "  [PASS] host mock daemon + --ctl + two-step clear-DTC smoke test"

if [ ! -f "$RUNTIME_LIB/libvmostclient.so.1.6.0" ] || [ ! -f "$RUNTIME_LIB/libvmost.so.1.6.0" ]; then
  echo "ERROR: Missing EntryNav2 vmost libraries under RUNTIME_LIB=$RUNTIME_LIB" >&2
  exit 1
fi

mkdir -p "$OUT_DIR" "$GEN_DIR" "$LINK_DIR"
cp -f "$RUNTIME_LIB/libvmostclient.so.1.6.0" "$LINK_DIR/libvmostclient.so.1"
ln -sf "libvmostclient.so.1" "$LINK_DIR/libvmostclient.so"
cp -f "$RUNTIME_LIB/libvmost.so.1.6.0" "$LINK_DIR/libvmost.so.1"
ln -sf "libvmost.so.1" "$LINK_DIR/libvmost.so"

echo "[3/7] Stage 1: Cross-compiling ARMv7 hard-float mini_stats_worker (glibc 2.15)..."
zig cc \
  -target arm-linux-gnueabihf.2.15 \
  -mcpu=cortex_a15+neon \
  -O2 -Wall -Wextra -Werror \
  -I"$ROOT/include" \
  "$ROOT/src/mini_stats_worker.c" \
  "$ROOT/src/stats_proto.c" \
  "$ROOT/src/stats_state.c" \
  "$ROOT/src/stats_ipc.c" \
  -L"$LINK_DIR" -lvmostclient -lvmost -lm \
  -Wl,-rpath,/usr/local/lib \
  -Wl,--allow-shlib-undefined \
  -o "$OUT_DIR/mini_stats_worker"

python3 "$ROOT/tests/check_worker_safety.py" "$OUT_DIR/mini_stats_worker"
file "$OUT_DIR/mini_stats_worker"
if [ -n "$READELF" ] && [ -x "$READELF" ]; then
  "$READELF" -h -d --version-info "$OUT_DIR/mini_stats_worker" | grep -E "Machine:|Flags:|NEEDED|Name: GLIBC" | head -n 30
fi

echo "[4/7] Stage 2: Checking generated atlas & topview assets..."
if [ ! -f "$GEN_DIR/stats_atlas.inc" ] || [ ! -f "$GEN_DIR/topview_rgba.inc" ] || [ "$ROOT/plugin-app/res/make_assets.py" -nt "$GEN_DIR/stats_atlas.inc" ]; then
  if [ ! -x "$PIL_PYTHON" ]; then
    echo "ERROR: Missing generated assets under $GEN_DIR and PIL_PYTHON=$PIL_PYTHON is unavailable" >&2
    exit 1
  fi
  "$PIL_PYTHON" "$ROOT/plugin-app/res/make_assets.py" --runtime "$RUNTIME_TAR" --out-dir "$GEN_DIR"
else
  echo "  Using existing $GEN_DIR/stats_atlas.inc and topview_rgba.inc"
fi

echo "[5/7] Stage 2: Running C++98 PluginApp host tests (-Wall -Wextra -Werror -fno-exceptions -fno-rtti)..."
c++ -std=gnu++98 -Wall -Wextra -Werror -O2 -fno-exceptions -fno-rtti \
  -I"$ROOT/plugin-app/src" -I"$GEN_DIR" \
  "$ROOT/plugin-app/tests/test_stats_app_host.cpp" \
  "$ROOT/plugin-app/src/stats_draw.cpp" \
  -lz -lpthread -lm -o "$HOST_APP_TEST"
"$HOST_APP_TEST" "$HOST_WORKER"

echo "[6/7] Stage 2: Cross-compiling ARMv7 libMiniStatsApp.so & packing MiniStatsApp.tar..."
python3 "$ROOT/plugin-app/toolchain/stats_app_arm.py" build \
  --runtime "$RUNTIME_TAR" \
  --gen-dir "$GEN_DIR" \
  --package "$OUT_DIR/MiniStatsApp.tar"

echo "[7/7] Stage 2: Running RHMI XML / resource / fake-root install & uninstall tests..."
python3 "$ROOT/plugin-app/tests/test_stats_app_resources.py"

echo ""
echo "=== BUILD ARTIFACTS (SHA-256) ==="
shasum -a 256 "$OUT_DIR/mini_stats_worker" "$OUT_DIR/MiniStatsApp.tar"
