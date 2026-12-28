#!/usr/bin/env python3
"""Generate upload-ready preview images for the SHIROKO NEO watchface.

Platform requirements (see user screenshot):
  * watchface preview upload : 230 x 328
  * AOD preview upload       : 230 x 328 (optional)
  * watchface binary         : .bin

Because the watchface has two backgrounds (黑袜 / 白袜), this script produces:
  * exact 230x328 single-background previews (black / white)
  * exact 230x328 combined poster showing BOTH backgrounds at once
  * multiple-size versions (2x / 3x of 230x328) for both single and combined
  * pure side-by-side diptychs 460x328 (2x width) and 920x656 (4x area)
  * AOD previews at 230x328, 460x656 (2x) and 690x984 (3x)
  * a copy of the vertical watchface binary in the same upload folder

All images are rendered from the current assets/preview_black.png,
assets/preview_white.png and assets/preview_aod.png (vertical time + white AOD).
"""
from __future__ import annotations

import shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
UPLOAD = ROOT / "upload"
DIST = ROOT.parent / "dist"

BASE_W, BASE_H = 230, 328
BG = (8, 14, 30)
TITLE_COLOR = (240, 248, 255)
LABEL_COLOR = (214, 234, 252)


def load_font(size: int):
    for p in (
        Path("/tmp/fonts/MiSans-Demibold.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ):
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size)
            except Exception:
                continue
    return ImageFont.load_default()


def fit_screen(src: Path, w: int, h: int) -> Image.Image:
    return Image.open(src).convert("RGB").resize((w, h), Image.LANCZOS)


def rounded_paste(canvas: Image.Image, im: Image.Image, xy, radius: int, shadow: bool = True):
    """Paste im onto canvas with rounded corners + soft shadow."""
    x, y = xy
    w, h = im.size
    if shadow:
        pad = 14
        sh = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.rounded_rectangle((pad, pad + 4, pad + w, pad + h + 4), radius=radius, fill=(0, 4, 14, 150))
        sh = sh.filter(ImageFilter.GaussianBlur(7))
        canvas.alpha_composite(sh, (x - pad, y - pad))
    mask = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), radius=radius * 4, fill=255)
    mask = mask.resize((w, h), Image.LANCZOS)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.paste(im.convert("RGBA"), (0, 0))
    layer.putalpha(mask)
    canvas.alpha_composite(layer, (x, y))


def make_both_poster(scale: int) -> Image.Image:
    """Poster showing both backgrounds (黑袜 / 白袜) at 230x328 * scale."""
    w, h = BASE_W * scale, BASE_H * scale
    canvas = Image.new("RGBA", (w, h), BG + (255,))
    d = ImageDraw.Draw(canvas)

    # title
    f_title = load_font(16 * scale)
    title = "白子 NEO"
    bb = d.textbbox((0, 0), title, font=f_title)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    title_top = 54 * scale
    d.text(((w - tw) // 2 - bb[0], title_top - bb[1]), title, font=f_title, fill=TITLE_COLOR)

    # two full-aspect panels side by side: 108x154 each, gap 6, margins 4 (base scale)
    panel_w, panel_h = 108 * scale, 154 * scale
    gap = 6 * scale
    margin = (w - (panel_w * 2 + gap)) // 2
    panel_y = 82 * scale
    left_im = fit_screen(ASSETS / "preview_black.png", panel_w, panel_h)
    right_im = fit_screen(ASSETS / "preview_white.png", panel_w, panel_h)
    rounded_paste(canvas, left_im, (margin, panel_y), radius=5 * scale)
    rounded_paste(canvas, right_im, (margin + panel_w + gap, panel_y), radius=5 * scale)

    # labels
    f_label = load_font(12 * scale)
    label_y = 244 * scale
    for label, cx in (("黑袜", margin + panel_w // 2), ("白袜", margin + panel_w + gap + panel_w // 2)):
        bb = d.textbbox((0, 0), label, font=f_label)
        lw, lh = bb[2] - bb[0], bb[3] - bb[1]
        d.text((cx - lw // 2 - bb[0], label_y - bb[1]), label, font=f_label, fill=LABEL_COLOR)

    return canvas.convert("RGB")


def main():
    UPLOAD.mkdir(parents=True, exist_ok=True)
    # clean old generated upload files (keep folder deterministic)
    for p in UPLOAD.glob("*"):
        if p.is_file():
            p.unlink()

    src_black = ASSETS / "preview_black.png"
    src_white = ASSETS / "preview_white.png"
    src_aod = ASSETS / "preview_aod.png"
    for p in (src_black, src_white, src_aod):
        if not p.exists():
            raise SystemExit(f"missing {p}; run make_assets.py first")

    # 1) single-style previews at exact 230x328 and 2x / 3x multiples
    for key, src in (("black", src_black), ("white", src_white)):
        for scale, suffix in ((1, "230x328"), (2, "460x656"), (3, "690x984")):
            im = fit_screen(src, BASE_W * scale, BASE_H * scale)
            out = UPLOAD / f"preview_{suffix}_{key}.png"
            im.save(out)
            print("wrote", out.relative_to(ROOT), im.size)

    # 2) combined poster showing both backgrounds (230x328, 460x656 2x, 690x984 3x)
    for scale, suffix in ((1, "230x328"), (2, "460x656"), (3, "690x984")):
        im = make_both_poster(scale)
        out = UPLOAD / f"preview_{suffix}_both.png"
        im.save(out)
        print("wrote", out.relative_to(ROOT), im.size)

    # 3) pure side-by-side diptychs (no margins): 460x328 (2x width) and 920x656 (4x area)
    for scale, name in ((1, "preview_460x328_both.png"), (2, "preview_920x656_both.png")):
        pw, ph = BASE_W * scale, BASE_H * scale
        canvas = Image.new("RGB", (pw * 2, ph))
        canvas.paste(fit_screen(src_black, pw, ph), (0, 0))
        canvas.paste(fit_screen(src_white, pw, ph), (pw, 0))
        out = UPLOAD / name
        canvas.save(out)
        print("wrote", out.relative_to(ROOT), canvas.size)

    # 4) AOD previews (same black/white AOD for both styles)
    for scale, suffix in ((1, "230x328"), (2, "460x656"), (3, "690x984")):
        im = fit_screen(src_aod, BASE_W * scale, BASE_H * scale)
        out = UPLOAD / f"aod_{suffix}.png"
        im.save(out)
        print("wrote", out.relative_to(ROOT), im.size)

    # 5) copy the vertical watchface binary into the upload folder for one-stop upload
    bin_src = DIST / "vela_shirako.bin"
    if bin_src.exists():
        shutil.copy2(bin_src, UPLOAD / "vela_shirako.bin")
        print("copied", (UPLOAD / "vela_shirako.bin").relative_to(ROOT), bin_src.stat().st_size, "bytes")

    guide = """白子 NEO 上传文件说明（竖排时间版 + 极简白字 AOD）
====================================================

表盘文件：
  vela_shirako.bin                （竖排时间版，ID 990000004，标题「白子 NEO 竖」）

预览图（上传页要求 230×328；同时展示两种背景时优先试倍数）：
  preview_230x328_black.png       单张·黑袜，标准 230×328
  preview_230x328_white.png       单张·白袜，标准 230×328
  preview_230x328_both.png        双背景拼版，标准 230×328（平台只能传 230×328 时用这张）
  preview_460x328_both.png        双背景并排，460×328（2 倍宽，最推荐先试）
  preview_460x656_both.png        双背景海报，460×656（2 倍尺寸）
  preview_690x984_both.png        双背景海报，690×984（3 倍尺寸）
  preview_460x656_black.png       单张·黑袜，2 倍尺寸
  preview_460x656_white.png       单张·白袜，2 倍尺寸
  preview_690x984_black.png       单张·黑袜，3 倍尺寸
  preview_690x984_white.png       单张·白袜，3 倍尺寸
  preview_920x656_both.png        双背景并排，920×656（每个 460×656）

息屏预览图（可选）：
  aod_230x328.png                 标准 230×328（最稳）
  aod_460x656.png                 2 倍尺寸
  aod_690x984.png                 3 倍尺寸

建议上传顺序：
  1. 预览图先试 preview_460x328_both.png（同时看到黑袜/白袜两个完整画面，2 倍宽）；
     若平台拒绝非 230×328，再改传 preview_230x328_both.png（双背景拼版）或单张 preview_230x328_black.png。
  2. 息屏预览图传 aod_230x328.png；若支持倍数可试 aod_460x656.png。
  3. 表盘文件选 vela_shirako.bin。
"""
    (UPLOAD / "README.txt").write_text(guide, encoding="utf-8")
    print("wrote", (UPLOAD / "README.txt").relative_to(ROOT))

    intro = """【推荐上传简介（直接复制）】
白子 NEO 竖排时间表盘：黑袜/白袜双背景可切换，无框悬浮排版不遮挡人物。左侧竖排：跑步图标→运动，步数/千卡/心率→活力指标，齿轮→设置；右上竖排时/分/秒，点击时/分或日期→闹钟，点击秒→计时器；息屏为小号纯白时间+日期+星期，简洁省电、户外清晰。排版：deepseekv4.1flash；背景图：gpt。

【精简版（不带署名）】
白子 NEO 竖排时间表盘：黑袜/白袜双背景可切换，无框悬浮不挡人物。左侧竖排运动、电量天气、步数/千卡/心率、设置；右上竖排时/分/秒+日期星期，点时分或日期开闹钟，点秒开计时器。息屏小号纯白时间+日期+星期，简洁清晰。
"""
    (UPLOAD / "简介.txt").write_text(intro, encoding="utf-8")
    print("wrote", (UPLOAD / "简介.txt").relative_to(ROOT))


if __name__ == "__main__":
    main()
