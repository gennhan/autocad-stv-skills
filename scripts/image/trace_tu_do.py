# -*- coding: utf-8 -*-
"""W2 chế độ tự do: đồ nét ảnh BẤT KỲ (ảnh chụp màn hình CAD nền tối, phác thảo, sơ đồ, ảnh không có khung khổ giấy)
thành spec visual-trace. Không nắn khung, không đọc khổ giấy.

Trình tự: tách mực theo cực tính (nét tối trên nền sáng / nét sáng trên nền tối, tự nhận) → cắt theo vùng có mực →
đoạn thẳng (Hough xác suất, bắt ngang/đứng trong ±snap°) → khớp lại từng đoạn theo tâm nét (bình phương nhỏ nhất
trên pixel mực, sub-pixel) và gộp đoạn thẳng hàng ở mọi góc (nét xiên mảnh bị Hough cắt bậc thang) → đường tròn (tùy
chọn, khớp lại tâm/bán kính) → phần mực còn lại: bỏ mảnh dư nằm dọc nét đã dò, mảnh mảnh-thẳng thành đoạn thẳng,
còn lại thành polyline theo đường viền (contour). Tọa độ theo tâm pixel (cột i ↔ i + 0,5 px): pixel × mm_px (mm)
hoặc pixel (unitless).
Kế thừa ý tưởng image_to_dxf_open_source của repo tham khảo (NOTICE.md); mã viết lại."""
import math

import cv2
import numpy as np


def ink_mask(img, polarity="auto", threshold=None, min_raw=12):
    """(mặt nạ mực 255, cực tính dùng). sang = nét sáng trên nền tối (ảnh chụp màn hình CAD)."""
    g = cv2.GaussianBlur(img, (3, 3), 0)
    if polarity == "auto":
        polarity = "sang" if float(np.median(g)) < 110 else "toi"
    flag = cv2.THRESH_BINARY if polarity == "sang" else cv2.THRESH_BINARY_INV
    if threshold is None:
        t, m = cv2.threshold(g, 0, 255, flag + cv2.THRESH_OTSU)
    else:
        t = threshold - 1                # --nguong: sang = mức xám ≥ ngưỡng, toi = mức xám < ngưỡng
        _, m = cv2.threshold(g, t, 255, flag)
    # nét 1 px không khử răng cưa (AutoCAD chụp màn hình): làm mờ 3×3 làm đoạn chéo nhạt dưới ngưỡng → đứt.
    # Lấy lại pixel ngưỡng trên ảnh gốc khi chúng thuộc một mảng liền ≥ min_raw px (chấm nhiễu nhỏ hơn bị bỏ).
    _, raw = cv2.threshold(img, t, 255, flag)
    n, lab, st, _ = cv2.connectedComponentsWithStats(raw, connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] >= min_raw
    return cv2.bitwise_or(m, np.where(keep[lab], 255, 0).astype(np.uint8)), polarity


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


def _ink_points(mask):
    ys, xs = np.nonzero(mask)
    return xs.astype(np.float64), ys.astype(np.float64)


def stroke_width(mask):
    """Bề rộng nét ước lượng (px): 2 × trung vị khoảng cách tới nền tại các điểm sống (cực đại địa phương)."""
    m = (mask > 0).astype(np.uint8)
    if not m.any():
        return 1.0
    dt = cv2.distanceTransform(m, cv2.DIST_L2, 3)
    ridge = (dt >= cv2.dilate(dt, np.ones((3, 3), np.uint8))) & (m > 0)
    v = dt[ridge]
    return float(max(1.0, 2.0 * np.median(v) - 1.0)) if len(v) else 1.0


def _refit_line(seg, xs, ys, band):
    """Khớp lại đoạn theo pixel mực trong dải ±band quanh nó: ngang/đứng → trung bình hàng/cột; xiên → fitLine.
    Đầu mút = hình chiếu xa nhất của pixel đã chọn. Không đủ pixel → giữ nguyên."""
    x1, y1, x2, y2 = seg
    L = math.hypot(x2 - x1, y2 - y1)
    if L < 1e-9:
        return seg
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    t = (xs - x1) * ux + (ys - y1) * uy
    d = -(xs - x1) * uy + (ys - y1) * ux
    sel = (np.abs(d) <= band) & (t >= -band) & (t <= L + band)
    if sel.sum() < 3:
        return seg
    px, py = xs[sel], ys[sel]
    if abs(y1 - y2) < 1e-6:                                  # ngang
        y = float(np.mean(py))
        return float(px.min()), y, float(px.max()), y
    if abs(x1 - x2) < 1e-6:                                  # đứng
        x = float(np.mean(px))
        return x, float(py.min()), x, float(py.max())
    vx, vy, cx, cy = cv2.fitLine(np.column_stack([px, py]).astype(np.float32), cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
    if vx * ux + vy * uy < 0:
        vx, vy = -vx, -vy
    tt = (px - cx) * vx + (py - cy) * vy
    return (float(cx + vx * tt.min()), float(cy + vy * tt.min()), float(cx + vx * tt.max()), float(cy + vy * tt.max()))


def _fit_pixels(segs, xs, ys, band):
    """Pixel mực trong dải ±band quanh một trong các đoạn → (px, py)."""
    sel = np.zeros(len(xs), bool)
    for sg in segs:
        sel |= _dist_seg(xs, ys, sg) <= band
    return xs[sel], ys[sel]


def _fit_segment(px, py, snap_deg):
    """Đoạn khớp bình phương nhỏ nhất qua các pixel, đầu mút là hình chiếu xa nhất; gần ngang/đứng thì nắn.
    Trả (đoạn, sai lệch pháp tuyến p95)."""
    vx, vy, cx, cy = cv2.fitLine(np.column_stack([px, py]).astype(np.float32), cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
    a = math.degrees(math.atan2(vy, vx)) % 180
    if min(a, 180 - a) <= snap_deg:
        y = float(np.mean(py))
        return (float(px.min()), y, float(px.max()), y), float(np.percentile(np.abs(py - y), 95))
    if abs(a - 90) <= snap_deg:
        x = float(np.mean(px))
        return (x, float(py.min()), x, float(py.max())), float(np.percentile(np.abs(px - x), 95))
    tt = (px - cx) * vx + (py - cy) * vy
    res = np.abs(-(px - cx) * vy + (py - cy) * vx)
    return ((float(cx + vx * tt.min()), float(cy + vy * tt.min()), float(cx + vx * tt.max()),
             float(cy + vy * tt.max())), float(np.percentile(res, 95)))


def _merge_fit(lines, xs, ys, band, gap=12.0, ang=4.0, snap_deg=1.5):
    """Gộp hai đoạn gần cùng phương (lệch ≤ ang°), nối tiếp nhau (hở ≤ gap px, lệch pháp tuyến ≤ band + 1 px) khi
    pixel của cả hai khớp được MỘT đoạn thẳng (sai lệch p95 ≤ band). Bắt được nét xiên mảnh mà Hough cắt thành các
    bậc ngang/đứng ngắn (mỗi bậc lệch 1 px): gộp dần từng cặp kề nhau, đoạn chung nghiêng theo dần."""
    segs = [tuple(l) for l in lines]
    changed = True
    while changed:
        changed = False
        n = len(segs)
        for i in range(n):
            ax1, ay1, ax2, ay2 = segs[i]
            La = math.hypot(ax2 - ax1, ay2 - ay1)
            if La < 1e-9:
                continue
            ux, uy = (ax2 - ax1) / La, (ay2 - ay1) / La
            for j in range(n):
                if j == i:
                    continue
                bx1, by1, bx2, by2 = segs[j]
                Lb = math.hypot(bx2 - bx1, by2 - by1)
                if Lb < 1e-9:
                    continue
                if abs(((bx2 - bx1) * ux + (by2 - by1) * uy) / Lb) < math.cos(math.radians(ang)):
                    continue
                tb = sorted((x - ax1) * ux + (y - ay1) * uy for x, y in ((bx1, by1), (bx2, by2)))
                if tb[0] > La + gap or tb[1] < -gap:
                    continue
                # đầu gần nhất của b phải nằm sát đường kéo dài của a
                near = min(((bx1, by1), (bx2, by2)), key=lambda q: min(abs((q[0] - ax1) * ux + (q[1] - ay1) * uy),
                                                                      abs((q[0] - ax2) * ux + (q[1] - ay2) * uy)))
                if abs(-(near[0] - ax1) * uy + (near[1] - ay1) * ux) > band + 1.0:
                    continue
                px, py = _fit_pixels([segs[i], segs[j]], xs, ys, band)
                if len(px) < 3:
                    continue
                seg, res = _fit_segment(px, py, snap_deg)
                if res > band:
                    continue
                segs[i] = seg
                del segs[j]
                changed = True
                break
            if changed:
                break
    return segs


def _snap_junctions(lines, tol):
    """Đầu mút nằm trong tol px của một đoạn khác (góc chữ nhật, chữ T) → dời về đúng giao điểm của hai đường:
    độ dày nét làm đầu mút lố/thiếu nửa bề rộng nét."""
    out = [list(l) for l in lines]
    for i, a in enumerate(out):
        for end in (0, 1):
            px, py = a[2 * end], a[2 * end + 1]
            best = None
            for j, b in enumerate(lines):
                if j == i:
                    continue
                d = float(_dist_seg(np.array([px]), np.array([py]), b)[0])
                if d > tol:
                    continue
                x1, y1, x2, y2 = a
                x3, y3, x4, y4 = b
                den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
                if abs(den) < 1e-9:
                    continue
                t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
                ix, iy = x1 + t * (x2 - x1), y1 + t * (y2 - y1)
                if math.hypot(ix - px, iy - py) <= tol and (best is None or d < best[0]):
                    best = (d, ix, iy)
            if best:
                a[2 * end], a[2 * end + 1] = best[1], best[2]
    return [tuple(l) for l in out]


def _refit_circle(c, xs, ys, band):
    """Khớp lại đường tròn (Kåsa, bình phương nhỏ nhất đại số) trên pixel mực trong vành ±band quanh nó."""
    cx, cy, r = c
    d = np.hypot(xs - cx, ys - cy)
    sel = np.abs(d - r) <= band
    if sel.sum() < 12:
        return c
    px, py = xs[sel], ys[sel]
    A = np.column_stack([px, py, np.ones_like(px)])
    b = px ** 2 + py ** 2
    (a0, a1, a2), *_ = np.linalg.lstsq(A, b, rcond=None)
    ncx, ncy = a0 / 2, a1 / 2
    nr = math.sqrt(max(a2 + ncx ** 2 + ncy ** 2, 0.0))
    if abs(nr - r) > band * 2 or math.hypot(ncx - cx, ncy - cy) > band * 2:
        return c
    return float(ncx), float(ncy), float(nr)


def _ring_hits(m, c, n, r0, r1):
    """Với n hướng quanh tâm: hướng nào có mực trong khoảng bán kính [r0, r1]."""
    cx, cy, _ = c
    H, W = m.shape
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    hit = np.zeros(n, bool)
    for rr in np.arange(r0, r1 + 1e-9, 0.5):
        x = np.round(cx + rr * np.cos(a)).astype(int)
        y = np.round(cy + rr * np.sin(a)).astype(int)
        ok = (x >= 0) & (x < W) & (y >= 0) & (y < H)
        hit[ok] |= m[y[ok], x[ok]] > 0
    return hit


def _is_ring(m, c, sw, min_r):
    """Ứng viên HoughCircles có phải đường tròn vẽ thật không (thay vì nét chữ 0, 6, 8, Đ, nét cong của chữ):
    - bán kính ≥ 3,5 lần bề rộng nét (chữ in nhỏ hơn nhiều so với nét của nó);
    - ≥ 90 % hướng có mực đúng trên vành ±(nét/2 + 0,75 px);
    - không vừa có mực dày đặc bên trong vừa có mực quanh ngoài (cụm chữ). Vòng đồng tâm, đường tâm cắt qua
      chỉ làm một trong hai phía có mực nên vẫn giữ."""
    r = c[2]
    if r < max(min_r, 3.5 * sw):
        return False
    n = max(72, int(2 * math.pi * r / 1.5))
    tol = sw / 2 + 0.75
    if _ring_hits(m, c, n, r - tol, r + tol).mean() < 0.9:
        return False
    inner = _ring_hits(m, c, n, r * 0.25, r - sw - 2).mean() if r - sw - 2 > r * 0.25 else 0.0
    outer = _ring_hits(m, c, n, r + sw + 2, r + sw + 2 + max(3.0, r * 0.3)).mean()
    return not (inner >= 0.6 and outer >= 0.2)


def _dist_seg(px, py, seg):
    x1, y1, x2, y2 = seg
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return np.hypot(px - x1, py - y1)
    t = np.clip(((px - x1) * dx + (py - y1) * dy) / L2, 0.0, 1.0)
    return np.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _near_traced(pts, lines, circ, tol):
    """Tỷ lệ điểm của contour nằm trong tol px của một nét đã dò (đoạn thẳng hoặc đường tròn)."""
    px, py = pts[:, 0].astype(np.float64), pts[:, 1].astype(np.float64)
    best = np.full(len(px), np.inf)
    for seg in lines:
        best = np.minimum(best, _dist_seg(px, py, seg))
    for cx, cy, r in circ:
        best = np.minimum(best, np.abs(np.hypot(px - cx, py - cy) - r))
    return float(np.mean(best <= tol)) if len(px) else 1.0


def trace(mask, min_len=22, max_gap=5, hough_thr=45, snap_deg=1.5, circles=True, min_r=5, max_r=90,
          contours=True, min_area=6.0, eps_ratio=0.003, max_vertices=180):
    """Trả {lines: [(x1,y1,x2,y2)], circles: [(cx,cy,r)], polylines: [[(x,y)…]], stats} theo pixel ảnh."""
    m = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    sw = stroke_width(m)
    band = max(1.5, sw / 2 + 1.0)
    t = int(max(3, 2 * math.ceil(sw / 2) + 3))             # xóa rộng hơn nét để không còn viền mực sót
    xs, ys = _ink_points(m)
    # đường tròn trước: xóa khỏi mặt nạ để Hough không bắt dây cung giả trên cung tròn
    circ, rejected = [], 0
    if circles:
        c = cv2.HoughCircles(cv2.GaussianBlur(m, (5, 5), 1.2), cv2.HOUGH_GRADIENT_ALT, 1.5, max(min_r * 2, 8),
                             param1=300, param2=0.75, minRadius=min_r, maxRadius=max_r)
        if c is not None:
            cand = [_refit_circle(tuple(map(float, x)), xs, ys, band + 1.0) for x in c[0]]
            circ = [x for x in cand if _is_ring(m, x, sw, min_r)]
            rejected = len(cand) - len(circ)
    m_lines = m.copy()
    for cx, cy, r in circ:
        cv2.circle(m_lines, (int(round(cx)), int(round(cy))), int(round(r)), 0, t)
    lx, ly = _ink_points(m_lines)
    # bước góc 0,25°; đoạn bậc thang của nét xiên mảnh được gộp lại bằng khớp pixel (_merge_fit)
    raw = cv2.HoughLinesP(m_lines, 1, np.pi / 720, hough_thr, minLineLength=min_len, maxLineGap=max_gap)
    lines = _merge([_snap(l, snap_deg) for l in raw.reshape(-1, 4)] if raw is not None else [])
    lines = [_refit_line(l, lx, ly, band) for l in lines]
    lines = _merge_fit(lines, lx, ly, band, gap=max_gap * 2, snap_deg=snap_deg)
    rest = m.copy()
    for x1, y1, x2, y2 in lines:
        cv2.line(rest, (int(round(x1)), int(round(y1))), (int(round(x2)), int(round(y2))), 0, t)
    for cx, cy, r in circ:
        cv2.circle(rest, (int(round(cx)), int(round(cy))), int(round(r)), 0, t)
    polys, dropped, extra = [], 0, []
    if contours:
        cnts, _ = cv2.findContours(rest, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        for c in cnts:
            if cv2.contourArea(c) < min_area and cv2.arcLength(c, True) < 10:
                continue
            pts = c.reshape(-1, 2)
            # mảnh dư dọc nét đã dò (viền nét dày, bậc thang của nét xiên, vành đường tròn) → bỏ
            if _near_traced(pts, lines, circ, t / 2 + 1.5) >= 0.9:
                dropped += 1
                continue
            (rcx, rcy), (rw, rh), _ = cv2.minAreaRect(c)
            ap = cv2.approxPolyDP(c, eps_ratio * cv2.arcLength(c, True) + 0.8, True)
            if min(rw, rh) <= sw + 2 and (max(rw, rh) >= min_len / 2 or len(ap) <= 2):
                # mảnh mảnh và thẳng (cả khúc ngắn giữa hai vòng tròn, đầu nét xiên) → đoạn thẳng theo tâm nét,
                # để _merge_fit nối với đoạn cùng phương
                bx, by, bw, bh = cv2.boundingRect(c)
                sub = rest[by:by + bh, bx:bx + bw]
                sy, sx = np.nonzero(sub)
                vx, vy, cx, cy = cv2.fitLine(np.column_stack([sx + bx, sy + by]).astype(np.float32),
                                             cv2.DIST_L2, 0, 0.01, 0.01).ravel()
                tt = (sx + bx - cx) * vx + (sy + by - cy) * vy
                extra.append((float(cx + vx * tt.min()), float(cy + vy * tt.min()),
                              float(cx + vx * tt.max()), float(cy + vy * tt.max())))
                continue
            if 2 <= len(ap) <= max_vertices:
                polys.append([tuple(map(float, p[0])) for p in ap])
    if extra:
        lines = _merge_fit(lines + extra, lx, ly, band, gap=max_gap * 2, snap_deg=snap_deg)
    lines = _snap_junctions(lines, sw / 2 + 1.5)
    return {"lines": lines, "circles": circ, "polylines": polys,
            "stats": {"duong_thang": len(lines), "duong_tron": len(circ), "polyline": len(polys),
                      "bo_manh_du": dropped, "duong_tron_loai": rejected, "be_rong_net_px": round(sw, 2)}}


def to_spec(tr, shape, box, mm_px=None, title="anh"):
    """Spec visual-trace: gốc góc dưới-trái vùng cắt, y lên. mm_px None → unitless (1 đơn vị = 1 px)."""
    x0, y0, x1, y1 = box
    k = float(mm_px or 1.0)
    H = y1 - y0

    def P(x, y):                       # tâm pixel: cột x phủ [x, x+1) → tọa độ x + 0,5
        return [round((x + 0.5 - x0) * k, 4), round((H - (y + 0.5 - y0)) * k, 4)]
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
        return int(round(p[0] / k + x0 - 0.5)), int(round(y0 + H - p[1] / k - 0.5))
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
