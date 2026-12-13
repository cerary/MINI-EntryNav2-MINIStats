#!/usr/bin/env python3
"""Generate C++98 glyph atlas (stats_atlas.inc) and scaled OEM F56 topview (topview_rgba.inc).

- Verifies every single glyph against an unmapped PUA codepoint (\ue000) to guarantee ZERO .notdef tofu boxes.
- Extracts OEM topview.png from runtime.tar into build/gen/ only (never committed to public source trees).
"""
import argparse
import io
import tarfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

DEFAULT_FONT = "/System/Library/Fonts/STHeiti Medium.ttc"
DEFAULT_FONT_INDEX = 1  # Heiti SC

ASCII_ALL = "".join(chr(c) for c in range(32, 127))

# Exhaustive character set across all 4 MINI Stats pages (Plan B) + live/offline/error states
CN_COMMON = (
    "机舱核心燃油排放全车清码与控制实时刷新退出自动停包按需拉取档案年检前请勿"
    "选中模块查看明细或挂挡并熄火通电运行中离线未连接等待数据后台服务已停用"
    "涡轮相对增压绝压大气压力高压直喷油轨电瓶电压发电机充电正常高负荷供电稳定"
    "静态供电可安全清码温度空燃比冷却液点火提前角进气修正三元催化负荷适配汽油标号"
    "在线活跃历史旋钮顶栏按确认切页直达无故障需关注整车熄火屏蔽"
    "氧传感目标前宽域后电压喷油速率排气质量流量碳罐吹扫占空比节气门油门实际基准扭矩内部摩擦损耗"
    "状态亮灯熄灭支持项全部就绪满足要求失火监测系统综合部件器加热进底层记录"
    "里程本次启动时长暖机次供应商变速箱硬件号爱信车身稳定域控制组合仪表主机"
    "体检完成总耗时进入单详情重新扫描约秒条已确认仅位常规通信点入处理无需"
    "原生列表通道开启关闭首页车模视图俯视实车导出快照临时文件"
    "互锁检测已解锁允许已锁定禁止传感器车辆静止请先空闲延迟"
    "最近操作回执保护未执行仅支持二级确认会话超时不盲目重发遇退避重试后必复读"
    "成功失败被拒刷写态移动错误令牌过期"
    "键台设置选择待查残留通过亮起故障电池温水排喷总计单独检查端断开模拟演示"
    "占用正在清除复查不支持超出范围限制偏低高冷暖热隐藏刷写停车异常无效"
    "个于余共其厂告响尚序当意换方有校此法消纯至触警诊询转较顺验？"
    "·•返暂—°λ✓✕▸●()（）/:+-%,.[]|…、：，。"
)

# Font sizes strictly matching the full-canvas large-typography 1280x480 layout
SIZE_SPEC = {
    14: ASCII_ALL + CN_COMMON,
    15: ASCII_ALL + CN_COMMON,
    16: ASCII_ALL + CN_COMMON,
    17: ASCII_ALL + CN_COMMON,
    18: ASCII_ALL + CN_COMMON,
    20: ASCII_ALL + CN_COMMON,
    22: ASCII_ALL + CN_COMMON,
    26: ASCII_ALL + "°λ—·",
    33: ASCII_ALL + "°λ—·",
    38: ASCII_ALL + "°λ—·",
}

FALLBACK_FONTS = [
    ("/System/Library/Fonts/Apple Symbols.ttf", 0),
    ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", 0),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
]


def mask_bytes(font: ImageFont.FreeTypeFont, ch: str) -> bytes:
    return bytes(font.getmask(ch))


def build_atlas(font_path: str, font_idx: int, out_path: Path) -> None:
    rows = []
    data = []
    fallbacks = [(fp, fi) for fp, fi in FALLBACK_FONTS if Path(fp).exists()]

    for sz in sorted(SIZE_SPEC):
        primary_1x = ImageFont.truetype(font_path, sz, index=font_idx)
        primary_4x = ImageFont.truetype(font_path, sz * 4, index=font_idx)
        primary_nd = mask_bytes(primary_4x, "\ue000")

        fb_loaded = []
        for fp, fi in fallbacks:
            f1 = ImageFont.truetype(fp, sz, index=fi)
            f4 = ImageFont.truetype(fp, sz * 4, index=fi)
            fb_loaded.append((f1, f4, mask_bytes(f4, "\ue000"), fp))

        chars = sorted(set(SIZE_SPEC[sz]))
        for ch in chars:
            use_1x, use_4x = primary_1x, primary_4x
            if ch != " " and primary_nd and mask_bytes(primary_4x, ch) == primary_nd:
                found = False
                for f1, f4, nd, _ in fb_loaded:
                    if mask_bytes(f4, ch) != nd:
                        use_1x, use_4x = f1, f4
                        found = True
                        break
                if not found:
                    raise RuntimeError(
                        f"Missing glyph (matches .notdef) for U+{ord(ch):04X} ({ch!r}) at size {sz}"
                    )

            im = Image.new("L", (sz * 8, sz * 8), 0)
            d = ImageDraw.Draw(im)
            stroke = max(1, round(sz * 0.08)) if (sz >= 26 or (sz == 22 and ord(ch) < 128)) else 0
            d.text(
                (sz * 2, sz * 4 + round(sz * 1.44)),
                ch,
                font=use_4x,
                fill=255,
                anchor="ls",
                stroke_width=stroke,
                stroke_fill=255,
            )
            im = im.resize((sz * 2, sz * 2), Image.Resampling.LANCZOS)
            box = im.getbbox()
            raw_adv = use_1x.getlength(ch)
            if ch == "°":
                scale_adv = 0.54 if sz <= 15 else 0.64
                adv = max(4, round(raw_adv * scale_adv))
            elif ch == "·":
                adv = max(4, round(raw_adv * 0.46))
            else:
                adv = max(1, round(raw_adv))
            start = len(data)
            if box:
                sub = im.crop(box)
                w, h = sub.size
                if ch == "·":
                    x = (adv - w) // 2
                elif ch == "°":
                    x = max(0, (adv - w) // 2)
                else:
                    x = box[0] - round(sz * 0.5)
                y = box[1] - sz
                px = [round(v / 17.0) for v in sub.tobytes()]
                if len(px) & 1:
                    px.append(0)
                for i in range(0, len(px), 2):
                    data.append(((px[i] & 0xF) << 4) | (px[i + 1] & 0xF))
            else:
                w = h = x = y = 0
            rows.append((ord(ch), sz, w, h, x, y, adv, start))

    lines = [
        "// Auto-generated by make_assets.py (4-bit alpha glyph atlas, zero .notdef verified).",
        "static const unsigned char kAtlasCov[] = {",
    ]
    for i in range(0, len(data), 32):
        lines.append(",".join(str(b) for b in data[i : i + 32]) + ",")
    lines.append("};")
    lines.append("static const Glyph kAtlasGlyphs[] = {")
    for r in rows:
        lines.append("{" + ",".join(str(x) for x in r) + "},")
    lines.append("};")
    lines.append(f"static const int kAtlasGlyphCount = {len(rows)};")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Generated {out_path}: {len(rows)} glyphs, {len(data)} bytes coverage (0 .notdef)")


def build_topview(runtime_tar: Path, out_path: Path, target_h: int = 176) -> None:
    member_name = "opt/hmi/data/ro/mini/widgetasset/vehicles/F56/vehicle2D/bitmaps/topview.png"
    with tarfile.open(runtime_tar, "r") as tf:
        raw = tf.extractfile(tf.getmember(member_name)).read()
    im = Image.open(io.BytesIO(raw)).convert("RGBA")
    ow, oh = im.size
    tw = max(1, round(target_h * (ow / float(oh))))
    im = im.resize((tw, target_h), Image.Resampling.LANCZOS)
    px = im.tobytes()

    lines = [
        "// Auto-generated locally from OEM runtime.tar topview.png (NEVER commit to public repos).",
        f"static const int kTopviewW = {tw};",
        f"static const int kTopviewH = {target_h};",
        "static const unsigned char kTopviewRGBA[] = {",
    ]
    for i in range(0, len(px), 24):
        lines.append(",".join(str(b) for b in px[i : i + 24]) + ",")
    lines.append("};")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Generated {out_path}: {tw}x{target_h} RGBA ({len(px)} bytes)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", default=DEFAULT_FONT)
    ap.add_argument("--font-index", type=int, default=DEFAULT_FONT_INDEX)
    ap.add_argument("--runtime", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    build_atlas(args.font, args.font_index, args.out_dir / "stats_atlas.inc")
    build_topview(args.runtime, args.out_dir / "topview_rgba.inc", target_h=176)


if __name__ == "__main__":
    main()
