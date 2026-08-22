#!/usr/bin/env python3
# Copyright (c) 2026
# 生成动漫风宝可梦图鉴 RGB565 页面（240x320）

"""Generate anime-style Pokedex RGB565 frames for AI Passport."""

from __future__ import annotations

import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "pokedex" / "source"
PREVIEW = ROOT / "assets" / "pokedex" / "firmware"
RAW = ROOT / "main" / "assets"
SIZE = (240, 320)

FONT_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"

# Anime Pokedex-ish palette
RED = (214, 40, 48)
RED_DARK = (150, 20, 28)
SCREEN_BG = (20, 36, 28)
SCREEN_EDGE = (10, 18, 14)
PANEL = (232, 236, 220)
INK = (24, 28, 32)
BLUE = (72, 136, 216)
YELLOW = (255, 214, 64)
WHITE = (255, 255, 255)


def load_font(path: str, size: int, index: int = 0) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size=size, index=index)
    except OSError:
        return ImageFont.load_default()


def round_rect(draw: ImageDraw.ImageDraw, box, radius: int, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def paste_sprite(canvas: Image.Image, sprite_path: Path, box: tuple[int, int, int, int]):
    sprite = Image.open(sprite_path).convert("RGBA")
    target_w = box[2] - box[0]
    target_h = box[3] - box[1]
    sprite.thumbnail((target_w, target_h), Image.Resampling.LANCZOS)
    x = box[0] + (target_w - sprite.width) // 2
    y = box[1] + (target_h - sprite.height) // 2
    canvas.alpha_composite(sprite, (x, y))


def draw_chrome(base: Image.Image) -> ImageDraw.ImageDraw:
    draw = ImageDraw.Draw(base)
    draw.rectangle((0, 0, 239, 319), fill=RED)
    draw.rectangle((0, 0, 239, 36), fill=RED_DARK)
    # hinge / speaker dots like anime device
    for i, cx in enumerate((18, 34, 50)):
        draw.ellipse((cx, 10, cx + 10, 20), fill=(255, 120, 120) if i == 0 else (40, 40, 48))
    draw.text((70, 8), "POKeDEX", font=load_font(FONT_BOLD, 18, 0), fill=WHITE)
    # main LCD bezel
    round_rect(draw, (10, 44, 230, 300), 10, SCREEN_EDGE)
    round_rect(draw, (16, 50, 224, 294), 8, SCREEN_BG)
    return draw


def make_page_overview() -> Image.Image:
    img = Image.new("RGBA", SIZE, RED)
    draw = draw_chrome(img)
    font_sm = load_font(FONT_REG, 14, 0)
    font_md = load_font(FONT_BOLD, 18, 0)
    font_lg = load_font(FONT_BOLD, 22, 0)

    # number badge
    round_rect(draw, (24, 58, 110, 86), 6, BLUE)
    draw.text((32, 62), "No.025", font=font_md, fill=WHITE)

    # type badge
    round_rect(draw, (120, 58, 210, 86), 6, YELLOW)
    draw.text((128, 62), "电 / ELE", font=font_sm, fill=INK)

    # sprite viewport
    round_rect(draw, (40, 96, 200, 220), 8, (12, 22, 18), outline=(90, 200, 120), width=2)
    paste_sprite(img, SOURCE / "pikachu_official.png", (48, 104, 192, 212))

    # name plate
    round_rect(draw, (24, 228, 216, 268), 6, PANEL)
    draw.text((36, 234), "皮卡丘", font=font_lg, fill=INK)
    draw.text((36, 258), "PIKACHU", font=font_sm, fill=(80, 90, 100))

    # hint
    draw.text((28, 274), "下键:资料   长按确定:返回", font=font_sm, fill=(180, 220, 190))
    return img.convert("RGB")


def make_page_data() -> Image.Image:
    img = Image.new("RGBA", SIZE, RED)
    draw = draw_chrome(img)
    font_sm = load_font(FONT_REG, 13, 0)
    font_md = load_font(FONT_BOLD, 16, 0)
    font_title = load_font(FONT_BOLD, 18, 0)

    round_rect(draw, (24, 58, 216, 88), 6, BLUE)
    draw.text((34, 64), "资料 · DATA", font=font_title, fill=WHITE)

    # mini sprite
    round_rect(draw, (24, 98, 100, 174), 6, (12, 22, 18), outline=(90, 200, 120), width=2)
    paste_sprite(img, SOURCE / "pikachu_sprite.png", (30, 104, 94, 168))

    round_rect(draw, (108, 98, 216, 174), 6, PANEL)
    draw.text((116, 104), "身高  0.4 m", font=font_md, fill=INK)
    draw.text((116, 126), "体重  6.0 kg", font=font_md, fill=INK)
    draw.text((116, 148), "分类  鼠宝可梦", font=font_sm, fill=INK)

    # description box like anime scrolling text area
    round_rect(draw, (24, 184, 216, 278), 6, PANEL)
    desc = (
        "脸颊两侧有电力袋。遇到激动的事情时会放电。"
        "有时会因自己放电而把自己电得又酥又软。"
    )
    # simple wrap
    lines = []
    line = ""
    for ch in desc:
        trial = line + ch
        if draw.textlength(trial, font=font_sm) > 170:
            lines.append(line)
            line = ch
        else:
            line = trial
    if line:
        lines.append(line)
    y = 192
    for ln in lines[:5]:
        draw.text((34, y), ln, font=font_sm, fill=INK)
        y += 16

    draw.text((28, 282), "上键:图鉴主页", font=font_sm, fill=(180, 220, 190))
    return img.convert("RGB")


def to_rgb565_le(im: Image.Image) -> bytes:
    out = bytearray()
    for r, g, b in im.getdata():
        pixel = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
        out.extend(struct.pack("<H", pixel))
    return bytes(out)


def write_frame(name: str, im: Image.Image) -> None:
    PREVIEW.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    im.save(PREVIEW / f"{name}-preview.png", optimize=True)
    raw = to_rgb565_le(im)
    assert len(raw) == SIZE[0] * SIZE[1] * 2
    (RAW / f"{name}.rgb565").write_bytes(raw)
    print(f"{name}: {len(raw)} bytes")


def main() -> None:
    write_frame("pokedex_pikachu_overview", make_page_overview())
    write_frame("pokedex_pikachu_data", make_page_data())


if __name__ == "__main__":
    main()
