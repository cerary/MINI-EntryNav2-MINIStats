#!/bin/sh
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# RAM-only trial launcher for mini_stats_worker (writes ONLY to /tmp and /run;
# never touches the read-only root filesystem, reverts completely on reboot).
set -eu

say() { echo "try-ram: $*"; }
die() { echo "try-ram: ERROR: $*" >&2; exit 1; }

case "$0" in
*/*) HERE=${0%/*} ;;
*)   HERE=. ;;
esac
HERE=$(cd "$HERE" && pwd)

BIN_DIR="$HERE"
[ -f "$HERE/build/mini_stats_worker" ] && BIN_DIR="$HERE/build"
[ -f "$HERE/../build/mini_stats_worker" ] && [ ! -f "$BIN_DIR/mini_stats_worker" ] && BIN_DIR="$HERE/../build"
SYS_DIR="$HERE/systemd"
[ -d "$HERE/../systemd" ] && [ ! -d "$SYS_DIR" ] && SYS_DIR="$HERE/../systemd"

[ -f "$BIN_DIR/mini_stats_worker" ] || die "missing $BIN_DIR/mini_stats_worker"
[ -f "$SYS_DIR/mini-stats-worker.service" ] || die "missing $SYS_DIR/mini-stats-worker.service"

if [ -x /lib/ld-linux-armhf.so.3 ]; then
    missing=$(LD_TRACE_LOADED_OBJECTS=1 LD_WARN=yes LD_BIND_NOW=yes \
        LD_LIBRARY_PATH=/usr/local/lib:/usr/lib:/lib \
        /lib/ld-linux-armhf.so.3 "$BIN_DIR/mini_stats_worker" 2>&1 | grep -E 'not found|undefined symbol' || true)
    [ -z "$missing" ] || die "head unit libraries incompatible:\n$missing"
fi

say "staging mini_stats_worker into /tmp (RAM only)..."
cp "$BIN_DIR/mini_stats_worker" /tmp/mini_stats_worker
chmod 0755 /tmp/mini_stats_worker

say "installing RAM-only systemd unit under /run/systemd/system..."
mkdir -p /run/systemd/system
cp "$SYS_DIR/mini-stats-worker.service" /run/systemd/system/mini-stats-worker.service
systemctl daemon-reload
systemctl restart mini-stats-worker.service

i=0
while [ "$i" -lt 20 ] && [ ! -S /tmp/mini_stats.sock ]; do
    sleep 1
    i=$((i + 1))
done
[ -S /tmp/mini_stats.sock ] || die "mini_stats_worker did not create /tmp/mini_stats.sock"

/tmp/mini_stats_worker --ctl "PING" | grep -q "PONG" || die "worker PING check failed"
say "RAM-only mini_stats_worker is active (idle: 0 MOST tx until MiniStatsApp is opened)."
say "Nothing was written to flash; rebooting restores stock behavior completely."
