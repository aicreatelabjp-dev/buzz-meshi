"""
Pillow を使った画像後処理ユーティリティ。
- OGP画像（1200×630）へのテキストオーバーレイ
- アイキャッチのリサイズ・トリミング
- BUZZランクバッジのウォーターマーク
"""

import io
import urllib.request
from pathlib import Path
from typing import Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont


# ── フォント設定 ──────────────────────────────────────────────────────────

def _get_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """日本語フォントを優先して読み込む。なければデフォルトフォント。"""
    font_candidates = [
        "C:/Windows/Fonts/NotoSansJP-Bold.ttf",
        "C:/Windows/Fonts/meiryo.ttc",
        "C:/Windows/Fonts/YuGothB.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    ]
    for path in font_candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


# ── OGP 画像生成 ──────────────────────────────────────────────────────────

OGP_W, OGP_H = 1200, 630

def create_ogp_image(
    base_image_url: str,
    title: str,
    buzz_rank: str,
    output_path: Path | str,
) -> Path:
    """
    fal.ai 生成画像にタイトルと BUZZランクバッジをオーバーレイして
    OGP サイズ（1200×630）で保存する。
    """
    output_path = Path(output_path)

    # ベース画像の取得
    with urllib.request.urlopen(base_image_url) as resp:
        base = Image.open(io.BytesIO(resp.read())).convert("RGB")

    # OGPサイズにリサイズ・クロップ
    base = _resize_crop(base, OGP_W, OGP_H)

    draw = ImageDraw.Draw(base)

    # 下部グラデーションオーバーレイ（タイトル可読性のため）
    overlay = Image.new("RGBA", (OGP_W, OGP_H), (0, 0, 0, 0))
    ovd = ImageDraw.Draw(overlay)
    for y in range(OGP_H // 2, OGP_H):
        alpha = int(200 * (y - OGP_H // 2) / (OGP_H // 2))
        ovd.line([(0, y), (OGP_W, y)], fill=(13, 13, 13, alpha))
    base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(base)

    # BUZZランクバッジ（右上）
    _draw_rank_badge(draw, buzz_rank, x=OGP_W - 20, y=20)

    # タイトルテキスト（下部）
    _draw_title(draw, title, y_bottom=OGP_H - 40)

    # サイトロゴ文字列（左上）
    logo_font = _get_font(28)
    draw.text((20, 20), "BUZZ MESHI", font=logo_font, fill="#FF6B35")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    base.save(str(output_path), "JPEG", quality=92)
    return output_path


def _resize_crop(img: Image.Image, w: int, h: int) -> Image.Image:
    """アスペクト比を保ちながら中央クロップでリサイズする。"""
    ratio = max(w / img.width, h / img.height)
    new_w = int(img.width * ratio)
    new_h = int(img.height * ratio)
    img = img.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - w) // 2
    top  = (new_h - h) // 2
    return img.crop((left, top, left + w, top + h))


def _draw_rank_badge(draw: ImageDraw.ImageDraw, buzz_rank: str, x: int, y: int):
    """BUZZランクバッジを右上に描画する。"""
    rank_colors = {
        "テラ": ("#FF2D7B", "#fff"),
        "ギガ": ("#FFD23F", "#0D0D0D"),
        "メガ": ("#FF6B35", "#fff"),
    }
    bg_color, fg_color = "#9B9B9B", "#fff"
    for key, colors in rank_colors.items():
        if key in buzz_rank:
            bg_color, fg_color = colors
            break

    font = _get_font(22)
    # テキストサイズを取得
    bbox = draw.textbbox((0, 0), buzz_rank, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad = 10
    rx0 = x - tw - pad * 2
    ry0 = y
    rx1 = x
    ry1 = y + th + pad * 2

    draw.rounded_rectangle([rx0, ry0, rx1, ry1], radius=6, fill=bg_color)
    draw.text((rx0 + pad, ry0 + pad), buzz_rank, font=font, fill=fg_color)


def _draw_title(draw: ImageDraw.ImageDraw, title: str, y_bottom: int):
    """タイトルをOGP下部に描画する（長い場合は折り返し）。"""
    font = _get_font(48)
    max_width = OGP_W - 80

    # 文字列を折り返す
    lines = _wrap_text(title, font, draw, max_width)
    line_height = 56
    total_h = len(lines) * line_height
    y = y_bottom - total_h

    for line in lines:
        # 影
        draw.text((42, y + 2), line, font=font, fill="#000")
        # 本文
        draw.text((40, y), line, font=font, fill="#F5F5F0")
        y += line_height


def _wrap_text(
    text: str,
    font: ImageFont.FreeTypeFont,
    draw: ImageDraw.ImageDraw,
    max_width: int,
) -> list[str]:
    """テキストを max_width に収まるよう折り返す。"""
    lines: list[str] = []
    current = ""
    for char in text:
        test = current + char
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] > max_width and current:
            lines.append(current)
            current = char
        else:
            current = test
    if current:
        lines.append(current)
    return lines[:3]  # 最大3行


# ── アイキャッチ リサイズ ─────────────────────────────────────────────────

def resize_for_wp(
    source_url: str,
    output_path: Path | str,
    size: Tuple[int, int] = (1200, 800),
) -> Path:
    """fal.ai 画像を WordPress アイキャッチ推奨サイズにリサイズして保存する。"""
    output_path = Path(output_path)
    with urllib.request.urlopen(source_url) as resp:
        img = Image.open(io.BytesIO(resp.read())).convert("RGB")
    img = _resize_crop(img, *size)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(output_path), "JPEG", quality=90)
    return output_path
