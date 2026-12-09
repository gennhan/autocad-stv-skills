# -*- coding: utf-8 -*-
"""Sinh samples/pdf_mau.pdf: bản vẽ A4 tổng hợp (không phải bản vẽ khách hàng) để thử luồng W1.

Nội dung: khung bản vẽ, khung tên (Tỉ lệ 1:2, ký hiệu, tên, vật liệu), tấm 120×60 vẽ tỷ lệ 1:2 có lỗ Ø20, đường
tâm chấm gạch, cạnh khuất nét đứt, 3 kích thước (120, 60, Ø20) với mũi tên tô và đường gióng.
Chạy: py -3.14 samples/tao_pdf_mau.py [đường_dẫn_ra.pdf]"""
import math
import sys
from pathlib import Path

import pymupdf

MM = 72 / 25.4
W, H = 210, 297
THICK, THIN = 0.5 * MM, 0.25 * MM


def P(x, y):
    return pymupdf.Point(x * MM, y * MM)


def line(pg, a, b, w=THIN, dashes=None):
    sh = pg.new_shape()
    sh.draw_line(P(*a), P(*b))
    sh.finish(width=w, color=(0, 0, 0), dashes=dashes, closePath=False)
    sh.commit()


def arrow(pg, tip, u, L=2.5, b=0.9):
    """Mũi tên tô kín, đỉnh tại tip, thân theo hướng -u."""
    ux, uy = u
    nx, ny = -uy, ux
    bx, by = tip[0] - ux * L, tip[1] - uy * L
    sh = pg.new_shape()
    sh.draw_polyline([P(*tip), P(bx + nx * b / 2, by + ny * b / 2), P(bx - nx * b / 2, by - ny * b / 2), P(*tip)])
    sh.finish(width=0, color=None, fill=(0, 0, 0), closePath=True)
    sh.commit()


ARIAL = Path("C:/Windows/Fonts/arial.ttf")


def text(pg, xy, s, size=3.5 / 0.716, rotate=0):
    """Arial nếu máy có (chữ tiếng Việt), không thì Helvetica (bỏ dấu)."""
    if ARIAL.is_file():
        pg.insert_text(P(*xy), s, fontsize=size * MM, fontname="arial", fontfile=str(ARIAL), rotate=rotate)
    else:
        import unicodedata
        s = "".join(c for c in unicodedata.normalize("NFD", s.replace("Đ", "D").replace("đ", "d"))
                    if not unicodedata.combining(c))
        pg.insert_text(P(*xy), s, fontsize=size * MM, fontname="helv", rotate=rotate)


def make(out):
    doc = pymupdf.open()
    pg = doc.new_page(width=W * MM, height=H * MM)
    # khung bản vẽ và khung tên 185×55 (góc dưới phải)
    sh = pg.new_shape()
    sh.draw_rect(pymupdf.Rect(P(20, 5), P(205, 292)))
    sh.finish(width=THICK, color=(0, 0, 0))
    sh.commit()
    x1, y1 = 205, 292
    for a, b in [((x1 - 185, y1 - 55), (x1, y1 - 55)), ((x1 - 185, y1 - 55), (x1 - 185, y1)),
                 ((x1 - 120, y1 - 55), (x1 - 120, y1)), ((x1 - 120, y1 - 40), (x1, y1 - 40)),
                 ((x1 - 50, y1 - 40), (x1 - 50, y1)), ((x1 - 120, y1 - 15), (x1, y1 - 15)),
                 ((x1 - 18, y1 - 40), (x1 - 18, y1 - 15)), ((x1 - 50, y1 - 35), (x1, y1 - 35))]:
        line(pg, a, b, THICK)
    text(pg, (x1 - 110, y1 - 45), "STV-MAU.01.00.01", 5)
    text(pg, (x1 - 112, y1 - 26), "TẤM ĐẾ MẪU", 7)
    text(pg, (x1 - 112, y1 - 6), "Thép C45", 5)
    text(pg, (x1 - 15, y1 - 36.5), "Tỉ lệ", 3.5)
    text(pg, (x1 - 13, y1 - 25), "1:2", 3.5)
    # tấm 120×60 ở tỷ lệ 1:2 → 60×30 mm giấy, góc trên-trái (60, 80)
    ox, oy, w, h = 60.0, 80.0, 60.0, 30.0
    sh = pg.new_shape()
    sh.draw_rect(pymupdf.Rect(P(ox, oy), P(ox + w, oy + h)))
    sh.finish(width=THICK, color=(0, 0, 0))
    sh.commit()
    cx, cy, r = ox + 30, oy + 15, 5.0
    sh = pg.new_shape()
    sh.draw_circle(P(cx, cy), r * MM)
    sh.finish(width=THICK, color=(0, 0, 0))
    sh.commit()
    # cạnh khuất (rãnh) nét đứt 3/1 mm và đường tâm chấm gạch 6/1/0,5/1 mm (mẫu dashes tính bằng pt)
    line(pg, (ox, oy + 6), (ox + w, oy + 6), THIN, "[8.5 2.8] 0")
    line(pg, (cx - r - 3, cy), (cx + r + 3, cy), THIN, "[17 2.8 1.4 2.8] 0")
    line(pg, (cx, cy - r - 3), (cx, cy + r + 3), THIN, "[17 2.8 1.4 2.8] 0")
    # kích thước 120 (dưới), 60 (phải), Ø20 (qua tâm, nghiêng)
    yd = oy + h + 10
    line(pg, (ox, oy + h + 1), (ox, yd + 2))
    line(pg, (ox + w, oy + h + 1), (ox + w, yd + 2))
    line(pg, (ox, yd), (ox + w, yd))
    arrow(pg, (ox, yd), (-1, 0))
    arrow(pg, (ox + w, yd), (1, 0))
    text(pg, (ox + w / 2 - 3.5, yd - 1), "120")
    xd = ox + w + 10
    line(pg, (ox + w + 1, oy), (xd + 2, oy))
    line(pg, (ox + w + 1, oy + h), (xd + 2, oy + h))
    line(pg, (xd, oy), (xd, oy + h))
    arrow(pg, (xd, oy), (0, -1))
    arrow(pg, (xd, oy + h), (0, 1))
    text(pg, (xd - 1, oy + h / 2 + 2.5), "60", rotate=90)
    a = math.radians(45)
    u = (math.cos(a), -math.sin(a))
    p1 = (cx - u[0] * r, cy - u[1] * r)
    p2 = (cx + u[0] * r, cy + u[1] * r)
    line(pg, p1, (p2[0] + u[0] * 12, p2[1] + u[1] * 12))
    arrow(pg, p1, (-u[0], -u[1]))
    arrow(pg, p2, u)
    tx, ty = p2[0] + u[0] * 12, p2[1] + u[1] * 12
    line(pg, (tx, ty), (tx + 12, ty))
    text(pg, (tx + 1, ty - 1), "Ø20")
    doc.save(str(out))
    return out


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("pdf_mau.pdf")
    print(make(out))
