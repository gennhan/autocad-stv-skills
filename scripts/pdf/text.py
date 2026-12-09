# -*- coding: utf-8 -*-
# Port nguyên văn từ pdfparse/text.py của dự án XCH37 (BV XCH37/0.3D/_Quan ly/scripts, bản 09/12/2026).
# Sửa ở đây phải ghi vào CHANGELOG; giữ API như bản gốc để đối chiếu.
"""Đọc text (rawdict) sang hệ hiển thị mm, giải mã TCVN3, gộp span cùng dòng, loại chữ in đậm giả (vẽ 4 lần)."""
import math
import re

import numpy as np
import pymupdf

from .common import PT2MM, decode_text


class TextItem:
    __slots__ = ("id", "text", "raw", "font", "size", "d", "n", "p0", "p1", "bbox", "spans", "cls", "used",
                 "view", "bold", "info")

    def __init__(self, tid, text, raw, font, size, d, p0, p1, bbox, spans, bold):
        self.id = tid
        self.text = text
        self.raw = raw
        self.font = font
        self.size = size          # cỡ chữ (mm)
        self.d = d                # hướng đọc (đơn vị, hệ hiển thị)
        self.n = np.array([d[1], -d[0]])  # hướng "lên" của chữ
        self.p0 = p0              # đầu đường chân chữ
        self.p1 = p1              # cuối đường chân chữ
        self.bbox = bbox
        self.spans = spans        # [(text, p0, p1)]
        self.cls = ""
        self.used = False
        self.view = None
        self.bold = bold
        self.info = {}

    @property
    def length(self):
        return float(np.dot(self.p1 - self.p0, self.d))

    @property
    def center(self):
        return (self.p0 + self.p1) / 2 + self.n * (0.33 * self.size)

    def local(self, pt):
        """(t dọc chữ từ p0, s vuông góc lên từ chân chữ)."""
        w = np.asarray(pt) - self.p0
        return float(np.dot(w, self.d)), float(np.dot(w, self.n))


def read_texts(page):
    m = page.rotation_matrix
    lin = pymupdf.Matrix(m.a, m.b, m.c, m.d, 0, 0)
    raw = page.get_text("rawdict")
    items = []
    seen = []
    for b in raw["blocks"]:
        for ln in b.get("lines", []):
            dx, dy = ln.get("dir", (1, 0))
            dv = pymupdf.Point(dx, dy) * lin
            d = np.array([dv.x, dv.y], float)
            nd = math.hypot(d[0], d[1]) or 1.0
            d = d / nd
            # các span của dòng -> nhóm theo khe hở
            groups = []
            for s in ln["spans"]:
                chars = s.get("chars", [])
                if not chars:
                    continue
                font = s.get("font", "")
                size = s.get("size", 10) * PT2MM
                cs = []
                for ch in chars:
                    o = pymupdf.Point(ch["origin"]) * m
                    bb = pymupdf.Rect(ch["bbox"]) * m
                    cs.append((ch["c"], np.array([o.x * PT2MM, o.y * PT2MM]),
                               (bb.x0 * PT2MM, bb.y0 * PT2MM, bb.x1 * PT2MM, bb.y1 * PT2MM)))
                # chia span tại khoảng trắng dài (>= 2 dấu cách liên tiếp vẫn giữ trong cùng nhóm)
                groups.append((font, size, cs, bool(s.get("flags", 0) & 16) or "bold" in font.lower()))
            # nối các span liền nhau
            merged = []
            for g in groups:
                font, size, cs, bold = g
                if merged:
                    pf, psize, pcs, pbold = merged[-1]
                    last_o = pcs[-1][1]
                    gap = float(np.dot(cs[0][1] - last_o, d))
                    if -0.5 * size < gap < 1.6 * max(size, psize) and pf == font:
                        merged[-1] = (pf, psize, pcs + cs, pbold or bold)
                        continue
                merged.append(g)
            for font, size, cs, bold in merged:
                txt_raw = "".join(c[0] for c in cs)
                if not txt_raw.strip():
                    continue
                # bỏ khoảng trắng đầu/cuối, tính lại p0/p1 theo ký tự thật
                idx = [i for i, c in enumerate(cs) if c[0].strip()]
                i0, i1 = idx[0], idx[-1]
                p0 = cs[i0][1]
                bb_last = cs[i1][2]
                # độ rộng ký tự cuối dọc hướng đọc
                corners = np.array([[bb_last[0], bb_last[1]], [bb_last[2], bb_last[1]], [bb_last[0], bb_last[3]],
                                    [bb_last[2], bb_last[3]]])
                tmax = max(float(np.dot(c - p0, d)) for c in corners)
                tlast = float(np.dot(cs[i1][1] - p0, d))
                if abs(d[0]) > 0.99 or abs(d[1]) > 0.99:
                    t_end = tmax
                else:
                    t_end = tlast + 0.5 * size
                p1 = p0 + d * max(t_end, 0.3 * size)
                xs = [c[2][0] for c in cs[i0:i1 + 1]] + [c[2][2] for c in cs[i0:i1 + 1]]
                ys = [c[2][1] for c in cs[i0:i1 + 1]] + [c[2][3] for c in cs[i0:i1 + 1]]
                bbox = (min(xs), min(ys), max(xs), max(ys))
                txt_raw = txt_raw.strip()
                text = decode_text(txt_raw, font).strip()
                text = re.sub(r"\s+", " ", text)
                # loại trùng (chữ đậm giả: vẽ lặp lệch nhẹ)
                c = ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)
                dup = False
                for (t2, c2, s2) in seen:
                    if t2 == text and abs(c2[0] - c[0]) < 0.45 and abs(c2[1] - c[1]) < 0.45:
                        dup = True
                        break
                if dup:
                    continue
                seen.append((text, c, size))
                items.append(TextItem(len(items), text, txt_raw, font, size, d, p0, p1, bbox,
                                      [(txt_raw, p0, p1)], bold))
    return merge_adjacent(items)


def merge_adjacent(items):
    """Gộp các mục chữ liền nhau trên cùng đường chân (vd 'R' + '15' bị PDF tách thành 2 dòng)."""
    groups = {}
    for t in items:
        key = (round(float(t.d[0]), 2), round(float(t.d[1]), 2))
        groups.setdefault(key, []).append(t)
    out = []
    for key, g in groups.items():
        d = g[0].d
        n = g[0].n
        # sắp theo khoảng cách vuông góc rồi theo vị trí dọc
        g.sort(key=lambda t: (float(np.dot(t.p0, n)), float(np.dot(t.p0, d))))
        used = [False] * len(g)
        for i, a in enumerate(g):
            if used[i]:
                continue
            used[i] = True
            while True:
                best, bj = None, None
                for j in range(len(g)):
                    if used[j]:
                        continue
                    b = g[j]
                    s = float(np.dot(b.p0 - a.p0, n))
                    if s > 0.3:
                        continue
                    if s < -0.3 or abs(a.size - b.size) > 0.15 * a.size:
                        continue
                    gap = float(np.dot(b.p0 - a.p1, d))
                    if -0.3 <= gap <= 0.3 * a.size and (best is None or gap < best):
                        best, bj = gap, j
                if bj is None:
                    break
                b = g[bj]
                used[bj] = True
                sep = "" if best < 0.22 * a.size else " "
                a.text = a.text + sep + b.text
                a.raw = a.raw + sep + b.raw
                a.p1 = b.p1
                a.bbox = (min(a.bbox[0], b.bbox[0]), min(a.bbox[1], b.bbox[1]), max(a.bbox[2], b.bbox[2]),
                          max(a.bbox[3], b.bbox[3]))
                a.spans += b.spans
            out.append(a)
    for i, t in enumerate(out):
        t.id = i
    return out
