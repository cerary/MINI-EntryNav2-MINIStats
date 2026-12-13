#!/usr/bin/env python3
"""Cross-compile and offline-verify MiniStatsApp.tar for EntryNav2 using runtime.tar."""
import argparse
import hashlib
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from stats_app_resources import ROOT, generate

MINI_STATS_ROOT = ROOT.parent

# Regular OEM libraries extracted from runtime.tar strictly for offline link & symbol verification.
# Never shipped inside MiniStatsApp.tar.
OEM = {
    "libAppFramework.A.so": "opt/hmi/lib/libAppFramework.A.so",
    "libCoreFramework.A.so": "opt/hmi/lib/libCoreFramework.A.so",
    "libz.so.1": "lib/libz.so.1.2.8",
    "libstdc++.so.6": "lib/libstdc++.so.6.0.17",
    "libgcc_s.so.1": "lib/libgcc_s.so.1",
    "libpthread.so.0": "lib/libpthread-2.15.so",
    "libdl.so.2": "lib/libdl-2.15.so",
    "librt.so.1": "lib/librt-2.15.so",
    "libm.so.6": "lib/libm-2.15.so",
    "libc.so.6": "lib/libc-2.15.so",
}

SO = "libMiniStatsApp.so"
SCRIPTS = ["install.sh", "uninstall.sh"]


def need(ok: bool, why: str) -> None:
    if not ok:
        raise ValueError(why)


def stage(runtime_tar: Path, work: Path) -> None:
    with tarfile.open(runtime_tar) as t:
        for soname, member_name in OEM.items():
            m = t.getmember(member_name)
            need(m.isfile(), f"not a regular OEM library: {member_name}")
            (work / soname).write_bytes(t.extractfile(m).read())


def elf_tool() -> str:
    tool = os.environ.get("READELF") or shutil.which("llvm-readelf") or shutil.which("readelf")
    if not tool:
        ndk = Path.home() / "Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin/llvm-readelf"
        if ndk.exists():
            tool = str(ndk)
    if not tool:
        hb = next(iter(sorted(Path("/opt/homebrew/opt").glob("llvm*/bin/llvm-readelf"))), None)
        if hb:
            tool = str(hb)
    need(bool(tool), "set READELF to GNU readelf or llvm-readelf")
    return str(tool)


def ifs_tool() -> str:
    tool = os.environ.get("LLVM_IFS") or shutil.which("llvm-ifs")
    if not tool:
        cand = Path(elf_tool()).with_name("llvm-ifs")
        if cand.exists():
            tool = str(cand)
    if not tool:
        hb = next(iter(sorted(Path("/opt/homebrew/opt").glob("llvm*/bin/llvm-ifs"))), None)
        if hb:
            tool = str(hb)
    need(bool(tool), "set LLVM_IFS to llvm-ifs")
    return str(tool)


def zheaders(work: Path) -> Path:
    base = os.environ.get("ZLIB_INCLUDE")
    if not base:
        if sys.platform == "darwin":
            base = Path(subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()) / "usr/include"
        else:
            base = Path("/usr/include")
    hdr = work / "zinclude"
    hdr.mkdir(exist_ok=True)
    for n in ["zlib.h", "zconf.h"]:
        shutil.copyfile(Path(base) / n, hdr / n)
    return hdr


def deps(path: Path) -> list:
    out = subprocess.check_output([elf_tool(), "-dW", str(path)], text=True)
    need("RPATH" not in out and "RUNPATH" not in out, "unexpected RPATH/RUNPATH")
    return re.findall(r"\(NEEDED\).*?\[([^]]+)\]", out)


def symbols(path: Path) -> tuple:
    out = subprocess.check_output([elf_tool(), "--dyn-syms", "--wide", str(path)], text=True)
    imports = set()
    exports = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 8 or not parts[0][:-1].isdigit():
            continue
        _, _, _, _, bind, vis, ndx, name = parts[:8]
        if ndx == "UND" and bind != "WEAK":
            imports.add(name)
        elif ndx != "UND" and bind in ("GLOBAL", "WEAK") and vis in ("DEFAULT", "PROTECTED"):
            exports.add(name.replace("@@", "@"))
            if "@@" in name:
                exports.add(name.split("@")[0])
    return imports, exports


def verify_so(path: Path, work: Path) -> None:
    data = path.read_bytes()
    need(
        data[:7] == b"\x7fELF\x01\x01\x01" and struct.unpack_from("<HH", data, 16) == (3, 40),
        "not ARM ELF32 shared object",
    )
    flags = struct.unpack_from("<I", data, 36)[0]
    need(flags >> 24 == 5 and (flags & 0x600) == 0x400, "not EABI5 hard-float")

    needed = deps(path)
    need(
        set(needed) <= set(OEM)
        and {"libAppFramework.A.so", "libCoreFramework.A.so", "libz.so.1"} <= set(needed),
        f"unexpected NEEDED: {needed}",
    )
    # Zero CDS / MOST library dependencies inside HmiMain3D plugin!
    for forbidden in ("libvmost", "libcds"):
        need(not any(forbidden in n for n in needed), f"forbidden NEEDED in PluginApp: {needed}")

    uses, provides = symbols(path)
    need("pluginAppInfo" in provides, "missing exported pluginAppInfo")
    defs = set().union(*(symbols(work / n)[1] for n in needed))
    missing = uses - defs
    need(not missing, "missing strong versioned imports: " + str(sorted(missing)))
    need("_ZTVN3bmw8RunnableE" in defs, "Runnable dlsym target absent in OEM libs")
    print(
        f"{len(uses)} strong imports resolved ({sum('3bmw' in x for x in uses)} BMW), "
        f"Runnable vtable present; NEEDED: {', '.join(needed)}"
    )


def build_so(work: Path, gen_dir: Path) -> None:
    need((gen_dir / "stats_atlas.inc").exists(), f"missing {gen_dir / 'stats_atlas.inc'}")
    need((gen_dir / "topview_rgba.inc").exists(), f"missing {gen_dir / 'topview_rgba.inc'}")

    zig = os.environ.get("ZIG", "zig")
    common = ["-target", "arm-linux-gnueabihf.2.15", "-mcpu=cortex_a15+neon"]
    zhdr = zheaders(work)
    sources = ["stats_draw.cpp", "mini_stats_app.cpp"]
    objects = []
    for name in sources:
        src = ROOT / "src" / name
        obj = work / (src.stem + ".o")
        objects.append(str(obj))
        subprocess.run(
            [
                zig, "c++", *common,
                "-std=gnu++98", "-O2", "-Wall", "-Wextra", "-Werror",
                "-fPIC", "-g0", "-fno-exceptions", "-fno-rtti",
                "-fvisibility=hidden", "-fvisibility-inlines-hidden",
                "-Wno-builtin-macro-redefined",
                '-D__DATE__="Jan 01 1970"', '-D__TIME__="00:00:00"',
                "-I", str(ROOT / "src"),
                "-I", str(gen_dir),
                "-I", str(zhdr),
                "-c", str(src),
                "-o", str(obj),
            ],
            check=True,
        )

    ifs = ifs_tool()
    link = []
    for name in OEM:
        target = work / name
        if "Framework" in name:
            target = work / ("interface-" + name)
            subprocess.run(
                [
                    ifs, "--input-format=ELF", "--strip-undefined", "--strip-needed",
                    "--soname=" + name, "--output-elf=" + str(target), str(work / name),
                ],
                check=True,
            )
        link.append(str(target))

    subprocess.run(
        [
            zig, "cc", *common,
            "-nostdlib", "-shared",
            "-Wl,-soname," + SO,
            "-Wl,-z,defs",
            "-Wl,--allow-shlib-undefined",
            "-Wl,--as-needed",
            *objects, *link, "-lc",
            "-o", str(work / SO),
        ],
        check=True,
    )


def resources(work: Path) -> dict:
    res = work / "res_out"
    generate(res)
    return {p.name: p.read_bytes() for p in res.iterdir()}


def files_manifest(files: dict) -> bytes:
    return "".join(f"{len(files[k])} {k}\n" for k in sorted(files)).encode("utf-8")


def scripts() -> dict:
    return {n: (ROOT / "package" / n).read_bytes() for n in SCRIPTS}


def member_mode(name: str) -> int:
    return 0o755 if name in SCRIPTS + [SO] else 0o644


def pack(path: Path, files: dict) -> None:
    all_files = {**files, "FILES": files_manifest(files), **scripts()}
    with tarfile.open(path, "w", format=tarfile.USTAR_FORMAT) as t:
        for name, data in sorted(all_files.items()):
            m = tarfile.TarInfo("MiniStatsApp/" + name)
            m.mode = member_mode(name)
            m.size = len(data)
            t.addfile(m, io.BytesIO(data))


def verify_tar(path: Path, work: Path, expected: dict) -> None:
    with tarfile.open(path) as t:
        files = {}
        wanted = set(expected) | {SO, "FILES", *SCRIPTS}
        for m in t:
            name = m.name.removeprefix("MiniStatsApp/")
            need(
                m.isfile()
                and name in wanted
                and m.name == "MiniStatsApp/" + name
                and name not in files
                and m.mode == member_mode(name),
                f"unexpected member/mode: {m.name}",
            )
            files[name] = t.extractfile(m).read()
        need(files.keys() == wanted, "incomplete package")
    for n, b in {**expected, **scripts()}.items():
        need(files[n] == b, "stale or incorrect member: " + n)
    need(files["FILES"] == files_manifest({**expected, SO: files[SO]}), "FILES mismatch")
    need(files[SO] == (work / SO).read_bytes(), "binary differs from current build")
    (work / "audit.so").write_bytes(files[SO])
    verify_so(work / "audit.so", work)
    print(hashlib.sha256(path.read_bytes()).hexdigest(), path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "verify"])
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--gen-dir", type=Path, default=MINI_STATS_ROOT / "build" / "gen")
    parser.add_argument("--package", type=Path, default=MINI_STATS_ROOT / "build" / "MiniStatsApp.tar")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        stage(args.runtime, work)
        expected = resources(work)
        build_so(work, args.gen_dir)
        if args.command == "build":
            args.package.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=args.package.parent) as staging:
                archive = Path(staging) / args.package.name
                pack(archive, {**expected, SO: (work / SO).read_bytes()})
                verify_tar(archive, work, expected)
                os.replace(archive, args.package)
            print("Published:", args.package)
        else:
            verify_tar(args.package, work, expected)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, tarfile.TarError, subprocess.CalledProcessError) as exc:
        sys.exit(f"FAIL: {exc}")
