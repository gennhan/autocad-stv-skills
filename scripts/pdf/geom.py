# -*- coding: utf-8 -*-
# Port nguyên văn từ pdfparse/geom.py của dự án XCH37 (BV XCH37/0.3D/_Quan ly/scripts, bản 09/12/2026).
# Sửa ở đây phải ghi vào CHANGELOG; giữ API như bản gốc để đối chiếu. Chỗ sửa đánh dấu [STV].
"""Đọc nét vector của trang PDF sang hệ tờ hiển thị (mm, gốc trên-trái, trục y xuống – giống PNG bước 1),
ước lượng bước lượng tử tọa độ, ghép đoạn thành polyline, khớp đường thẳng / cung / đường tròn."""
import math

import numpy as np
import pymupdf

from .common import PT2MM


# ----------------------------------------------------------------------------------------------- đọc
class Prim:
    """Một polyline (nét) lấy từ một path của get_drawings()."""
    __slots__ = ("id", "path", "ptype", "width", "wcls", "color", "fill", "pts", "closed", "cls", "length",
                 "bbox", "straight", "p0", "p1", "u", "view", "info", "seq", "dashes")

    def __init__(self, pid, path, ptype, width, color, fill, pts, closed, seq):
        self.id = pid
        self.path = path
        self.ptype = ptype
        self.width = width
        self.wcls = ""
        self.color = color
        self.fill = fill
        self.pts = pts
        self.closed = closed
        self.cls = ""
        self.view = None
        self.info = None
        self.seq = seq
        d = np.diff(pts, axis=0)
        self.length = float(np.hypot(d[:, 0], d[:, 1]).sum()) if len(pts) > 1 else 0.0
        self.bbox = (float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max()))
        self.p0 = pts[0]
        self.p1 = pts[-1]
        self.straight = False
        self.u = None
        self.dashes = None     # [STV] mẫu nét đứt của path PDF ("[a b ...] phase"), None nếu nét liền

    def set_straight(self, tol):
        """Nét thẳng nếu mọi điểm nằm trong tol của dây cung đầu-cuối."""
        if self.closed or len(self.pts) < 2:
            return
        a, b = self.pts[0], self.pts[-1]
        v = b - a
        L = math.hypot(v[0], v[1])
        if L < 1e-6:
            return
        if len(self.pts) > 2:
            w = self.pts[1:-1] - a
            dev = np.abs(w[:, 0] * v[1] - w[:, 1] * v[0]) / L
            if dev.max() > tol:
                return
            t = (w[:, 0] * v[0] + w[:, 1] * v[1]) / L
            if t.min() < -tol or t.max() > L + tol:
                return
        self.straight = True
        self.u = v / L


def _color(c):
    if not c:
        return None
    return tuple(round(float(x), 3) for x in c)


def estimate_quantum(raw_vals):
    """Bước lưới tọa độ (pt) của trình xuất PDF: thử 0.48/0.24/0.12/0.06 pt, cho phép lệch gốc.
    Trả về (q_pt, tỷ lệ điểm nằm trên lưới)."""
    if sum(len(v) for v in raw_vals) < 20:
        return 0.01, 0.0
    best = (0.01, 0.0)
    for q in (0.48, 0.24, 0.12, 0.06):
        okall = []
        for v in raw_vals:
            v = np.asarray(v)
            if len(v) < 10:
                continue
            r = np.mod(v / q, 1.0)
            # gốc lưới = mode của phần dư
            hist, edges = np.histogram(r, bins=50, range=(0, 1))
            k = int(np.argmax(hist))
            off = (edges[k] + edges[k + 1]) / 2
            dd = np.abs(((r - off + 0.5) % 1.0) - 0.5)
            okall.append(float(np.mean(dd < 0.06)))
        if okall and min(okall) >= 0.9:
            return q, min(okall)
    return best


def read_paths(page):
    """Trả về (prims, fills, q_mm). prims: các polyline nét vẽ (stroke) + polyline của path tô (fill) để
    phân loại mũi tên/chữ; tọa độ đã đổi sang hệ hiển thị mm. Loại trùng path giống hệt nhau."""
    m = page.rotation_matrix
    a, b, c, d, e, f = m.a, m.b, m.c, m.d, m.e, m.f
    drawings = page.get_drawings()
    prims = []
    seen = set()
    raw_x, raw_y = [], []
    pid = 0
    for di, p in enumerate(drawings):
        ptype = p.get("type") or "s"
        width = float(p.get("width") or 0.0)
        color = _color(p.get("color"))
        fill = _color(p.get("fill"))
        polys = []
        cur = []
        last = None

        def flush():
            if len(cur) >= 2:
                polys.append([cur[:], False])

        for it in p["items"]:
            op = it[0]
            if op == "l":
                p1, p2 = it[1], it[2]
                if last is None or abs(last.x - p1.x) > 1e-3 or abs(last.y - p1.y) > 1e-3:
                    flush()
                    cur = [(p1.x, p1.y)]
                cur.append((p2.x, p2.y))
                last = p2
                raw_x += [p1.x, p2.x]
                raw_y += [p1.y, p2.y]
            elif op == "c":
                p1, c1, c2, p2 = it[1], it[2], it[3], it[4]
                if last is None or abs(last.x - p1.x) > 1e-3 or abs(last.y - p1.y) > 1e-3:
                    flush()
                    cur = [(p1.x, p1.y)]
                for t in np.linspace(0, 1, 9)[1:]:
                    mt = 1 - t
                    x = mt ** 3 * p1.x + 3 * mt * mt * t * c1.x + 3 * mt * t * t * c2.x + t ** 3 * p2.x
                    y = mt ** 3 * p1.y + 3 * mt * mt * t * c1.y + 3 * mt * t * t * c2.y + t ** 3 * p2.y
                    cur.append((x, y))
                last = p2
            elif op == "re":
                flush()
                cur = []
                r = it[1]
                pts = [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1), (r.x0, r.y0)]
                polys.append([pts, True])
                last = None
                raw_x += [r.x0, r.x1]
                raw_y += [r.y0, r.y1]
            elif op == "qu":
                flush()
                cur = []
                q = it[1]
                pts = [(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y), (q.ul.x, q.ul.y)]
                polys.append([pts, True])
                last = None
        flush()
        if p.get("closePath") and polys and not polys[-1][1]:
            open_ix = [i for i, q in enumerate(polys) if not q[1]]
            if len(open_ix) > 1:
                # T7: path đóng nhưng bị tách thành nhiều đoạn (điểm nối lệch > 1e-3 pt): đóng là nối đoạn cuối với
                # đoạn đầu của path thành vòng – không được nối đoạn cuối về điểm đầu của chính nó (sinh dây cung giả)
                first, last_ = polys[open_ix[0]], polys[open_ix[-1]]
                last_[0] = last_[0] + first[0]
                polys.pop(open_ix[0])
            else:
                pts = polys[-1][0]
                if abs(pts[0][0] - pts[-1][0]) > 1e-3 or abs(pts[0][1] - pts[-1][1]) > 1e-3:
                    pts.append(pts[0])
                polys[-1][1] = True
        for pts, closed in polys:
            arr = np.array(pts, dtype=float)
            x = (arr[:, 0] * a + arr[:, 1] * c + e) * PT2MM
            y = (arr[:, 0] * b + arr[:, 1] * d + f) * PT2MM
            arr = np.column_stack([x, y])
            # bỏ điểm trùng liên tiếp
            if len(arr) > 1:
                keep = np.ones(len(arr), bool)
                keep[1:] = np.hypot(np.diff(arr[:, 0]), np.diff(arr[:, 1])) > 1e-5
                arr = arr[keep]
            if len(arr) < 2:
                continue
            if abs(arr[0, 0] - arr[-1, 0]) < 1e-4 and abs(arr[0, 1] - arr[-1, 1]) < 1e-4 and len(arr) > 2:
                closed = True
            # khóa loại trùng (path vẽ nhiều lần, có thể đảo chiều)
            r = np.round(arr, 2)
            k1 = r.tobytes()
            k2 = r[::-1].tobytes()
            key = (ptype, round(width, 2), color, fill, min(k1, k2))
            if key in seen:
                continue
            seen.add(key)
            prims.append(Prim(pid, di, ptype, width, color, fill, arr, closed, p.get("seqno", di)))
            prims[-1].dashes = _dash_values(p.get("dashes"))
            pid += 1
    qpt, frac = estimate_quantum([raw_x[:200000], raw_y[:200000]])
    return prims, qpt * PT2MM, frac


def _dash_values(d):
    """[STV] '[3 1] 0' → (3.0, 1.0); nét liền ('[] 0', None) → None."""
    if not d:
        return None
    import re
    m = re.match(r"\s*\[([^\]]*)\]", str(d))
    vals = tuple(float(x) for x in m.group(1).split()) if m else ()
    return vals if vals and any(v > 0 for v in vals) else None


# ----------------------------------------------------------------------------------------------- khớp
def fit_circle(P):
    """Khớp đường tròn bình phương tối thiểu (Kasa + Gauss-Newton). Trả (cx, cy, r, max_res)."""
    P = np.asarray(P, float)
    if len(P) < 3:
        return None
    x, y = P[:, 0], P[:, 1]
    mx, my = x.mean(), y.mean()
    u, v = x - mx, y - my
    A = np.column_stack([u, v, np.ones_like(u)])
    bb = u * u + v * v
    try:
        sol, *_ = np.linalg.lstsq(A, bb, rcond=None)
    except np.linalg.LinAlgError:
        return None
    cx, cy = sol[0] / 2, sol[1] / 2
    r2 = sol[2] + cx * cx + cy * cy
    if not np.isfinite(r2) or r2 <= 0:
        return None
    r = math.sqrt(r2)
    # Gauss-Newton hình học
    for _ in range(6):
        dx, dy = u - cx, v - cy
        di = np.hypot(dx, dy)
        di[di < 1e-12] = 1e-12
        res = di - r
        J = np.column_stack([-dx / di, -dy / di, -np.ones_like(di)])
        try:
            step, *_ = np.linalg.lstsq(J, -res, rcond=None)
        except np.linalg.LinAlgError:
            break
        cx, cy, r = cx + step[0], cy + step[1], r + step[2]
        if abs(step).max() < 1e-7:
            break
    if not (np.isfinite(cx) and np.isfinite(cy) and np.isfinite(r)) or r <= 0:
        return None
    res = np.abs(np.hypot(u - cx, v - cy) - r)
    return cx + mx, cy + my, abs(r), float(res.max())


def _line_ok(P, i, j, tol):
    a, b = P[i], P[j]
    v = b - a
    L = math.hypot(v[0], v[1])
    if L < 1e-9:
        return False
    if j - i < 2:
        return True
    w = P[i + 1:j] - a
    dev = np.abs(w[:, 0] * v[1] - w[:, 1] * v[0]) / L
    if dev.max() > tol:
        return False
    t = (w[:, 0] * v[0] + w[:, 1] * v[1]) / L
    return t.min() >= -tol and t.max() <= L + tol and np.all(np.diff(t) > -tol)


def _arc_ok(P, i, j, tol, rmax):
    if j - i < 3:
        return None
    # dây cung do CAD chia đều: dây quá dài so với các dây khác => không phải cùng một cung
    ch = np.hypot(np.diff(P[i:j + 1, 0]), np.diff(P[i:j + 1, 1]))
    med = float(np.median(ch))
    if ch.max() > 2.5 * med + 4 * tol:
        return None
    fc = fit_circle(P[i:j + 1])
    if fc is None:
        return None
    cx, cy, r, mres = fc
    if mres > tol or r > rmax or r < 0.05:
        return None
    ang = np.unwrap(np.arctan2(P[i:j + 1, 1] - cy, P[i:j + 1, 0] - cx))
    da = np.diff(ang)
    if len(da) == 0:
        return None
    sgn = np.sign(da.sum())
    if sgn == 0 or np.any(da * sgn < -1e-3) or np.abs(da).max() > math.radians(50):
        return None
    sweep = abs(ang[-1] - ang[0])
    if sweep < math.radians(6) or sweep > 2 * math.pi + 0.2:
        return None
    return cx, cy, r, sweep


def segment_polyline(P, tol, closed=False, rmax=600.0):
    """Tách polyline P (k×2, mm tờ) thành các phần tử:
    ('line', a, b) | ('arc', (cx,cy), r, a, b, mid) | ('circle', (cx,cy), r)."""
    P = np.asarray(P, float)
    n = len(P)
    if n < 2:
        return []
    if closed and n >= 7:
        fc = fit_circle(P)
        if fc and fc[3] <= tol and fc[2] < rmax:
            # [STV] kiểm cả trung điểm dây cung: lục giác bo góc (đai ốc vát mép) có đỉnh đều nằm trên đường tròn
            # vát nhưng cạnh phẳng thì không; bản gốc nhận nhầm thành đường tròn (kdk tr.1 XCH37)
            mids = (P[:-1] + P[1:]) / 2
            if np.abs(np.hypot(mids[:, 0] - fc[0], mids[:, 1] - fc[1]) - fc[2]).max() > tol:
                fc = None
        if fc and fc[3] <= tol and fc[2] < rmax:
            ang = np.unwrap(np.arctan2(P[:, 1] - fc[1], P[:, 0] - fc[0]))
            if abs(ang[-1] - ang[0]) > 2 * math.pi - 0.3:
                return [("circle", (fc[0], fc[1]), fc[2])]
        # bắt đầu tại góc gãy lớn nhất để không cắt đôi một cung
        Q = P[:-1] if np.allclose(P[0], P[-1]) else P
        if len(Q) >= 3:
            v1 = Q - np.roll(Q, 1, axis=0)
            v2 = np.roll(Q, -1, axis=0) - Q
            cr = np.abs(np.arctan2(v1[:, 0] * v2[:, 1] - v1[:, 1] * v2[:, 0], (v1 * v2).sum(1)))
            k = int(np.argmax(cr))
            Q = np.roll(Q, -k, axis=0)
            P = np.vstack([Q, Q[:1]])
            n = len(P)
    out = []
    i = 0
    while i < n - 1:
        # đường thẳng dài nhất từ i
        j = i + 1
        while j + 1 < n and _line_ok(P, i, j + 1, tol):
            j += 1
        line_end = j
        # cung dài nhất từ i
        arc_end, arc = i, None
        k = i + 3
        if k < n:
            a = _arc_ok(P, i, k, tol, rmax)
            if a is not None:
                arc, arc_end = a, k
                while arc_end + 1 < n:
                    a2 = _arc_ok(P, i, arc_end + 1, tol, rmax)
                    if a2 is None:
                        break
                    arc, arc_end = a2, arc_end + 1
        if arc is not None and arc_end >= line_end + 2:
            cx, cy, r, sweep = arc
            mid = P[(i + arc_end) // 2]
            if sweep > 2 * math.pi - 0.3:
                out.append(("circle", (cx, cy), r))
            else:
                out.append(("arc", (cx, cy), r, P[i].copy(), P[arc_end].copy(), mid.copy()))
            i = arc_end
        else:
            out.append(("line", P[i].copy(), P[line_end].copy()))
            i = line_end
    return _merge_elements(out, tol, rmax)


def _merge_elements(els, tol, rmax):
    """Gộp các đường thẳng thẳng hàng liên tiếp và cung cùng tâm liên tiếp."""
    if len(els) < 2:
        return els
    out = [els[0]]
    for e in els[1:]:
        p = out[-1]
        if p[0] == "line" and e[0] == "line":
            a, b, c2 = p[1], p[2], e[2]
            v = c2 - a
            L = math.hypot(v[0], v[1])
            if L > 1e-9:
                dev = abs((b[0] - a[0]) * v[1] - (b[1] - a[1]) * v[0]) / L
                # [STV] chỉ gộp khi cùng chiều: hai nét thẳng hàng chồng nhau bị chain_polylines nối thành đường
                # đi tới rồi quay lui; bản gốc gộp thành một đoạn ngắn và mất phần chồng (vd 40 mm, tr.49 XCH37)
                same_dir = (b[0] - a[0]) * (c2[0] - b[0]) + (b[1] - a[1]) * (c2[1] - b[1]) > 0
                if dev <= tol * 0.6 and same_dir:
                    out[-1] = ("line", a, c2)
                    continue
        if p[0] == "arc" and e[0] == "arc":
            (c1, r1), (c2_, r2) = (p[1], p[2]), (e[1], e[2])
            if math.hypot(c1[0] - c2_[0], c1[1] - c2_[1]) < 3 * tol and abs(r1 - r2) < 3 * tol:
                pts = np.array([p[3], p[5], p[4], e[5], e[4]])
                fc = fit_circle(pts)
                if fc and fc[3] <= tol * 1.5:
                    out[-1] = ("arc", (fc[0], fc[1]), fc[2], p[3], e[4], p[4])
                    continue
        out.append(e)
    return out


def chain_polylines(polys, tol=0.02, with_index=False):
    """Nối các polyline có đầu mút trùng nhau (nút bậc 2) thành polyline dài hơn.
    polys: list np.array. Trả list (np.array, closed) hoặc (np.array, closed, [chỉ số]) nếu with_index."""
    n = len(polys)
    if n == 0:
        return []
    ends = {}

    def key(p):
        return (int(round(p[0] / tol)), int(round(p[1] / tol)))

    def near_keys(p):
        kx, ky = key(p)
        return [(kx + dx, ky + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]

    for i, P in enumerate(polys):
        for side in (0, 1):
            pt = P[0] if side == 0 else P[-1]
            ends.setdefault(key(pt), []).append((i, side))

    def partners(i, side):
        pt = polys[i][0] if side == 0 else polys[i][-1]
        res = []
        for k in near_keys(pt):
            for (j, s) in ends.get(k, []):
                if j == i and s == side:
                    continue
                q = polys[j][0] if s == 0 else polys[j][-1]
                if abs(q[0] - pt[0]) <= tol and abs(q[1] - pt[1]) <= tol:
                    res.append((j, s))
        return res

    used = [False] * n
    out = []
    for i in range(n):
        if used[i]:
            continue
        P = polys[i]
        if np.allclose(P[0], P[-1], atol=tol) and len(P) > 2:
            used[i] = True
            out.append((P, True, [i]) if with_index else (P, True))
            continue
        used[i] = True
        chain = [P]
        members = [i]
        # nối về phía cuối
        for direction in (1, 0):
            cur_i, cur_side = i, direction
            while True:
                pr = partners(cur_i, cur_side)
                if len(pr) != 1:
                    break
                j, s = pr[0]
                if used[j] or len(partners(j, s)) != 1:
                    break
                used[j] = True
                members.append(j)
                Q = polys[j] if s == 0 else polys[j][::-1]
                # Q bắt đầu tại điểm nối
                if direction == 1:
                    chain.append(Q[1:])
                else:
                    chain.insert(0, Q[::-1][:-1])
                cur_i, cur_side = j, 1 - s
        R = np.vstack(chain)
        closed = len(R) > 3 and np.allclose(R[0], R[-1], atol=tol)
        out.append((R, closed, members) if with_index else (R, closed))
    return out


def seg_point_dist(px, py, ax, ay, bx, by):
    """Khoảng cách điểm - đoạn (vector hóa)."""
    vx, vy = bx - ax, by - ay
    L2 = vx * vx + vy * vy
    L2 = np.where(L2 < 1e-12, 1e-12, L2)
    t = np.clip(((px - ax) * vx + (py - ay) * vy) / L2, 0, 1)
    return np.hypot(px - (ax + t * vx), py - (ay + t * vy))


def poly_point_dist(P, pt):
    if len(P) == 1:
        return math.hypot(P[0, 0] - pt[0], P[0, 1] - pt[1])
    d = seg_point_dist(pt[0], pt[1], P[:-1, 0], P[:-1, 1], P[1:, 0], P[1:, 1])
    return float(d.min())


def angle_deg(u):
    a = math.degrees(math.atan2(u[1], u[0])) % 180.0
    return a
