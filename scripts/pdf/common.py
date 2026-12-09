# -*- coding: utf-8 -*-
"""Hằng số và tiện ích dùng chung của gói pdf (thay common.py của pdfparse XCH37: bỏ mọi đường dẫn dự án,
pdf_inventory.json và doc\\*.json; khung tên đọc tự động ở title_block.py)."""
import re
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[1]
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))
from lib import tcvn3  # noqa: E402

PT2MM = 25.4 / 72.0

# Tỷ lệ chuẩn (TCVN 7286 / ISO 5455 / ГОСТ 2.302) và vài tỷ lệ hay gặp; giá trị = hệ số k (mm thật / mm giấy)
STD_SCALES = [1 / 10, 1 / 5, 1 / 4, 1 / 2.5, 1 / 2, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 7.5, 8.0, 10.0, 12.5,
              15.0, 20.0, 25.0, 30.0, 40.0, 50.0, 75.0, 100.0, 150.0, 200.0]


def parse_scale(s):
    """'1:2' -> 2.0 (hệ số: mm thật trên 1 mm giấy); '2:1' -> 0.5; '1:2,5' -> 2.5. None nếu không đọc được."""
    if not s:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*:\s*(\d+(?:[.,]\d+)?)", str(s))
    if not m:
        return None
    a = float(m.group(1).replace(",", "."))
    b = float(m.group(2).replace(",", "."))
    if a <= 0 or b <= 0:
        return None
    return b / a


def scale_str(k):
    """2.0 -> '1:2'; 0.5 -> '2:1'."""
    if k is None:
        return None
    if k >= 1:
        v = round(k, 3)
        return "1:%s" % (("%g" % v).replace(".", ","))
    v = round(1 / k, 3)
    return "%s:1" % (("%g" % v).replace(".", ","))


def decode_text(text, font):
    """TCVN3 → Unicode. Font Unicode: U+00AD (soft hyphen, PyMuPDF trả cho '-' của một số font TrueType) → '-'.
    Font TCVN3 thì 0xAD là 'ư', do tcvn3.decode xử lý."""
    try:
        out = tcvn3.decode(text, font)
    except Exception:
        out = text
    if out == text and not tcvn3.is_tcvn3_font(font) and (font or not tcvn3.looks_tcvn3(text)):
        out = out.replace("\xad", "-")
    return out
