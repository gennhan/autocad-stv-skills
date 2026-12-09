# -*- coding: utf-8 -*-
"""Đo bề rộng chữ theo font TrueType của kiểu chữ TCVN (Pillow), để co chữ vừa ô khung tên và giữ chiều dài dòng
chữ khi dựng lại từ PDF. AutoCAD đặt chiều cao chữ TTF ≈ chiều cao chữ hoa, nên cỡ em = cao / (chữ hoa / em)."""
import os
from functools import lru_cache
from pathlib import Path


def _font_path(font_file):
    for d in (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
              Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"):
        if (d / font_file).is_file():
            return str(d / font_file)
    return None


@lru_cache(maxsize=8)
def _font(font_file):
    from PIL import ImageFont
    p = _font_path(font_file)
    if not p:
        return None, None
    f = ImageFont.truetype(p, 1000)
    x0, y0, x1, y1 = f.getbbox("H", anchor="ls")
    return f, (y1 - y0) / 1000.0            # tỉ lệ chữ hoa / em


def width(text, height, font_file=None, width_factor=1.0):
    """Bề rộng (mm, đơn vị bản vẽ) của dòng chữ cao `height` (chiều cao AutoCAD). Không có font → ước 0,7·h/ký tự."""
    if font_file is None:
        from .tcvn_setup import text_font
        font_file = text_font()["font_file"]
    f, cap = _font(font_file)
    if f is None or not cap:
        return 0.7 * height * len(text) * width_factor
    return f.getlength(text) / 1000.0 * (height / cap) * width_factor


def fit_factor(text, height, room, max_factor=1.0, min_factor=0.5, font_file=None):
    """Hệ số rộng chữ ≤ max_factor để dòng chữ vừa `room` mm (không nhỏ hơn min_factor)."""
    w = width(text, height, font_file)
    if w <= 0:
        return max_factor
    return max(min_factor, min(max_factor, room / w))
