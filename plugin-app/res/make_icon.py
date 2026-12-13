#!/usr/bin/env python3
"""Generate 6x supersampled monochrome 63x54 RGBA icons for MiniStatsApp.

Styled to match CarPlay HUD (57001.png) and JCW Gauge (56001.png) OEM minimalist
white-on-transparent line-art aesthetic (pure #FFFFFF strokes, zero outer box/border,
zero fill/glow):
  - 58001 (row_icon_63x54.png): App entry icon — ECG pulse above 3 flush telemetry pills
  - 58011 (tb_engine_63x54.png): Toolbar Page 1 — Diagnostic ECG pulse waveform
  - 58012 (tb_fuel_63x54.png): Toolbar Page 2 — Minimalist fuel droplet
  - 58013 (tb_ecu_63x54.png): Toolbar Page 3 — 2x3 ECU module grid
  - 58014 (tb_clear_63x54.png): Toolbar Page 4 — Safety shield + checkmark
  - 58015 (tb_console_63x54.png): Toolbar Console — 3 control sliders
"""
import math
import struct
import zlib
from pathlib import Path
from typing import Callable


def write_png_rgba(path: Path, width: int, height: int, pixels: bytearray) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(pixels[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def _dist_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _dist_polyline(px: float, py: float, pts: list) -> float:
    best = 1e9
    for i in range(len(pts) - 1):
        d = _dist_seg(px, py, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
        if d < best:
            best = d
    return best


def _dist_ring(px: float, py: float, cx: float, cy: float, r: float) -> float:
    return abs(math.hypot(px - cx, py - cy) - r)


def _render_mask_63x54(out_path: Path, hit_fn: Callable[[float, float], bool]) -> None:
    w, h = 63, 54
    ss = 6
    sw, sh = w * ss, h * ss
    alpha_hi = bytearray(sw * sh)

    for sy in range(sh):
        y = (sy + 0.5) / ss
        row = sy * sw
        for sx in range(sw):
            x = (sx + 0.5) / ss
            if hit_fn(x, y):
                alpha_hi[row + sx] = 255

    # Box-filter downsample 6x6 -> 1x1 (pure monochrome #FFFFFF with anti-aliased alpha)
    out = bytearray(w * h * 4)
    n = ss * ss
    for y in range(h):
        for x in range(w):
            sa = 0
            for dy in range(ss):
                rbase = (y * ss + dy) * sw + x * ss
                for dx in range(ss):
                    sa += alpha_hi[rbase + dx]
            oa = int(round(sa / n))
            oidx = (y * w + x) * 4
            if oa > 0:
                out[oidx + 0] = 255
                out[oidx + 1] = 255
                out[oidx + 2] = 255
                out[oidx + 3] = oa

    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_png_rgba(out_path, w, h, out)


def build_icon(out_path: Path) -> None:
    # Approved Plan A entry icon (58001.png): ECG pulse + 3 widened flush telemetry pills
    pulse_pts = [
        (10.5, 23.0),
        (18.5, 23.0),
        (23.3, 10.0),
        (29.8, 32.8),
        (36.0, 14.8),
        (40.8, 23.0),
        (52.5, 23.0),
    ]
    pill_y = 40.0
    pills = [
        ((10.5, pill_y), (20.5, pill_y)),
        ((26.5, pill_y), (36.5, pill_y)),
        ((42.5, pill_y), (52.5, pill_y)),
    ]
    stroke_half_w = 1.45

    def hit(x: float, y: float) -> bool:
        return _dist_polyline(x, y, pulse_pts) <= stroke_half_w or any(
            _dist_seg(x, y, a[0], a[1], b[0], b[1]) <= stroke_half_w for a, b in pills
        )

    _render_mask_63x54(out_path, hit)


def build_tb_engine(out_path: Path) -> None:
    # 58011.png: Page 1 (1 机舱核心) — Centered bold ECG vitals waveform
    pulse_pts = [
        (10.5, 27.5),
        (18.8, 27.5),
        (23.8, 12.0),
        (30.2, 41.5),
        (36.5, 17.5),
        (41.5, 27.5),
        (52.5, 27.5),
    ]
    sw = 1.65

    def hit(x: float, y: float) -> bool:
        return _dist_polyline(x, y, pulse_pts) <= sw

    _render_mask_63x54(out_path, hit)


def build_tb_fuel(out_path: Path) -> None:
    # 58012.png: Page 2 (2 燃油 · 排放) — Clean wide-belly fuel droplet (no smudgy micro-arc at 1x)
    cx, cy, r = 31.5, 30.8, 13.0
    apex_y = 9.5
    dy_apex = cy - apex_y
    sin_t = r / dy_apex
    cos_t = math.sqrt(max(0.0, 1.0 - sin_t * sin_t))
    tx_off = r * cos_t
    ty = cy - r * sin_t
    left_tan = (cx - tx_off, ty)
    right_tan = (cx + tx_off, ty)
    apex = (cx, apex_y)
    sw = 1.60

    def hit(x: float, y: float) -> bool:
        if _dist_seg(x, y, apex[0], apex[1], left_tan[0], left_tan[1]) <= sw:
            return True
        if _dist_seg(x, y, apex[0], apex[1], right_tan[0], right_tan[1]) <= sw:
            return True
        if y >= ty - 0.2 and _dist_ring(x, y, cx, cy, r) <= sw:
            return True
        return False

    _render_mask_63x54(out_path, hit)


def build_tb_ecu(out_path: Path) -> None:
    # 58013.png: Page 3 (3 全车 6 ECU) — Crisp 2x3 horizontal ECU module grid
    xs = [(12.5, 21.5), (27.0, 36.0), (41.5, 50.5)]
    ys = [18.5, 35.5]
    hw, hh, rad = 4.6, 4.2, 1.8
    sw = 1.25

    def dist_rrect(px: float, py: float, cx: float, cy: float) -> float:
        qx = abs(px - cx) - (hw - rad)
        qy = abs(py - cy) - (hh - rad)
        out_d = math.hypot(max(qx, 0.0), max(qy, 0.0))
        in_d = min(max(qx, qy), 0.0)
        return abs((out_d + in_d) - rad)

    centers = [((a + b) * 0.5, yc) for yc in ys for a, b in xs]

    def hit(x: float, y: float) -> bool:
        for cx, cy in centers:
            if dist_rrect(x, y, cx, cy) <= sw:
                return True
        return False

    _render_mask_63x54(out_path, hit)


def build_tb_clear(out_path: Path) -> None:
    # 58014.png: Page 4 (4 清码与控制) — Minimalist safety shield + inner checkmark
    # Shield outline polyline (smooth polygonal contour centered at x=31.5)
    shield = [
        (31.5, 10.5),
        (45.5, 15.0),
        (45.5, 25.5),
        (43.8, 32.5),
        (39.2, 38.2),
        (31.5, 43.2),
        (23.8, 38.2),
        (19.2, 32.5),
        (17.5, 25.5),
        (17.5, 15.0),
        (31.5, 10.5),
    ]
    check = [
        (24.5, 26.8),
        (29.5, 31.8),
        (38.8, 21.2),
    ]
    sw_outer = 1.50
    sw_inner = 1.55

    def hit(x: float, y: float) -> bool:
        return (
            _dist_polyline(x, y, shield) <= sw_outer
            or _dist_polyline(x, y, check) <= sw_inner
        )

    _render_mask_63x54(out_path, hit)


def build_tb_console(out_path: Path) -> None:
    # 58015.png: Control Console (操作台 / 清码与设置) — 3 horizontal slider tracks with crisp open knobs
    rows = [
        (14.5, 23.0),
        (27.0, 39.5),
        (39.5, 28.0),
    ]
    x_l, x_r = 12.5, 50.5
    knob_r = 4.1
    sw = 1.40

    def hit(x: float, y: float) -> bool:
        for ry, kx in rows:
            d_knob = math.hypot(x - kx, y - ry)
            if abs(d_knob - knob_r) <= sw:
                return True
            # Track line breaks cleanly outside knob ring
            if d_knob > knob_r + 0.3:
                if _dist_seg(x, y, x_l, ry, kx - knob_r, ry) <= sw:
                    return True
                if _dist_seg(x, y, kx + knob_r, ry, x_r, ry) <= sw:
                    return True
        return False

    _render_mask_63x54(out_path, hit)


def build_all(res_dir: Path) -> None:
    build_icon(res_dir / "row_icon_63x54.png")
    build_tb_engine(res_dir / "tb_engine_63x54.png")
    build_tb_fuel(res_dir / "tb_fuel_63x54.png")
    build_tb_ecu(res_dir / "tb_ecu_63x54.png")
    build_tb_clear(res_dir / "tb_clear_63x54.png")
    build_tb_console(res_dir / "tb_console_63x54.png")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        out = Path(sys.argv[1])
        build_icon(out)
        print(f"Generated {out} (63x54)")
    else:
        res_dir = Path(__file__).resolve().parent
        build_all(res_dir)
        print(f"Generated all 6 icons (63x54) in {res_dir}")
