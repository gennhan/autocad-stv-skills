# -*- coding: utf-8 -*-
"""W2 chế độ tự do: đồ nét ảnh BẤT KỲ (ảnh chụp màn hình CAD nền tối, phác thảo, sơ đồ, ảnh không có khung khổ giấy)
thành spec visual-trace. Không nắn khung, không đọc khổ giấy.

Trình tự: tách mực theo cực tính (nét tối trên nền sáng / nét sáng trên nền tối, tự nhận) → cắt theo vùng có mực →
đoạn thẳng (Hough xác suất, bắt ngang/đứng trong ±snap°, gộp đoạn trùng) → đường tròn (tùy chọn) → phần mực còn lại
thành polyline theo đường viền (contour). Tọa độ: pixel × mm_px (mm) hoặc pixel (unitless).
Kế thừa ý tưởng image_to_dxf_open_source của repo tham khảo (NOTICE.md); mã viết lại."""
import math

import cv2
import numpy as np


def ink_mask(img, polarity="auto", threshold=None):
    """(mặt nạ mực 255, cực tính dùng). sang = nét sáng trên nền tối (ảnh chụp màn hình CAD)."""
    g = cv2.GaussianBlur(img, (3, 3), 0)
    if polarity == "auto":
        polarity = "sang" if float(np.median(g)) < 110 else "toi"
    if threshold is None:
        flag = cv2.THRESH_BINARY if polarity == "sang" else cv2.THRESH_BINARY_INV
        _, m = cv2.threshold(g, 0, 255, flag + cv2.THRESH_OTSU)
    else:
        m = np.where(g >= threshold, 255, 0) if polarity == "sang" else np.where(g < threshold, 255, 0)
        m = m.astype(np.uint8)
    return m, polarity


def crop_box(mask, margin=4):
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return 0, 0, mask.shape[1], mask.shape[0]
    return (max(0, xs.min() - margin), max(0, ys.min() - margin), min(mask.shape[1], xs.max() + margin + 1),
            min(mask.shape[0], ys.max() + margin + 1))


def _snap(l, deg):
    x1, y1, x2, y2 = map(float, l)
    a = math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180
    if min(a, 180 - a) <= deg:
        y = (y1 + y2) / 2
        return x1, y, x2, y
    if abs(a - 90) <= deg:
        x = (x1 + x2) / 2
        return x, y1, x, y2
    return x1, y1, x2, y2


def _merge(lines, tol=2.0):
    """Gộp đoạn ngang/đứng thẳng hàng chồng nhau (Hough hay trả nhiều đoạn cho một nét dày)."""
    out, used = [], [False] * len(lines)
    for i, a in enumerate(lines):
        if used[i]:
            continue
        x1, y1, x2, y2 = a
        hor, ver = abs(y1 - y2) < 1e-6, abs(x1 - x2) < 1e-6
        if not (hor or ver):
            out.append(a)
            continue
        lo, hi = (min(x1, x2), max(x1, x2)) if hor else (min(y1, y2), max(y1, y2))
        c = y1 if hor else x1
        for j in range(i + 1, len(lines)):
            if used[j]:
                continue
            b = lines[j]
            if hor and abs(b[1] - b[3]) < 1e-6 and abs(b[1] - c) <= tol:
                blo, bhi = min(b[0], b[2]), max(b[0], b[2])
            elif ver and abs(b[0] - b[2]) < 1e-6 and abs(b[0] - c) <= tol:
                blo, bhi = min(b[1], b[3]), max(b[1], b[3])
            else:
                continue
            if blo <= hi + tol and bhi >= lo - tol:
                lo, hi = min(lo, blo), max(hi, bhi)
                used[j] = True
        out.append((lo, c, hi, c) if hor else (c, lo, c, hi))
    return out


def trace(mask, min_len=22, max_gap=5, hough_thr=45, snap_deg=1.5, circles=False, min_r=5, max_r=90,
          contours=True, min_area=6.0, eps_ratio=0.003, max_vertices=180):
    """Trả {lines: [(x1,y1,x2,y2)], circles: [(cx,cy,r)], polylines: [[(x,y)…]], stats} theo pixel ảnh."""
    m = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    raw = cv2.HoughLinesP(m, 1, np.pi / 180, hough_thr, minLineLength=min_len, maxLineGap=max_gap)
    lines = _merge([_snap(l, snap_deg) for l in raw.reshape(-1, 4)] if raw is not None else [])
    circ = []
    if circles:
        c = cv2.HoughCircles(cv2.GaussianBlur(m, (5, 5), 1.2), cv2.HOUGH_GRADIENT_ALT, 1.5, max(min_r * 2, 8),
                             param1=300, param2=0.75, minRadius=min_r, maxRadius=max_r)
        if c is not None:
            circ = [tuple(map(float, x)) for x in c[0]]
    rest = m.copy()
    t = 3
    for x1, y1, x2, y2 in lines:
        cv2.line(rest, (int(round(x1)), int(round(y1))), (int(round(x2)), int(round(y2))), 0, t)
    for cx, cy, r in circ:
        cv2.circle(rest, (int(round(cx)), int(round(cy))), int(round(r)), 0, t)
    polys = []
    if contours:
        cnts, _ = cv2.findContours(rest, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            if cv2.contourArea(c) < min_area and cv2.arcLength(c, True) < 10:
                continue
            ap = cv2.approxPolyDP(c, eps_ratio * cv2.arcLength(c, True) + 0.8, True)
            if 2 <= len(ap) <= max_vertices:
                polys.append([tuple(map(float, p[0])) for p in ap])
    return {"lines": lines, "circles": circ, "polylines": polys,
            "stats": {"duong_thang": len(lines), "duong_tron": len(circ), "polyline": len(polys)}}


def to_spec(tr, shape, box, mm_px=None, title="anh"):
    """Spec visual-trace: gốc góc dưới-trái vùng cắt, y lên. mm_px None → unitless (1 đơn vị = 1 px)."""
    x0, y0, x1, y1 = box
    k = float(mm_px or 1.0)
    H = y1 - y0

    def P(x, y):
        return [round((x - x0) * k, 4), round((H - (y - y0)) * k, 4)]
    ev = "scaled" if mm_px else "inferred"
    ents = []
    for i, (a, b, c, d) in enumerate(tr["lines"]):
        ents.append({"id": f"L{i + 1}", "type": "line", "layer": "Net dam", "start": P(a, b), "end": P(c, d),
                     "evidence_level": ev})
    for i, (cx, cy, r) in enumerate(tr["circles"]):
        ents.append({"id": f"C{i + 1}", "type": "circle", "layer": "Net dam", "center": P(cx, cy),
                     "radius": round(r * k, 4), "evidence_level": ev})
    for i, pts in enumerate(tr["polylines"]):
        ents.append({"id": f"P{i + 1}", "type": "polyline", "layer": "Net manh", "points": [P(x, y) for x, y in pts],
                     "closed": len(pts) > 2, "evidence_level": ev})
    return {"schema": "stv.dwg/1.0",
            "metadata": {"title": title, "units": "mm" if mm_px else "unitless", "profile": "visual-trace",
                         "nguon": "W2 tự do (đồ nét ảnh)"},
            "source": {"pixel_size": [int(shape[1]), int(shape[0])], "crop": [int(v) for v in box],
                       "mm_tren_px": mm_px},
            "calibration": [{"id": "ty-le-px", "method": "visual-only" if not mm_px else "sheet-scale",
                             "value": k, "evidence_level": ev}],
            "entities": ents}


def rasterize(spec, shape, box, mm_px=None, thick=2):
    """Vẽ lại entity spec về ảnh pixel nguồn (mực = 0 trên nền trắng) để chồng hình."""
    img = np.full(shape[:2], 255, np.uint8)
    x0, y0, x1, y1 = box
    k = float(mm_px or 1.0)
    H = y1 - y0

    def P(p):
        return int(round(p[0] / k + x0)), int(round(y0 + H - p[1] / k))
    for e in spec["entities"]:
        t = e["type"]
        if t == "line":
            cv2.line(img, P(e["start"]), P(e["end"]), 0, thick)
        elif t == "circle":
            cv2.circle(img, P(e["center"]), int(round(e["radius"] / k)), 0, thick)
        elif t == "polyline":
            pts = np.array([P(p) for p in e["points"]], np.int32)
            cv2.polylines(img, [pts], bool(e.get("closed")), 0, thick)
        elif t == "arc":
            c = P(e["center"])
            r = int(round(e["radius"] / k))
            a0, a1 = e["start_angle"], e["end_angle"]
            if a1 < a0:
                a1 += 360
            cv2.ellipse(img, c, (r, r), 0, -a1, -a0, 0, thick)
        elif t == "hatch" and str(e.get("pattern", "")).upper() == "SOLID":
            cv2.fillPoly(img, [np.array([P(p) for p in loop], np.int32) for loop in e["boundary"]], 0)
    return img
