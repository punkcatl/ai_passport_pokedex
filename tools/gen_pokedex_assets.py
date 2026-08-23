#!/usr/bin/env python3
# Copyright (c) 2026
# 生成动漫风宝可梦图鉴 RGB565 页面（240x320）+ 缩略图（80x80）
# 所有绘制内容严格约束在 LCD 安全区 x=[16,224]、y=[50,294]（即 draw_chrome 的内部 SCREEN_BG 矩形）
# 安全区宽 W=208 高 H=244；Chrome 外沿 x=[10,230] y=[44,300] 是黑色外框，勿超
#
# 2026-08-23 v15: 扩容到 15 只关东人气精灵；列表页按 3 只/页分页，
#                  输出 pokedex_list_00..04 共 5 张列表屏。

"""Generate Pokedex RGB565 frames and list thumbnails for AI Passport."""

from __future__ import annotations

import json
import struct
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "pokedex" / "source"
PREVIEW = ROOT / "assets" / "pokedex" / "firmware"
RAW = ROOT / "main" / "assets"
FRAME_SIZE = (240, 320)
THUMB_SIZE = (80, 80)
PER_PAGE = 3                    # 列表页 3 只/页，共 ceil(15/3)=5 页

FONT_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
META_FILE = SOURCE / "_pokemons_15_meta.json"

# Anime Pokedex-ish palette
RED = (214, 40, 48)
RED_DARK = (150, 20, 28)
SCREEN_BG = (20, 36, 28)
SCREEN_EDGE = (10, 18, 14)
PANEL = (232, 236, 220)
INK = (24, 28, 32)
BLUE = (72, 136, 216)
WHITE = (255, 255, 255)
HILITE = (255, 214, 64)        # 列表选中边框
DARK_EDGE = (48, 60, 56)
LIST_BG_ODD = (24, 44, 36)
LIST_BG_EVEN = (20, 38, 30)
SHADOW = (8, 14, 10)

# LCD safe area (inner green panel of draw_chrome) — ALL paint must stay inside.
LCD_X1, LCD_Y1 = 16, 50
LCD_X2, LCD_Y2 = 224, 294
LCD_W = LCD_X2 - LCD_X1          # 208
LCD_H = LCD_Y2 - LCD_Y1          # 244


@dataclass
class Pokemon:
    no: int
    slug: str
    name_cn: str
    name_en: str
    types_cn: str       # "草 / 毒"
    types_eng: str      # "GRA POI"
    height_m: float
    weight_kg: float
    category: str       # "种子宝可梦"
    accent: tuple       # 主色，用于编号徽章
    desc: str

    @property
    def official_path(self) -> Path:
        return SOURCE / f"{self.slug}_official.png"

    @property
    def sprite_path(self) -> Path:
        return SOURCE / f"{self.slug}_sprite.png"


# ----------------------------------------------------------------
# Utilities
# ----------------------------------------------------------------
def load_font(path: str, size: int, index: int = 0) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size=size, index=index)
    except OSError:
        return ImageFont.load_default()


def round_rect(draw: ImageDraw.ImageDraw, box, radius: int, fill,
               outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill,
                           outline=outline, width=width)


def paste_sprite(canvas: Image.Image, sprite_path: Path,
                 box: tuple[int, int, int, int]) -> None:
    sprite = Image.open(sprite_path).convert("RGBA")
    tw, th = box[2] - box[0], box[3] - box[1]
    sprite.thumbnail((tw, th), Image.Resampling.LANCZOS)
    x = box[0] + (tw - sprite.width) // 2
    y = box[1] + (th - sprite.height) // 2
    canvas.alpha_composite(sprite, (x, y))


def draw_chrome(base: Image.Image, title_right: str = "POKeDEX",
                sub_right: str | None = None) -> ImageDraw.ImageDraw:
    draw = ImageDraw.Draw(base)
    draw.rectangle((0, 0, 239, 319), fill=RED)
    draw.rectangle((0, 0, 239, 36), fill=RED_DARK)
    for i, cx in enumerate((18, 34, 50)):
        draw.ellipse((cx, 10, cx + 10, cx + 10 + 10),
                     fill=(255, 120, 120) if i == 0 else (40, 40, 48))
    draw.text((70, 8), "POKeDEX", font=load_font(FONT_BOLD, 18, 0), fill=WHITE)
    if sub_right:
        font = load_font(FONT_REG, 13, 0)
        tw = draw.textlength(title_right, font=font)
        draw.text((int(230 - tw), 6), title_right, font=font, fill=WHITE)
        tw2 = draw.textlength(sub_right, font=font)
        draw.text((int(230 - tw2), 22), sub_right, font=font,
                  fill=(255, 200, 180))
    # main LCD bezel: outer (10,44)..(230,300) inner (16,50)..(224,294)
    round_rect(draw, (10, 44, 230, 300), 10, SCREEN_EDGE)
    round_rect(draw, (LCD_X1, LCD_Y1, LCD_X2, LCD_Y2), 8, SCREEN_BG)
    return draw


def draw_safe_text(draw, box, text, font, fill, *, anchor_x="left",
                   anchor_y="top", shrink_ok=False, pad=(0, 0, 0, 0)):
    x1, y1, x2, y2 = box
    pl, pt, pr, pb = pad
    cx1, cy1, cx2, cy2 = x1 + pl, y1 + pt, x2 - pr, y2 - pb
    if cx2 <= cx1 or cy2 <= cy1:
        return y1, x1
    avail_w = cx2 - cx1
    avail_h = cy2 - cy1
    f = font
    if shrink_ok:
        size = getattr(f, "size", 14)
        path = getattr(font, "path", None)
        while size > 9 and draw.textlength(text, font=f) > avail_w:
            size -= 1
            target_path = FONT_BOLD if "Bold" in str(getattr(f, "path", "")) else FONT_REG
            if path is not None:
                target_path = path
            f = load_font(target_path, size, 0)
    tw = draw.textlength(text, font=f)
    if anchor_x == "left":
        tx = cx1
    elif anchor_x == "center":
        tx = cx1 + max(0, (avail_w - int(tw)) // 2)
    else:
        tx = cx2 - int(tw)
    tx = max(cx1, min(tx, cx2 - int(tw)))
    try:
        _, top, _, bottom = f.getbbox(text)
        glyph_h = bottom - top
    except Exception:
        glyph_h = getattr(f, "size", 14)
    if anchor_y == "top":
        ty = cy1
    elif anchor_y == "center":
        ty = cy1 + max(0, (avail_h - glyph_h) // 2)
    else:
        ty = cy2 - glyph_h
    ty = max(cy1, min(ty, cy2 - glyph_h))
    draw.text((tx, ty), text, font=f, fill=fill)
    return ty + glyph_h, tx + int(tw)


def wrap_text(draw, text: str, font, max_w: int) -> list[str]:
    """CJK-aware char-level wrap."""
    if draw.textlength(text, font=font) <= max_w:
        return [text]
    lines: list[str] = []
    cur = ""
    for ch in text:
        trial = cur + ch
        if draw.textlength(trial, font=font) > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def sprite_accent_color(sprite_path: Path, fallback: tuple) -> tuple:
    """从精灵立绘中采样得到主色（非透明像素）。"""
    try:
        im = Image.open(sprite_path).convert("RGBA")
        im.thumbnail((64, 64))
        colors = []
        for r, g, b, a in im.getdata():
            if a >= 200 and (r, g, b) != (255, 255, 255) and (r, g, b) != (0, 0, 0):
                # 降采样到 5 位色，减少碎片化
                colors.append(((r >> 3) << 3, (g >> 3) << 3, (b >> 3) << 3))
        if not colors:
            return fallback
        common = Counter(colors).most_common(3)
        # 避免太暗的颜色（徽章上字看不清）
        for c, _ in common:
            if sum(c) >= 220:
                return c
        return common[0][0]
    except Exception:
        return fallback


def type_abbrev(en_type: str) -> str:
    """属性英文名 -> 3 字母大写缩写 (和 starter 3 只的 GRA POI / FIR / ELE 保持一致)。"""
    MAP = {
        "normal": "NOR", "fire": "FIR", "water": "WAT", "electric": "ELE",
        "grass": "GRA", "ice": "ICE", "fighting": "FIG", "poison": "POI",
        "ground": "GRO", "flying": "FLY", "psychic": "PSY", "bug": "BUG",
        "rock": "ROC", "ghost": "GHO", "dragon": "DRA", "dark": "DAR",
        "steel": "STE", "fairy": "FAI",
    }
    return MAP.get(en_type, en_type[:3].upper())


def FALLBACK_ACCENT(slug: str) -> tuple:
    """采样失败时的兜底配色（按属性定）— 与旧 3 只一致的风格。"""
    # 从 META 读不到就简单按 name hash 定
    palettes = [
        (120, 200, 80), (240, 128, 48), (255, 214, 64),
        (104, 144, 240), (152, 216, 120), (128, 200, 224),
        (248, 112, 160), (160, 80, 56), (247, 214, 46),
        (123, 53, 153), (70, 130, 180),
    ]
    idx = sum(ord(c) for c in slug) % len(palettes)
    return palettes[idx]


# ----------------------------------------------------------------
# Load metadata + build Pokemon list from _pokemons_15_meta.json
# ----------------------------------------------------------------
def load_pokemons_from_meta() -> list[Pokemon]:
    meta = json.loads(META_FILE.read_text(encoding="utf-8"))
    result: list[Pokemon] = []
    for m in meta:
        accent = sprite_accent_color(SOURCE / f"{m['slug']}_official.png",
                                     FALLBACK_ACCENT(m["slug"]))
        types_cn = " / ".join(m["types_cn"])
        types_eng = " ".join(type_abbrev(t) for t in m["types_en"])
        desc = (m.get("desc") or "").strip()
        if not desc:
            desc = "暂无图鉴描述资料。"
        result.append(Pokemon(
            no=int(m["no"]), slug=m["slug"],
            name_cn=m["name_cn"], name_en=m["name_en"].upper(),
            types_cn=types_cn, types_eng=types_eng,
            height_m=float(m["height_m"]), weight_kg=float(m["weight_kg"]),
            category=m.get("category") or "宝可梦",
            accent=accent, desc=desc,
        ))
    return result


POKEMONS: list[Pokemon] = load_pokemons_from_meta()
TOTAL_POKEMON = len(POKEMONS)
TOTAL_PAGES = (TOTAL_POKEMON + PER_PAGE - 1) // PER_PAGE


# ----------------------------------------------------------------
# LIST screen (per-page, 3 cards each)
# ----------------------------------------------------------------
def make_page_list(pokemons_page: list[Pokemon], *,
                   page_idx: int, total_pages: int,
                   absolute_start: int) -> Image.Image:
    """Vertical scroll list: 3 cards on one page; page_idx starts at 0."""
    img = Image.new("RGBA", FRAME_SIZE, RED)
    count_all = TOTAL_POKEMON
    draw = draw_chrome(img,
                       title_right=f"{count_all}/{count_all}",
                       sub_right=f"第 {page_idx + 1}/{total_pages} 页")
    font_no = load_font(FONT_BOLD, 13, 0)
    font_cn = load_font(FONT_BOLD, 18, 0)
    font_en = load_font(FONT_REG, 10, 0)
    font_t = load_font(FONT_BOLD, 11, 0)
    font_hint = load_font(FONT_REG, 11, 0)

    hint_h = 20
    card_h = 66
    card_gap = (LCD_H - hint_h - PER_PAGE * card_h) // 2
    card_x = LCD_X1 + 8
    card_w = LCD_W - 16
    card_y0 = LCD_Y1 + 4
    thumb_pad = 5
    thumb_side = 56

    for i, pm in enumerate(pokemons_page):
        cy = card_y0 + i * (card_h + card_gap)
        bg = LIST_BG_ODD if (absolute_start + i) % 2 == 0 else LIST_BG_EVEN
        round_rect(draw, (card_x, cy, card_x + card_w, cy + card_h),
                   8, bg, outline=DARK_EDGE, width=2)
        tx1, ty1 = card_x + thumb_pad, cy + thumb_pad
        tx2, ty2 = tx1 + thumb_side, ty1 + thumb_side
        round_rect(draw, (tx1, ty1, tx2, ty2), 6, SHADOW,
                   outline=(90, 200, 120), width=1)
        paste_sprite(img, pm.sprite_path, (tx1 + 4, ty1 + 4, tx2 - 4, ty2 - 4))

        name_x = tx2 + 10
        no_y = cy + 6
        nb_text = f"No.{pm.no:03d}"
        nb_w = int(draw.textlength(nb_text, font=font_no)) + 12
        nb_box = (name_x, no_y, min(name_x + nb_w, card_x + card_w - 6), no_y + 20)
        round_rect(draw, nb_box, 5, pm.accent, outline=(0, 0, 0, 60), width=1)
        draw_safe_text(draw, nb_box, nb_text, font_no, INK,
                       anchor_x="left", anchor_y="center", pad=(6, 0, 6, 0))

        cn_y = cy + 28
        cn_box = (name_x, cn_y, card_x + card_w - 6, cn_y + 22)
        draw_safe_text(draw, cn_box, pm.name_cn, font_cn, WHITE, shrink_ok=True)

        en_y = cy + 50
        en_box = (name_x, en_y, card_x + card_w - 60, en_y + 14)
        draw_safe_text(draw, en_box, pm.name_en, font_en, (180, 200, 190))

        types_text = pm.types_cn
        types_pill_h = 16
        types_box_r = card_x + card_w - 4
        types_max_w = 90
        tw = min(int(draw.textlength(types_text, font=font_t)) + 10, types_max_w)
        types_box = (types_box_r - tw, cy + card_h - types_pill_h - 4,
                     types_box_r, cy + card_h - 4)
        round_rect(draw, types_box, 5, BLUE, outline=(0, 0, 0, 80), width=1)
        draw_safe_text(draw, types_box, types_text, font_t, WHITE,
                       anchor_x="left", anchor_y="center", pad=(5, 0, 5, 0))

    # Hint at bottom
    if TOTAL_PAGES > 1:
        hint_text = f"边界翻页  UP/DOWN 选精灵  OK 详情"
    else:
        hint_text = "UP/DOWN 选精灵   OK 查看详情"
    hint_box = (LCD_X1, LCD_Y2 - 14 - 2, LCD_X2, LCD_Y2 - 2)
    round_rect(draw, (LCD_X1, LCD_Y2 - 18, LCD_X2, LCD_Y2), 0, SCREEN_BG)
    draw_safe_text(draw, hint_box, hint_text, font_hint, (180, 220, 190),
                   anchor_x="center", anchor_y="center")
    return img.convert("RGB")


# ----------------------------------------------------------------
# OVERVIEW / DATA screens (per-pokemon)
# ----------------------------------------------------------------
def make_page_overview(pm: Pokemon) -> Image.Image:
    img = Image.new("RGBA", FRAME_SIZE, RED)
    draw = draw_chrome(img, title_right=f"No.{pm.no:03d}", sub_right=pm.types_eng)
    font_sm = load_font(FONT_REG, 12, 0)
    font_md = load_font(FONT_BOLD, 16, 0)
    font_lg = load_font(FONT_BOLD, 20, 0)
    font_hint = load_font(FONT_REG, 11, 0)

    pad_left = LCD_X1 + 8
    pad_right = LCD_X2 - 8

    badges_y1 = LCD_Y1 + 4
    badges_y2 = badges_y1 + 28
    half_w = (pad_right - pad_left - 8) // 2
    no_box = (pad_left, badges_y1, pad_left + half_w, badges_y2)
    type_box = (pad_left + half_w + 8, badges_y1, pad_right, badges_y2)
    round_rect(draw, no_box, 6, pm.accent, outline=(0, 0, 0, 80), width=1)
    draw_safe_text(draw, no_box, f"No.{pm.no:03d}", font_md, INK,
                   anchor_x="center", anchor_y="center", shrink_ok=True)
    round_rect(draw, type_box, 6, BLUE)
    draw_safe_text(draw, type_box, pm.types_cn, font_sm, WHITE,
                   anchor_x="center", anchor_y="center", shrink_ok=True,
                   pad=(6, 0, 6, 0))

    sprite_y1 = badges_y2 + 8
    sprite_y2 = 216
    sprite_box = (pad_left, sprite_y1, pad_right, sprite_y2)
    round_rect(draw, sprite_box, 8, SHADOW, outline=(90, 200, 120), width=2)
    paste_sprite(img, pm.official_path,
                 (sprite_box[0] + 8, sprite_box[1] + 8,
                  sprite_box[2] - 8, sprite_box[3] - 8))

    name_y1 = sprite_y2 + 6
    name_y2 = name_y1 + 44
    name_box = (pad_left, name_y1, pad_right, name_y2)
    round_rect(draw, name_box, 6, PANEL)
    cn_name_box = (name_box[0] + 12, name_box[1] + 4,
                   name_box[2] - 12, name_box[1] + 4 + 22)
    draw_safe_text(draw, cn_name_box, pm.name_cn, font_lg, INK,
                   anchor_x="left", anchor_y="center", shrink_ok=True)
    en_name_box = (name_box[0] + 14, cn_name_box[3] + 2,
                   name_box[2] - 14, name_box[3] - 4)
    draw_safe_text(draw, en_name_box, pm.name_en, font_sm, (80, 90, 100),
                   anchor_x="left", anchor_y="center", shrink_ok=True)

    hint_text = "OK:资料   长按:返回"
    hint_box = (pad_left, name_y2 + 6, pad_right, LCD_Y2 - 4)
    draw_safe_text(draw, hint_box, hint_text, font_hint, (180, 220, 190),
                   anchor_x="left", anchor_y="center")
    return img.convert("RGB")


def make_page_data(pm: Pokemon) -> Image.Image:
    img = Image.new("RGBA", FRAME_SIZE, RED)
    draw = draw_chrome(img, title_right=f"No.{pm.no:03d}", sub_right=pm.types_eng)
    font_sm = load_font(FONT_REG, 12, 0)
    font_md = load_font(FONT_BOLD, 15, 0)
    font_title = load_font(FONT_BOLD, 17, 0)
    font_hint = load_font(FONT_REG, 11, 0)

    pad_left = LCD_X1 + 8
    pad_right = LCD_X2 - 8

    title_box = (pad_left, LCD_Y1 + 4, pad_right, LCD_Y1 + 4 + 28)
    round_rect(draw, title_box, 6, BLUE)
    title_text = f"{pm.name_cn} · {pm.name_en}"
    draw_safe_text(draw, title_box, title_text, font_title, WHITE,
                   anchor_x="center", anchor_y="center", shrink_ok=True,
                   pad=(8, 0, 8, 0))

    row_y1 = title_box[3] + 8
    row_y2 = row_y1 + 80
    sprite_box = (pad_left, row_y1, pad_left + 86, row_y2)
    stats_box = (sprite_box[2] + 8, row_y1, pad_right, row_y2)
    round_rect(draw, sprite_box, 6, SHADOW, outline=(90, 200, 120), width=2)
    paste_sprite(img, pm.sprite_path,
                 (sprite_box[0] + 6, sprite_box[1] + 6,
                  sprite_box[2] - 6, sprite_box[3] - 6))
    round_rect(draw, stats_box, 6, PANEL)

    lines = [
        (f"身高  {pm.height_m:.1f} m",  font_md),
        (f"体重  {pm.weight_kg:.1f} kg", font_md),
        (f"分类  {pm.category}",         font_sm),
        (f"属性  {pm.types_cn}",         font_sm),
    ]
    line_h = 18
    total_lines_h = line_h * len(lines)
    lx1 = stats_box[0] + 8
    lx2 = stats_box[2] - 6
    ly_start = stats_box[1] + max(4, (stats_box[3] - stats_box[1] - total_lines_h) // 2)
    for i, (lt, lf) in enumerate(lines):
        ly1 = ly_start + i * line_h
        ly2 = ly1 + line_h
        draw_safe_text(draw, (lx1, ly1, lx2, ly2), lt, lf, INK,
                       anchor_x="left", anchor_y="center", shrink_ok=True)

    desc_y1 = row_y2 + 8
    desc_y2 = 270
    desc_box = (pad_left, desc_y1, pad_right, desc_y2)
    round_rect(draw, desc_box, 6, PANEL)
    txt_x1 = desc_box[0] + 10
    txt_y1 = desc_box[1] + 8
    txt_x2 = desc_box[2] - 10
    txt_y2 = desc_box[3] - 8
    max_w = txt_x2 - txt_x1
    wrapped = wrap_text(draw, pm.desc, font_sm, max_w)
    line_h = 15
    max_lines = (txt_y2 - txt_y1) // line_h
    drawn = 0
    cy = txt_y1
    for ln in wrapped[:max_lines]:
        is_last_visible = (drawn == max_lines - 1) and (len(wrapped) > max_lines)
        shown = ln
        if is_last_visible:
            while shown and draw.textlength(shown + "…", font=font_sm) > max_w:
                shown = shown[:-1]
            shown = shown + "…"
        draw_safe_text(draw, (txt_x1, cy, txt_x2, cy + line_h), shown, font_sm, INK,
                       anchor_x="left", anchor_y="top")
        cy += line_h
        drawn += 1

    hint_text = "OK:立绘   长按:返回"
    hint_box = (pad_left, desc_y2 + 6, pad_right, LCD_Y2 - 4)
    draw_safe_text(draw, hint_box, hint_text, font_hint, (180, 220, 190),
                   anchor_x="left", anchor_y="center")
    return img.convert("RGB")


def make_thumbnail(pm: Pokemon) -> Image.Image:
    """Mini badge with No. + sprite + accent border."""
    size = THUMB_SIZE
    img = Image.new("RGBA", size, SHADOW)
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.rounded_rectangle((0, 0, w - 1, h - 1), radius=8,
                           fill=SCREEN_BG, outline=pm.accent, width=2)
    no_font = load_font(FONT_BOLD, 9, 0)
    no_text = f"{pm.no:03d}"
    nb_w = int(draw.textlength(no_text, font=no_font)) + 8
    nb_h = 14
    draw.rounded_rectangle((w - nb_w - 4, 3, w - 3, 3 + nb_h),
                           radius=3, fill=pm.accent)
    draw.text((w - nb_w - 2, 5), no_text, font=no_font, fill=INK)
    sprite = Image.open(pm.official_path).convert("RGBA")
    sprite.thumbnail((64, 64), Image.Resampling.LANCZOS)
    x = (w - sprite.width) // 2
    y = (h - sprite.height) // 2 + 2
    img.alpha_composite(sprite, (x, y))
    return img.convert("RGB")


# ----------------------------------------------------------------
# RGB565 writer
# ----------------------------------------------------------------
def to_rgb565_le(im: Image.Image, size) -> bytes:
    if im.size != size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    out = bytearray()
    for r, g, b in im.convert("RGB").getdata():
        pixel = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
        out.extend(struct.pack("<H", pixel))
    return bytes(out)


def write_frame(name: str, im: Image.Image, size=FRAME_SIZE) -> None:
    PREVIEW.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    im.save(PREVIEW / f"{name}-preview.png", optimize=True)
    raw = to_rgb565_le(im, size)
    exp_bytes = size[0] * size[1] * 2
    assert len(raw) == exp_bytes, f"{name}: {len(raw)} != {exp_bytes}"
    (RAW / f"{name}.rgb565").write_bytes(raw)
    print(f"  {name}.rgb565: {len(raw)} bytes")


def main() -> None:
    print(f"=== POKEMONS: {TOTAL_POKEMON}只 / {TOTAL_PAGES}页 (3只/页) ===")
    for m in POKEMONS:
        print(f"  No.{m.no:03d} {m.name_cn:6s}/{m.name_en:10s}  {m.types_cn:8s}  "
              f"h={m.height_m:4.1f}m w={m.weight_kg:6.1f}kg  {m.category}")

    # 5 list pages
    for p in range(TOTAL_PAGES):
        start = p * PER_PAGE
        end = min(start + PER_PAGE, TOTAL_POKEMON)
        page = POKEMONS[start:end]
        while len(page) < PER_PAGE:  # pad last page with empty placeholders? No: keep actual count
            break
        print(f"\n[LIST 第 {p+1}/{TOTAL_PAGES} 页  卡{start+1}-{end}]")
        write_frame(f"pokedex_list_{p:02d}",
                    make_page_list(page, page_idx=p, total_pages=TOTAL_PAGES,
                                   absolute_start=start))

    # per-pokemon overview / data / thumb
    for pm in POKEMONS:
        print(f"\n[{pm.name_cn} No.{pm.no:03d} / {pm.slug}]")
        write_frame(f"pokedex_{pm.slug}_overview", make_page_overview(pm))
        write_frame(f"pokedex_{pm.slug}_data", make_page_data(pm))
        write_frame(f"pokedex_{pm.slug}_thumb", make_thumbnail(pm),
                    size=THUMB_SIZE)

    # 容量报告
    print("\n=== 容量统计 ===")
    all_bytes = 0
    for name in sorted(p.name for p in RAW.glob("pokedex_*.rgb565")):
        sz = (RAW / name).stat().st_size
        all_bytes += sz
    print(f"  图鉴资产总数: {len(list(RAW.glob('pokedex_*.rgb565')))}")
    print(f"  图鉴资产合计: {all_bytes:,} bytes ({all_bytes/1024:.1f} KiB)")


if __name__ == "__main__":
    main()
