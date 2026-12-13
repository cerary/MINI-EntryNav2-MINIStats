#!/usr/bin/env python3
"""Static safety audit for mini_stats_worker sources and ARMv7 binary."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
INC_DIR = ROOT / "include"

FORBIDDEN_STRINGS = [
    "vmostDebugFilterOpen",
    "remount,rw",
    "iptables",
    "DEBUG_MODE_OFF",
    "fopen(",
    "/etc/firewall",
    "/opt/hmi",
]

errors = []
for p in sorted(list(SRC_DIR.glob("*.c")) + list(INC_DIR.glob("*.h"))):
    txt = p.read_text(encoding="utf-8", errors="ignore")
    for bad in FORBIDDEN_STRINGS:
        if bad in txt:
            errors.append(f"{p.name}: forbidden pattern '{bad}'")

if len(sys.argv) > 1:
    bin_path = pathlib.Path(sys.argv[1])
    if not bin_path.is_file():
        errors.append(f"missing binary: {bin_path}")
    else:
        data = bin_path.read_bytes()
        for bad in (b"vmostDebugFilterOpen", b"remount,rw", b"/etc/firewall"):
            if bad in data:
                errors.append(f"{bin_path.name}: forbidden binary string {bad!r}")

if errors:
    for e in errors:
        print("SAFETY FAIL:", e, file=sys.stderr)
    sys.exit(1)

print("check_worker_safety: PASS (zero forbidden calls, zero rootfs writes, zero debug-filter hooks)")
