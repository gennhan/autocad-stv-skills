# -*- coding: utf-8 -*-
# Port nguyên văn từ pdfparse/classify.py của dự án XCH37 (BV XCH37/0.3D/_Quan ly/scripts, bản 09/12/2026).
# Sửa ở đây phải ghi vào CHANGELOG; giữ API như bản gốc để đối chiếu.
"""Phân loại nét: độ dày tương đối, khung bản vẽ, khung tên, bảng kê, mũi tên/chấm/chữ thành nét,
nét đứt (khuất / đường tâm / hai chấm gạch), gạch mặt cắt, đường kích thước, đường gióng, gạch chân chữ,
đường dẫn, ký hiệu mặt cắt. Mọi hàm nhận đối tượng Sheet (extract.Sheet)."""
import math
from collections import defaultdict

import numpy as np

from .geom import fit_circle, angle_deg, seg_point_dist, chain_polylines

# Nhãn lớp nét (prim.cls)
THAY = "thay"                  # cạnh thấy (nét liền đậm)
KHUAT = "khuat"                # nét khuất (đứt đều)
TAM = "duong_tam"              # đường tâm / trục (chấm gạch)
HAI_CHAM = "hai_cham_gach"     # đường hai chấm gạch (vị trí giới hạn, đường uốn)
GACH = "gach_mat_cat"          # gạch mặt cắt
KT = "duong_kich_thuoc"
GIONG = "duong_giong"
DAN = "duong_dan"              # đường dẫn (leader) chú thích / bóng
CHAN = "gach_chan_chu"         # gạch chân chữ / giá chữ (shelf)
MUI_TEN = "mui_ten"
MUI_TEN_MC = "mui_ten_mat_cat"
CHAM = "cham"                  # chấm tròn tô (đầu đường dẫn bóng)
CHU_NET = "chu_thanh_net"      # glyph chữ đã thành nét tô
TO_DAC = "to_dac"              # vùng tô đặc lớn
KH_MC = "ky_hieu_mat_cat"      # nét rất đậm ngắn của vết mặt phẳng cắt
KY_HIEU = "ky_hieu"            # ký hiệu cạnh chữ (Ø, °, nhám, khung dung sai...)
KHUNG = "khung_ban_ve"
KHUNG_TEN = "khung_ten"
BANG_KE = "bang_ke"
NGOAI = "ngoai_khung"
MANH = "manh_lien"             # nét liền mảnh khác (ren, đường chuyển tiếp, ...)
BONG = "bong_chu_thich"

MODEL_CLASSES = (THAY, KHUAT, TAM, HAI_CHAM, GACH, MANH, TO_DAC)


# --------------------------------------------------------------------------------------------- tiện ích
class UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, a):
        p = self.p
        while p[a] != a:
            p[a] = p[p[a]]
            a = p[a]
        return a

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


class Grid:
    """Chỉ mục lưới đơn giản theo bbox."""

    def __init__(self, items, bbox_fn, cell=6.0):
        self.cell = cell
        self.g = defaultdict(list)
        self.items = items
        for i, it in enumerate(items):
            x0, y0, x1, y1 = bbox_fn(it)
            for gx in range(int(x0 // cell), int(x1 // cell) + 1):
                for gy in range(int(y0 // cell), int(y1 // cell) + 1):
                    self.g[(gx, gy)].append(i)

    def query(self, x0, y0, x1, y1):
        c = self.cell
        res = set()
        for gx in range(int(x0 // c), int(x1 // c) + 1):
            for gy in range(int(y0 // c), int(y1 // c) + 1):
                res.update(self.g.get((gx, gy), ()))
        return [self.items[i] for i in res]


def bbox_inside(b, r, m=0.0):
    return b[0] >= r[0] - m and b[1] >= r[1] - m and b[2] <= r[2] + m and b[3] <= r[3] + m


def bbox_overlap(a, b, m=0.0):
    return not (a[2] < b[0] - m or b[2] < a[0] - m or a[3] < b[1] - m or b[3] < a[1] - m)


# --------------------------------------------------------------------------------------------- độ dày
def width_groups(S):
    acc = defaultdict(float)
    for p in S.prims:
        if p.ptype == "s":
            acc[round(p.width, 2)] += p.length
    ws = sorted(acc.items(), key=lambda kv: -kv[1])
    S.width_hist = [(w, round(L, 1)) for w, L in ws]
    if not ws:
        S.thin_w = S.thick_w = 0.0
    elif len(ws) == 1:
        S.thin_w = S.thick_w = ws[0][0]
    else:
        a, b = ws[0][0], ws[1][0]
        hi, lo = max(a, b), min(a, b)
        if lo > 0 and hi / lo >= 1.3:
            S.thick_w, S.thin_w = hi, lo
        else:
            # hai nhóm gần nhau -> tìm nhóm khác biệt rõ
            S.thick_w = hi
            S.thin_w = lo
            for w, L in ws[2:]:
                if w > 0 and hi / w >= 1.6 and L > 0.05 * ws[0][1]:
                    S.thin_w = w
                    break
    thick, thin = S.thick_w, S.thin_w
    for p in S.prims:
        if p.ptype != "s":
            p.wcls = "to"
            continue
        w = p.width
        if thick > 0 and w >= thick * 1.35 and thick > thin:
            p.wcls = "rat_day"
        elif thick > 0 and abs(w - thick) <= 0.12 * thick:
            p.wcls = "day"
        elif w <= thin * 1.15 + 1e-6:
            p.wcls = "manh"
        else:
            p.wcls = "trung"


def is_thick(p):
    return p.wcls in ("day", "trung")


# --------------------------------------------------------------------------------------------- khung
def _axis_segments(prims, horizontal):
    segs = []
    for p in prims:
        P = p.pts
        for k in range(len(P) - 1):
            a, b = P[k], P[k + 1]
            if horizontal:
                if abs(a[1] - b[1]) < 0.06 and abs(a[0] - b[0]) > 0.3:
                    segs.append(((a[1] + b[1]) / 2, min(a[0], b[0]), max(a[0], b[0]), p))
            else:
                if abs(a[0] - b[0]) < 0.06 and abs(a[1] - b[1]) > 0.3:
                    segs.append(((a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1]), p))
    segs.sort(key=lambda s: s[0])
    lines = []
    i = 0
    while i < len(segs):
        j = i
        while j + 1 < len(segs) and segs[j + 1][0] - segs[i][0] < 0.2:
            j += 1
        grp = sorted(segs[i:j + 1], key=lambda s: s[1])
        c = sum(s[0] for s in grp) / len(grp)
        cur = [grp[0][1], grp[0][2], {grp[0][3].id}]
        for s in grp[1:]:
            if s[1] <= cur[1] + 0.8:
                cur[1] = max(cur[1], s[2])
                cur[2].add(s[3].id)
            else:
                lines.append((c, cur[0], cur[1], cur[2]))
                cur = [s[1], s[2], {s[3].id}]
        lines.append((c, cur[0], cur[1], cur[2]))
        i = j + 1
    return lines


def detect_frame(S):
    strokes = [p for p in S.prims if p.ptype == "s" and p.wcls in ("day", "trung", "rat_day", "manh")]
    W, H = S.W, S.H
    hl = _axis_segments(strokes, True)
    vl = _axis_segments(strokes, False)
    S._hl, S._vl = hl, vl
    hs = [l for l in hl if l[2] - l[1] >= 0.45 * W]
    vs = [l for l in vl if l[2] - l[1] >= 0.45 * H]
    fr = None
    if hs and vs:
        top = min(hs, key=lambda l: l[0])
        bot = max(hs, key=lambda l: l[0])
        lef = min(vs, key=lambda l: l[0])
        rig = max(vs, key=lambda l: l[0])
        if top[0] < 0.3 * H and bot[0] > 0.7 * H and lef[0] < 0.3 * W and rig[0] > 0.7 * W:
            fr = (lef[0], top[0], rig[0], bot[0])
    S.frame_found = fr is not None
    if fr is None:
        fr = (20.0, 5.0, W - 5.0, H - 5.0)
    S.frame = fr
    x0, y0, x1, y1 = fr
    for p in S.prims:
        b = p.bbox
        if p.ptype == "s" and S.frame_found:
            on_edge = ((abs(b[0] - x0) < 0.5 and abs(b[2] - x0) < 0.5) or (abs(b[0] - x1) < 0.5 and abs(b[2] - x1) < 0.5)
                       or (abs(b[1] - y0) < 0.5 and abs(b[3] - y0) < 0.5) or (abs(b[1] - y1) < 0.5 and abs(b[3] - y1) < 0.5))
            if on_edge and p.length > 5:
                p.cls = KHUNG
                continue
            # khung vẽ bằng một polyline (nhiều cạnh) / re khép kín: mọi điểm nằm trên chu vi khung
            P = p.pts
            if p.length > 20:
                onx = np.minimum(np.abs(P[:, 0] - x0), np.abs(P[:, 0] - x1)) < 0.5
                ony = np.minimum(np.abs(P[:, 1] - y0), np.abs(P[:, 1] - y1)) < 0.5
                if np.all(onx | ony):
                    mids = (P[:-1] + P[1:]) / 2
                    mx = np.minimum(np.abs(mids[:, 0] - x0), np.abs(mids[:, 0] - x1)) < 0.5
                    my = np.minimum(np.abs(mids[:, 1] - y0), np.abs(mids[:, 1] - y1)) < 0.5
                    if np.all(mx | my):
                        p.cls = KHUNG
                        continue
        if b[2] < x0 - 0.8 or b[0] > x1 + 0.8 or b[3] < y0 - 0.8 or b[1] > y1 + 0.8:
            p.cls = NGOAI


def detect_title_block(S):
    x0, y0, x1, y1 = S.frame
    cands = [l for l in S._hl if l[2] >= x1 - 1.5 and y1 - 72 <= l[0] <= y1 - 6 and l[2] - l[1] >= 100]
    tb = None
    if cands:
        top = min(cands, key=lambda l: l[0])
        tb = (top[1], top[0], x1, y1)
    else:
        cands = [l for l in S._hl if l[2] >= x1 - 1.5 and y1 - 72 <= l[0] <= y1 - 6 and l[2] - l[1] >= 50]
        if cands:
            top = min(cands, key=lambda l: l[0])
            tb = (top[1], top[0], x1, y1)
    S.tb_found = tb is not None
    if tb is None:
        tb = (max(x0, x1 - 185), y1 - 55, x1, y1)
    S.tb = tb
    # bảng kê vẽ trên bản vẽ, ngay trên khung tên (cùng mép trái/phải)
    S.table = None
    if S.tb_found:
        ys = sorted([l[0] for l in S._hl if abs(l[1] - tb[0]) < 2.0 and l[2] >= x1 - 1.5 and l[0] < tb[1] - 3
                     and tb[1] - l[0] < 0.8 * (y1 - y0)], reverse=True)
        top_y, prev, n = None, tb[1], 0
        for y in ys:
            if prev - y <= 16:
                n += 1
                top_y = y
                prev = y
            else:
                break
        if n >= 3:
            S.table = (tb[0], top_y, x1, tb[1])
    for p in S.prims:
        if p.cls:
            continue
        if bbox_inside(p.bbox, S.tb, 0.6):
            p.cls = KHUNG_TEN
        elif S.table and bbox_inside(p.bbox, S.table, 0.6):
            p.cls = BANG_KE


# --------------------------------------------------------------------------------------------- tô
def classify_fills(S):
    S.arrows = []
    S.dots = []
    for p in S.prims:
        if p.ptype == "s" or p.cls:
            continue
        P = p.pts
        if len(P) > 1 and np.allclose(P[0], P[-1], atol=1e-3):
            P = P[:-1]
        # bỏ đỉnh trùng gần nhau
        Q = [P[0]]
        for v in P[1:]:
            if math.hypot(v[0] - Q[-1][0], v[1] - Q[-1][1]) > 0.03:
                Q.append(v)
        if len(Q) > 2 and math.hypot(Q[0][0] - Q[-1][0], Q[0][1] - Q[-1][1]) <= 0.03:
            Q = Q[:-1]
        Q = np.array(Q)
        bw, bh = p.bbox[2] - p.bbox[0], p.bbox[3] - p.bbox[1]
        if len(Q) == 3:
            sides = [np.linalg.norm(Q[(i + 1) % 3] - Q[i]) for i in range(3)]
            k = int(np.argmin(sides))
            base_mid = (Q[k] + Q[(k + 1) % 3]) / 2
            tip = Q[(k + 2) % 3]
            v = tip - base_mid
            L = float(np.linalg.norm(v))
            b = sides[k]
            if 0.6 <= L <= 10 and 0.06 * L <= b <= 0.75 * L:
                p.cls = MUI_TEN
                S.arrows.append({"id": len(S.arrows), "tip": tip.copy(), "u": v / L, "L": L, "b": b, "prim": p,
                                 "used": False})
                continue
            p.cls = KY_HIEU if max(bw, bh) <= 8 else TO_DAC
            continue
        if len(Q) >= 5 and max(bw, bh) <= 2.6 and min(bw, bh) > 0.4 * max(bw, bh):
            p.cls = CHAM
            S.dots.append({"c": np.array([(p.bbox[0] + p.bbox[2]) / 2, (p.bbox[1] + p.bbox[3]) / 2]),
                           "r": (bw + bh) / 4, "prim": p})
            continue
        if max(bw, bh) <= 10:
            p.cls = CHU_NET
        else:
            p.cls = TO_DAC


# --------------------------------------------------------------------------------------------- nét đứt
def _line_key(p):
    th = angle_deg(p.u)
    u = p.u
    if th > 179.3:
        th -= 180.0
    rad = math.radians(th)
    mid = (p.p0 + p.p1) / 2
    rho = -math.sin(rad) * mid[0] + math.cos(rad) * mid[1]
    return th, rho


def _classify_run(lengths, gaps):
    n = len(lengths)
    L = np.array(lengths)
    short = L < 1.6
    longp = L >= 2.4
    if n >= 3 and short.sum() >= 1 and longp.sum() >= 2:
        # hai chấm liên tiếp (lặp lại có hệ thống) -> hai chấm gạch
        pairs = sum(1 for i in range(n - 1) if short[i] and short[i + 1])
        return HAI_CHAM if pairs >= 2 and 2 * pairs >= 0.6 * short.sum() else TAM
    if short.sum() == 0:
        inner = L[1:-1] if n >= 4 else L
        med = float(np.median(inner))
        cv = float(np.std(inner) / med) if med > 0 else 9
        if n >= 3 and 0.8 <= med <= 15 and cv <= 0.55 and max(gaps) <= 3.0:
            return KHUAT
        if n == 2 and 1.0 <= L.min() and L.max() <= 9 and L.min() / L.max() >= 0.5 and 0.35 <= gaps[0] <= 2.5:
            return KHUAT + "?"
    return None


def detect_dashes(S):
    """Chuỗi đoạn thẳng hàng (hoặc cùng đường tròn) có khe hở đều -> nét khuất / đường tâm."""
    tol = S.tol
    S.runs = []
    cands = [p for p in S.prims if p.ptype == "s" and not p.cls and p.wcls != "rat_day" and p.straight
             and p.length <= 120]
    # nhóm theo đường thẳng (góc, khoảng cách gốc)
    keys = {}
    buckets = defaultdict(list)
    for p in cands:
        th, rho = _line_key(p)
        keys[p.id] = (th, rho)
        buckets[(int(round(th / 0.6)), int(round(rho / 0.25)))].append(p)
    idx = {p.id: i for i, p in enumerate(cands)}
    uf = UF(len(cands))
    rtol = max(0.12, 1.6 * S.q)
    for p in cands:
        th, rho = keys[p.id]
        bt, br = int(round(th / 0.6)), int(round(rho / 0.25))
        for dt in (-1, 0, 1):
            for dr in (-1, 0, 1):
                for o in buckets.get((bt + dt, br + dr), ()):
                    if o.id <= p.id:
                        continue
                    th2, rho2 = keys[o.id]
                    # T3: chỉ gộp đoạn cùng lớp bề rộng – đường tâm mảnh trùng vết mặt cắt chấm gạch dày thì gạch mảnh
                    # lấp khe của gạch dày, cả chuỗi thành một nét liền và vết cắt dày bị coi là cạnh thấy
                    if abs(th - th2) <= 0.8 and abs(rho - rho2) <= rtol and p.wcls == o.wcls:
                        uf.union(idx[p.id], idx[o.id])
    groups = defaultdict(list)
    for p in cands:
        groups[uf.find(idx[p.id])].append(p)
    for g in groups.values():
        if len(g) < 2:
            continue
        th = float(np.mean([keys[p.id][0] for p in g]))
        rad = math.radians(th)
        w = np.array([math.cos(rad), math.sin(rad)])
        iv = []
        for p in g:
            t0, t1 = float(np.dot(p.p0, w)), float(np.dot(p.p1, w))
            iv.append((min(t0, t1), max(t0, t1), p))
        iv.sort(key=lambda x: x[0])
        # gộp các đoạn chạm / chồng nhau thành một gạch
        merged = [[iv[0][0], iv[0][1], [iv[0][2]]]]
        for t0, t1, p in iv[1:]:
            if t0 - merged[-1][1] < 0.15:
                merged[-1][1] = max(merged[-1][1], t1)
                merged[-1][2].append(p)
            else:
                merged.append([t0, t1, [p]])
        run = [merged[0]]
        rho0 = float(np.mean([keys[p.id][1] for p in g]))

        def close_run(run):
            if len(run) < 2:
                return
            lengths = [r[1] - r[0] for r in run]
            gaps = [run[i + 1][0] - run[i][1] for i in range(len(run) - 1)]
            c = _classify_run(lengths, gaps)
            if c:
                S.runs.append({"kind": "line", "cls": c.rstrip("?"), "weak": c.endswith("?"),
                               "prims": [q for r in run for q in r[2]], "w": w, "t0": run[0][0], "t1": run[-1][1],
                               "rho": rho0, "th": th})

        for it in merged[1:]:
            gap = it[0] - run[-1][1]
            if gap <= 3.6 and it[1] - it[0] <= 120:
                run.append(it)
            else:
                close_run(run)
                run = [it]
        close_run(run)
    # cung nét đứt (đường tâm vòng lỗ, lỗ khuất)
    arc_cands = []
    # nét cung có thể bị tách thành nhiều path 1 đoạn -> nối trước khi khớp
    pool = [p for p in S.prims if p.ptype == "s" and not p.cls and p.wcls != "rat_day" and p.length <= 80]
    for P, closed, members in chain_polylines([p.pts for p in pool], tol=max(0.02, 0.6 * S.q), with_index=True):
        if len(P) < 4 or closed:
            continue
        mem = [pool[i] for i in members]
        Ltot = sum(p.length for p in mem)
        if Ltot > 80:
            continue
        fc = fit_circle(P)
        if fc is None or fc[3] > tol * 1.6 or fc[2] > 400 or fc[2] < 0.4:
            continue
        ang = np.unwrap(np.arctan2(P[:, 1] - fc[1], P[:, 0] - fc[0]))
        sweep = abs(ang[-1] - ang[0])
        if sweep > math.radians(300) or sweep < math.radians(2):
            continue
        # phải thực sự cong (không phải đoạn thẳng)
        sag = fc[2] * (1 - math.cos(min(sweep, math.pi) / 2))
        if sag < max(0.08, 2 * S.q):
            continue
        a0, a1 = sorted((ang[0], ang[-1]))
        arc_cands.append({"p": mem[0], "mem": mem, "pts": P, "c": (fc[0], fc[1]), "r": fc[2], "a0": a0, "a1": a1})
    if arc_cands:
        cb = defaultdict(list)
        for i, a in enumerate(arc_cands):
            cb[(int(a["c"][0] // 2.0), int(a["c"][1] // 2.0), int(a["r"] // 2.0))].append(i)
        uf2 = UF(len(arc_cands))
        for i, a in enumerate(arc_cands):
            k = (int(a["c"][0] // 2.0), int(a["c"][1] // 2.0), int(a["r"] // 2.0))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dr in (-1, 0, 1):
                        for j in cb.get((k[0] + dx, k[1] + dy, k[2] + dr), ()):
                            if j <= i:
                                continue
                            b = arc_cands[j]
                            rr = max(a["r"], b["r"])
                            if (math.hypot(a["c"][0] - b["c"][0], a["c"][1] - b["c"][1]) <= 0.4 + 0.06 * rr
                                    and abs(a["r"] - b["r"]) <= 0.3 + 0.06 * rr):
                                uf2.union(i, j)
        ag = defaultdict(list)
        for i in range(len(arc_cands)):
            ag[uf2.find(i)].append(arc_cands[i])
        in_arc = set(q.id for a in arc_cands for q in a["mem"])
        short_straight = [p for p in S.prims if p.ptype == "s" and not p.cls and p.straight and p.length < 1.6]
        sgrid = Grid(short_straight, lambda p: p.bbox, 8.0) if short_straight else None
        for g in ag.values():
            if len(g) < 2:
                continue
            # khớp chung một đường tròn cho cả nhóm rồi lọc thành viên
            fc = fit_circle(np.vstack([a["pts"] for a in g]))
            if fc is None:
                continue
            cx, cy, r = fc[0], fc[1], fc[2]
            keep = []
            for a in g:
                res = np.abs(np.hypot(a["pts"][:, 0] - cx, a["pts"][:, 1] - cy) - r)
                if res.max() <= max(2.5 * tol, 0.12):
                    keep.append(a)
            g = keep
            if len(g) < 2:
                continue
            pieces = []
            for a in g:
                aa = np.arctan2(a["pts"][:, 1] - cy, a["pts"][:, 0] - cx)
                aa = np.unwrap(aa)
                pieces.append((float(aa.min()), float(aa.max()), a["mem"]))
            if sgrid is not None:
                for p in sgrid.query(cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1):
                    if p.id in in_arc:
                        continue
                    mid = (p.p0 + p.p1) / 2
                    if abs(math.hypot(mid[0] - cx, mid[1] - cy) - r) <= 0.25:
                        am = math.atan2(mid[1] - cy, mid[0] - cx)
                        hl = p.length / 2 / max(r, 0.1)
                        pieces.append((am - hl, am + hl, [p]))
            # chuẩn hóa góc về [0, 2pi)
            norm = []
            for a0, a1, p in pieces:
                s = a0 % (2 * math.pi)
                norm.append((s, s + (a1 - a0), p))
            norm.sort(key=lambda x: x[0])
            # gộp mảnh chồng nhau
            mg = [list(norm[0])]
            for a0, a1, ps in norm[1:]:
                if a0 < mg[-1][1] + 0.05 / max(r, 0.1):
                    mg[-1][1] = max(mg[-1][1], a1)
                    mg[-1][2] = mg[-1][2] + ps
                else:
                    mg.append([a0, a1, ps])
            norm = [tuple(x) for x in mg]
            # xoay để khe hở lớn nhất nằm ở cuối
            n = len(norm)
            if n < 2:
                continue
            gaps_all = [(norm[(i + 1) % n][0] + (2 * math.pi if i == n - 1 else 0)) - norm[i][1] for i in range(n)]
            k = int(np.argmax(gaps_all))
            order = norm[k + 1:] + [(a + 2 * math.pi, b + 2 * math.pi, p) for a, b, p in norm[:k + 1]]
            lengths = [(b - a) * r for a, b, p in order]
            gaps = [(order[i + 1][0] - order[i][1]) * r for i in range(n - 1)]
            if any(gp < -0.3 for gp in gaps):
                continue
            # chia thành các đoạn liên tục (khe <= 3.6 mm); khe lớn = bị chi tiết khác che/cắt
            subs, cur = [], [0]
            for i in range(n - 1):
                if gaps[i] <= 3.6:
                    cur.append(i + 1)
                else:
                    subs.append(cur)
                    cur = [i + 1]
            subs.append(cur)
            small_gaps = [g_ for g_ in gaps if g_ <= 3.6]
            c = _classify_run(lengths, small_gaps if small_gaps else [0])
            if c is None:
                continue
            cover = sum(lengths) + sum(small_gaps) + (gaps_all[k] * r if gaps_all[k] * r <= 3.6 else 0)
            allp = [q for a, b, ps in order for q in ps]
            if cover >= 0.6 * 2 * math.pi * r:
                S.runs.append({"kind": "circle", "cls": c.rstrip("?"), "weak": c.endswith("?"), "prims": allp,
                               "c": (cx, cy), "r": r, "a0": 0.0, "a1": 2 * math.pi})
            else:
                for sub in subs:
                    if len(sub) < 2:
                        continue
                    sl = [lengths[i] for i in sub]
                    sg = [gaps[i] for i in sub[:-1]]
                    c2 = _classify_run(sl, sg if sg else [0])
                    if c2 is None:
                        continue
                    S.runs.append({"kind": "arc", "cls": c2.rstrip("?"), "weak": c2.endswith("?"),
                                   "prims": [q for i in sub for q in order[i][2]], "c": (cx, cy), "r": r,
                                   "a0": order[sub[0]][0], "a1": order[sub[-1]][1]})
    # T3: chuỗi toàn nét dày mà mọi "chấm" chỉ là đoạn tí hon (< 0.3 mm, vd. mẩu nét ở đầu cung bị rãnh/mép vát cắt
    # quãng) là cạnh thấy, không phải nét chấm gạch. Vết mặt cắt chấm gạch nét dày (chấm ~1.3 mm) vẫn giữ.
    if S.thick_w > S.thin_w:
        def _cham_that(r):
            return any(0.3 <= p.length < 1.6 for p in r["prims"])
        S.runs = [r for r in S.runs
                  if not (r["cls"] in (TAM, HAI_CHAM) and all(p.wcls == "day" for p in r["prims"]) and not _cham_that(r))]
        # 2 cạnh dày thẳng hàng hai bên một rãnh/khe không phải "nét khuất 2 gạch" (trước T3 gạch mảnh nằm giữa lấp khe
        # nên luật yếu này không bắt nhầm)
        S.runs = [r for r in S.runs
                  if not (r.get("weak") and r["cls"] == KHUAT and all(p.wcls == "day" for p in r["prims"]))]
    for run in S.runs:
        for p in run["prims"]:
            if not p.cls:
                p.cls = run["cls"]
                p.info = run


# --------------------------------------------------------------------------------------------- gạch mặt cắt
def detect_hatch(S):
    cands = [p for p in S.prims if p.ptype == "s" and p.wcls == "manh" and p.straight and p.length <= 200
             and (not p.cls or (p.cls == KHUAT and p.info is not None and p.info.get("weak")))]
    byang = defaultdict(list)
    keys = {}
    for p in cands:
        th, rho = _line_key(p)
        a = th % 90
        if a < 2 or a > 88:      # bỏ 0/90 độ
            continue
        keys[p.id] = (th, rho)
        byang[int(round(th))].append(p)
    S.hatch_groups = []
    done = set()
    for k in sorted(byang):
        if k in done:
            continue
        grp = byang[k] + byang.get(k + 1, [])
        done.update((k, k + 1))
        if len(grp) < 3:
            continue
        th = float(np.median([keys[p.id][0] for p in grp]))
        rad = math.radians(th)
        w = np.array([math.cos(rad), math.sin(rad)])
        nrm = np.array([-math.sin(rad), math.cos(rad)])
        info = []
        for p in grp:
            mid = (p.p0 + p.p1) / 2
            t0, t1 = sorted((float(np.dot(p.p0, w)), float(np.dot(p.p1, w))))
            info.append((float(np.dot(mid, nrm)), t0, t1, p))
        info.sort(key=lambda x: x[0])
        uf = UF(len(info))
        for i in range(len(info)):
            j = i + 1
            while j < len(info) and info[j][0] - info[i][0] <= 8.0:
                dr = info[j][0] - info[i][0]
                if dr >= 0.4 and info[j][1] <= info[i][2] + 3 and info[i][1] <= info[j][2] + 3:
                    uf.union(i, j)
                j += 1
        cl = defaultdict(list)
        for i in range(len(info)):
            cl[uf.find(i)].append(info[i])
        for members in cl.values():
            if len(members) < 3:
                continue
            rhos = sorted(set(round(m[0], 2) for m in members))
            if len(rhos) < 3:
                continue
            diffs = np.diff(rhos)
            diffs = diffs[diffs > 0.3]
            if len(diffs) < 2:
                continue
            s = float(np.median(diffs))
            ok = np.mean([(abs(dv / s - round(dv / s)) < 0.25) for dv in diffs])
            if ok < 0.7 or s < 0.6 or s > 8:
                continue
            for m in members:
                m[3].cls = GACH
                m[3].info = None
            bb = (min(m[3].bbox[0] for m in members), min(m[3].bbox[1] for m in members),
                  max(m[3].bbox[2] for m in members), max(m[3].bbox[3] for m in members))
            S.hatch_groups.append({"th": th, "spacing": s, "n": len(members), "rho0": members[0][0], "bbox": bb,
                                   "nrm": nrm})
    # mảnh gạch ngắn sót lại: cùng góc, nằm trong vùng nhóm gạch, đúng bước
    for hg in S.hatch_groups:
        b = hg["bbox"]
        for p in cands:
            if p.cls == GACH or p.id not in keys:
                continue
            if not bbox_inside(p.bbox, b, 2.0):
                continue
            th = keys[p.id][0]
            if abs(th - hg["th"]) > 1.0:
                continue
            rho = float(np.dot((p.p0 + p.p1) / 2, hg["nrm"]))
            k = (rho - hg["rho0"]) / hg["spacing"]
            if abs(k - round(k)) < 0.2:
                p.cls = GACH
                p.info = None
    # nét khuất "yếu" (2 gạch) không thành gạch mặt cắt thì giữ khuất


# --------------------------------------------------------------------------------------------- kích thước
def detect_dim_lines(S):
    """Nối mũi tên với đường kích thước mảnh thẳng hàng; nhóm mũi tên cùng đường -> DimLine."""
    thin_straight = [p for p in S.prims if p.ptype == "s" and p.straight and p.wcls in ("manh", "trung")
                     and p.cls in ("", MANH)]
    grid = Grid(thin_straight, lambda p: p.bbox, 6.0) if thin_straight else None
    S.dimlines = []
    big_L = np.median([a["L"] for a in S.arrows]) if S.arrows else 2.5
    for a in S.arrows:
        a["carriers"] = []
    for a in S.arrows:
        T, u = a["tip"], a["u"]
        if grid is None:
            continue
        # [STV] tìm nét mang cả trong vùng thân mũi tên: AutoCAD vẽ đường kích thước dừng ở ĐÁY mũi tên, vùng ±0,5
        # quanh đỉnh không chạm tới nét (khoảng cho phép "dừng ở đáy" bên dưới vốn có nhưng không bao giờ tới).
        # Chuỗi kích thước liền nhau: hai mũi tên chung đỉnh, chĩa ngược chiều; nét của kích thước bên cạnh kết thúc
        # đúng ở đỉnh nhưng nằm phía TRƯỚC – nhận nó thì mũi tên rơi sang đường bên kia, chữ ghép sai cặp (kịch bản
        # nâng cao N01: "50" lấy hình của "30"). Chỉ khi có mũi tên chung đỉnh mới bỏ nét phía trước; kích thước mũi
        # tên đặt ngoài vẫn dùng chung nét phía trước như cũ.
        twin = any(b is not a and float(np.linalg.norm(b["tip"] - T)) <= 0.3 + S.q and float(np.dot(b["u"], u)) < -0.9
                   for b in S.arrows)
        Bp = T - u * a["L"]
        for p in grid.query(min(T[0], Bp[0]) - 0.5, min(T[1], Bp[1]) - 0.5, max(T[0], Bp[0]) + 0.5,
                            max(T[1], Bp[1]) + 0.5):
            if abs(abs(float(np.dot(p.u, u))) - 1) > 1 - math.cos(math.radians(3)):
                continue
            if twin and max(float(np.dot(p.p0 - T, -u)), float(np.dot(p.p1 - T, -u))) < 0.3:
                continue
            v = T - p.p0
            dist = abs(v[0] * p.u[1] - v[1] * p.u[0])
            if dist > 0.15 + S.q:
                continue
            t = float(np.dot(v, p.u))
            # có file vẽ đường kích thước dừng ở đáy mũi tên (không tới đỉnh)
            ext = a["L"] + 0.4
            if -ext <= t <= p.length + ext:
                if t < -0.35 or t > p.length + 0.35:
                    # đầu nét phải nằm trong thân mũi tên
                    end = p.p0 if t < 0 else p.p1
                    if float(np.linalg.norm(end - (T - u * a["L"]))) > 0.5 and float(np.linalg.norm(end - T)) > a["L"] + 0.3:
                        continue
                a["carriers"].append(p)
        if a["carriers"]:
            # hướng mũi tên ước từ tam giác nhỏ bị nhiễu lượng tử -> lấy theo nét mang dài nhất
            c = max(a["carriers"], key=lambda p: p.length)
            a["u"] = c.u * (1.0 if float(np.dot(c.u, u)) >= 0 else -1.0)
    # nhóm mũi tên cùng một đường thẳng
    groups = []
    for a in S.arrows:
        th = angle_deg(a["u"])
        if th > 179.3:
            th -= 180
        rad = math.radians(th)
        rho = -math.sin(rad) * a["tip"][0] + math.cos(rad) * a["tip"][1]
        a["th"], a["rho"] = th, rho
        placed = False
        for g in groups:
            if abs(g["th"] - th) <= 1.2 and abs(g["rho"] - rho) <= 0.25 + S.q:
                # cùng đường: chỉ gộp khi có nét chung hoặc nằm trong phạm vi nét mang
                if set(id(c) for c in g["carriers"]) & set(id(c) for c in a["carriers"]) or not a["carriers"] \
                        or not g["carriers"] or _carriers_touch(g["carriers"], a["carriers"]):
                    g["arrows"].append(a)
                    g["carriers"].extend(c for c in a["carriers"] if c not in g["carriers"])
                    placed = True
                    break
        if not placed:
            groups.append({"th": th, "rho": rho, "arrows": [a], "carriers": list(a["carriers"])})
    for g in groups:
        rad = math.radians(g["th"])
        w = np.array([math.cos(rad), math.sin(rad)])
        ts = [float(np.dot(a["tip"], w)) for a in g["arrows"]]
        for c in g["carriers"]:
            ts += [float(np.dot(c.p0, w)), float(np.dot(c.p1, w))]
            c.cls = KT
        origin = g["arrows"][0]["tip"] - w * float(np.dot(g["arrows"][0]["tip"], w))
        dl = {"id": len(S.dimlines), "kind": "line", "w": w, "origin": origin, "arrows": g["arrows"],
              "carriers": g["carriers"], "t0": min(ts), "t1": max(ts), "used": False, "big": False}
        dl["big"] = all(a["L"] > 1.6 * big_L for a in g["arrows"])
        S.dimlines.append(dl)
        for a in g["arrows"]:
            a["dl"] = dl
    # mũi tên không có nét mang thẳng: thử nét cung (kích thước góc)
    arcs = [p for p in S.prims if p.ptype == "s" and not p.straight and p.wcls in ("manh", "trung")
            and p.cls in ("", MANH) and len(p.pts) >= 3]
    agrid = Grid(arcs, lambda p: p.bbox, 6.0) if arcs else None
    if agrid is not None:
        arcdims = []
        for a in S.arrows:
            if a["carriers"]:
                continue
            T, u = a["tip"], a["u"]
            for p in agrid.query(T[0] - 0.4, T[1] - 0.4, T[0] + 0.4, T[1] + 0.4):
                d = seg_point_dist(T[0], T[1], p.pts[:-1, 0], p.pts[:-1, 1], p.pts[1:, 0], p.pts[1:, 1]).min()
                if d > 0.2 + S.q:
                    continue
                fc = fit_circle(p.pts)
                if fc is None or fc[3] > 3 * S.tol:
                    continue
                rv = np.array([T[0] - fc[0], T[1] - fc[1]])
                rn = np.linalg.norm(rv)
                if rn < 1e-6 or abs(float(np.dot(rv / rn, u))) > 0.35:
                    continue
                a["arc"] = (fc[0], fc[1], fc[2], p)
                placed = False
                for ad in arcdims:
                    if (math.hypot(ad["c"][0] - fc[0], ad["c"][1] - fc[1]) < 0.5 + 0.01 * fc[2]
                            and abs(ad["r"] - fc[2]) < 0.5 + 0.01 * fc[2]):
                        ad["arrows"].append(a)
                        if p not in ad["carriers"]:
                            ad["carriers"].append(p)
                        placed = True
                        break
                if not placed:
                    arcdims.append({"c": (fc[0], fc[1]), "r": fc[2], "arrows": [a], "carriers": [p]})
                break
        for ad in arcdims:
            for p in ad["carriers"]:
                p.cls = KT
            dl = {"id": len(S.dimlines), "kind": "arc", "c": ad["c"], "r": ad["r"], "arrows": ad["arrows"],
                  "carriers": ad["carriers"], "used": False, "big": False}
            S.dimlines.append(dl)
            for a in ad["arrows"]:
                a["dl"] = dl
    # mũi tên còn lại không có nét mang -> DimLine riêng (thường là đường dẫn bị phân loại khác)
    for a in S.arrows:
        if "dl" not in a:
            th = a.get("th", 0.0)
            rad = math.radians(th)
            w = np.array([math.cos(rad), math.sin(rad)])
            t = float(np.dot(a["tip"], w))
            dl = {"id": len(S.dimlines), "kind": "line", "w": w, "origin": a["tip"] - w * t, "arrows": [a],
                  "carriers": [], "t0": t, "t1": t, "used": False, "big": a["L"] > 1.6 * big_L}
            S.dimlines.append(dl)
            a["dl"] = dl


def _carriers_touch(c1, c2):
    for a in c1:
        for b in c2:
            for pa in (a.p0, a.p1):
                for pb in (b.p0, b.p1):
                    if abs(pa[0] - pb[0]) < 0.2 and abs(pa[1] - pb[1]) < 0.2:
                        return True
    return False


def detect_extension_lines(S):
    cand = [p for p in S.prims if p.ptype == "s" and p.straight and p.wcls in ("manh", "trung") and p.cls in ("", MANH)]
    if not cand:
        return
    grid = Grid(cand, lambda p: p.bbox, 6.0)
    for dl in S.dimlines:
        pts = [a["tip"] for a in dl["arrows"]]
        for T in pts:
            for p in grid.query(T[0] - 0.4, T[1] - 0.4, T[0] + 0.4, T[1] + 0.4):
                if p.cls not in ("", MANH):
                    continue
                if dl["kind"] == "line":
                    if abs(float(np.dot(p.u, dl["w"]))) > 0.07:
                        continue
                else:
                    rv = np.array([T[0] - dl["c"][0], T[1] - dl["c"][1]])
                    rv /= (np.linalg.norm(rv) or 1)
                    if abs(abs(float(np.dot(p.u, rv))) - 1) > 0.01:
                        continue
                v = T - p.p0
                if abs(v[0] * p.u[1] - v[1] * p.u[0]) > 0.25:
                    continue
                t = float(np.dot(v, p.u))
                if -0.3 <= t <= p.length + 0.3:
                    p.cls = GIONG


def detect_section_marks(S):
    """Nét rất đậm ngắn (vết mặt phẳng cắt) + mũi tên lớn cạnh chúng."""
    S.section_strokes = [p for p in S.prims if p.ptype == "s" and p.wcls == "rat_day" and not p.cls
                         and p.length <= 30]
    for p in S.section_strokes:
        p.cls = KH_MC
    # nét 'trung' ngắn, cô lập, cạnh chữ cái đơn -> cũng là ký hiệu mặt cắt
    letters = [t for t in S.texts if len(t.text) == 1 and t.text.isalpha() and t.text.isupper()]
    for p in S.prims:
        if p.ptype == "s" and p.wcls == "trung" and not p.cls and p.length <= 20:
            c = (p.p0 + p.p1) / 2
            for t in letters:
                if np.linalg.norm(t.center - c) < 12:
                    p.cls = KH_MC
                    S.section_strokes.append(p)
                    break
    for a in S.arrows:
        if a.get("dl") is not None and a["dl"]["carriers"]:
            continue
        for p in S.section_strokes:
            d = seg_point_dist(a["tip"][0], a["tip"][1], p.pts[:-1, 0], p.pts[:-1, 1], p.pts[1:, 0], p.pts[1:, 1])
            base = a["tip"] - a["u"] * a["L"]
            d2 = seg_point_dist(base[0], base[1], p.pts[:-1, 0], p.pts[:-1, 1], p.pts[1:, 0], p.pts[1:, 1])
            if min(d.min(), d2.min()) < 2.0:
                a["prim"].cls = MUI_TEN_MC
                a["section"] = True
                break
    # mũi tên mặt cắt có thân là nét mảnh/trung nối với vết cắt
    for a in S.arrows:
        if a.get("section") or not a.get("big"):
            continue


def mark_big_arrows(S):
    if not S.arrows:
        return
    med = float(np.median([a["L"] for a in S.arrows]))
    for a in S.arrows:
        a["big"] = a["L"] > 1.6 * med
