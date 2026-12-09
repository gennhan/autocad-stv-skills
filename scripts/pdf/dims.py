# -*- coding: utf-8 -*-
# Port nguyên văn từ pdfparse/dims.py của dự án XCH37 (BV XCH37/0.3D/_Quan ly/scripts, bản 09/12/2026).
# Sửa ở đây phải ghi vào CHANGELOG; giữ API như bản gốc để đối chiếu.
"""Chữ kích thước: phân tích chuỗi, ký hiệu vẽ bằng nét (Ø, °), nhám, khung dung sai, bóng chú thích,
gạch chân chữ / đường dẫn; ghép chữ -> đường kích thước + mũi tên -> 2 điểm đo."""
import math
import re

import numpy as np

from . import classify as C
from .classify import Grid
from .geom import fit_circle, seg_point_dist

NUM = r"\d+(?:[.,]\d+)?"
RE_DIM = re.compile(r"^(?:(?P<cnt>\d+)\s*[xX×]\s*)?(?P<pre>Ø|∅|⌀|Φ|SØ|SR|R|M|Tr|G)?\s*(?P<val>" + NUM +
                    r")(?:\s*[xX×]\s*(?P<pitch>" + NUM + r"))?(?P<rest>.*)$")
RE_DEV = re.compile(r"^[+\-±]?\s*" + NUM + r"$")
RE_CHAMFER = re.compile(r"^(?P<a>" + NUM + r")\s*[xX×]\s*(?P<b>45|30|60)\s*°?$")
RE_LABEL = re.compile(r"^(?P<a>[A-ZĐА-Я])\s*[-–—]\s*(?P<b>[A-ZĐА-Я])\b(?P<rest>.*)$")
RE_SCALE = re.compile(r"(?:TL|TỶ LỆ|TỈ LỆ|M)?\s*\(?\s*(\d+(?:[.,]\d+)?)\s*:\s*(\d+(?:[.,]\d+)?)\s*\)?")
RA_SERIES = {0.025, 0.032, 0.04, 0.05, 0.063, 0.08, 0.1, 0.125, 0.16, 0.2, 0.25, 0.32, 0.4, 0.5, 0.63, 0.8, 1.0,
             1.25, 1.6, 2.0, 2.5, 3.2, 4.0, 5.0, 6.3, 8.0, 10.0, 12.5, 16.0, 20.0, 25.0, 32.0, 40.0, 50.0, 63.0,
             80.0, 100.0}


def fnum(s):
    return float(s.replace(",", ".").replace(" ", ""))


def parse_dim(text):
    """Trả dict {loai, gia_tri, tien_to, so_luong, buoc_ren, dung_sai} hoặc None."""
    s = text.strip().replace("ø", "Ø")
    if not s or not re.search(r"\d", s):
        return None
    m = RE_CHAMFER.match(s)
    if m:
        return {"loai": "vat_mep", "gia_tri": fnum(m.group("a")), "goc": float(m.group("b")), "tien_to": "",
                "chuoi": s}
    m = RE_DIM.match(s)
    if not m:
        return None
    pre = m.group("pre") or ""
    rest = (m.group("rest") or "").strip()
    out = {"gia_tri": fnum(m.group("val")), "tien_to": pre, "so_luong": int(m.group("cnt")) if m.group("cnt") else None,
           "buoc_ren": fnum(m.group("pitch")) if m.group("pitch") else None, "dung_sai": None, "chuoi": s}
    if pre in ("Ø", "∅", "⌀", "Φ", "SØ"):
        out["tien_to"] = "Ø"
        out["loai"] = "duong_kinh"
    elif pre in ("R", "SR"):
        out["loai"] = "ban_kinh"
    elif pre in ("M", "Tr", "G"):
        out["loai"] = "ren"
    else:
        out["loai"] = "thang"
    if m.group("pitch") and not pre:
        # "10x20" kiểu tiết diện -> ghi chú
        out["loai"] = "ghi_chu_kt"
    if rest.startswith("°") or rest.startswith("º"):
        out["loai"] = "goc"
        rest = rest[1:].strip()
    if rest:
        tol = parse_tol(rest)
        if tol is None:
            if re.search(r"[A-Za-zÀ-ỹ]", rest):
                out["loai"] = "ghi_chu_kt"
                out["ghi_chu"] = rest
            else:
                return None
        else:
            out["dung_sai"] = tol
    return out


def parse_tol(rest):
    r = rest.strip().replace(" ", "")
    if not r:
        return None
    m = re.match(r"^(?P<fit>[A-Za-z]{1,2}\d{1,2}(?:/[A-Za-z]{1,2}\d{1,2})?)?(?P<devs>.*)$", r)
    fit = m.group("fit")
    devs = m.group("devs")
    tol = {}
    if fit:
        tol["cap_chinh_xac"] = fit
    if devs:
        if devs.startswith("±"):
            v = devs[1:]
            if not re.match("^" + NUM + "$", v):
                return None
            tol["tren"] = fnum(v)
            tol["duoi"] = -fnum(v)
        else:
            nums = re.findall(r"[+\-]?" + NUM, devs)
            if not nums or "".join(nums) != devs:
                return None
            vals = [fnum(x) for x in nums]
            if len(vals) == 1:
                tol["tren" if vals[0] >= 0 and not nums[0].startswith("-") else "duoi"] = vals[0]
            else:
                tol["tren"], tol["duoi"] = max(vals), min(vals)
    return tol if tol else None


# ------------------------------------------------------------------------------------------- tìm nét cạnh chữ
def prims_near(S, bbox):
    return S.pgrid.query(*bbox)


def text_zone(t, t0, t1, s0, s1):
    """bbox (hệ tờ) của vùng chữ nhật trong hệ chữ: t∈[t0,t1], s∈[s0,s1]."""
    pts = [t.p0 + t.d * a + t.n * b for a in (t0, t1) for b in (s0, s1)]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def in_zone(t, P, t0, t1, s0, s1):
    w = P - t.p0
    tt = w @ t.d
    ss = w @ t.n
    return bool(np.all((tt >= t0) & (tt <= t1) & (ss >= s0) & (ss <= s1)))


def detect_symbol_circles(S, t):
    """Ø trước chữ, ° sau chữ (vẽ bằng nét)."""
    h = t.size
    res = {"phi": False, "deg": False, "prims": []}
    L = t.length
    zone = text_zone(t, -1.3 * h, L + 0.9 * h, -0.45 * h, 1.15 * h)
    for p in prims_near(S, zone):
        if p.ptype != "s" or p.cls not in ("", C.MANH, C.KHUAT, C.TAM) or len(p.pts) < 5:
            continue
        fc = fit_circle(p.pts)
        if fc is None or fc[3] > max(0.06, 0.12 * fc[2]):
            continue
        tc, sc = t.local((fc[0], fc[1]))
        r = fc[2]
        if 0.12 * h <= r <= 0.6 * h and -1.2 * h <= tc <= 0.1 * h and -0.3 * h <= sc <= 0.9 * h:
            res["phi"] = True
            res["prims"].append(p)
            # gạch chéo của Ø
            sz = text_zone(t, tc - 1.8 * r, tc + 1.8 * r, sc - 1.8 * r, sc + 1.8 * r)
            for q in prims_near(S, sz):
                if q is not p and q.ptype == "s" and q.straight and q.cls in ("", C.MANH) and q.length < 3.6 * r and \
                        in_zone(t, q.pts, tc - 1.8 * r, tc + 1.8 * r, sc - 1.8 * r, sc + 1.8 * r):
                    res["prims"].append(q)
        elif 0.04 * h <= r <= 0.25 * h and L - 0.3 * h <= tc <= L + 0.8 * h and 0.3 * h <= sc <= 1.15 * h:
            res["deg"] = True
            res["prims"].append(p)
    return res


def detect_roughness(S, t):
    """Chữ số nằm trên ký hiệu nhám (chữ V 60°) -> True."""
    h = t.size
    zone = (t.bbox[0] - 2.5 * h, t.bbox[1] - 2.5 * h, t.bbox[2] + 2.5 * h, t.bbox[3] + 2.5 * h)
    cand = [p for p in prims_near(S, zone) if p.ptype == "s" and p.straight and p.cls in ("", C.MANH, C.GIONG, C.GACH)
            and p.length <= 6 * h and C.bbox_overlap(p.bbox, zone)]
    for i, a in enumerate(cand):
        for b in cand[i + 1:]:
            for pa, oa in ((a.p0, a.p1), (a.p1, a.p0)):
                for pb, ob in ((b.p0, b.p1), (b.p1, b.p0)):
                    if abs(pa[0] - pb[0]) < 0.2 and abs(pa[1] - pb[1]) < 0.2:
                        va, vb = oa - pa, ob - pb
                        na, nb = np.linalg.norm(va), np.linalg.norm(vb)
                        if na < 0.5 or nb < 0.5:
                            continue
                        ang = math.degrees(math.acos(max(-1, min(1, float(np.dot(va, vb) / na / nb)))))
                        if 50 <= ang <= 70:
                            return [a, b]
    return None


def detect_weld(S, t):
    """Ký hiệu hàn góc (tam giác vuông nhỏ) ngay trước chữ số chiều cao mối hàn."""
    h = t.size
    zone = text_zone(t, -2.2 * h, 0.2 * h, -0.4 * h, 1.3 * h)
    perp = diag = 0
    found = []
    for p in prims_near(S, zone):
        if p.ptype != "s" or not p.straight or p.cls not in ("", C.MANH, C.KY_HIEU, C.GIONG) or p.length > 1.6 * h:
            continue
        if not in_zone(t, p.pts, -2.2 * h, 0.25 * h, -0.45 * h, 1.35 * h):
            continue
        c = abs(float(np.dot(p.u, t.d)))
        if c < 0.1:
            perp += 1
            found.append(p)
        elif 0.55 < c < 0.85:
            diag += 1
            found.append(p)
    return found if perp >= 1 and diag >= 1 else None


def detect_frame_box(S, t):
    """Chữ nằm trong khung (khung dung sai hình học / chuẩn): có nét song song sát trên và sát dưới."""
    h = t.size
    L = t.length
    zone = text_zone(t, -0.5 * h, L + 0.5 * h, -0.8 * h, 1.5 * h)
    above = below = None
    for p in prims_near(S, zone):
        if p.ptype != "s" or not p.straight or p.cls not in ("", C.MANH, C.KHUNG_TEN):
            continue
        if abs(float(np.dot(p.u, t.d))) < 0.995:
            continue
        ta, sa = t.local(p.p0)
        tb, sb = t.local(p.p1)
        lo, hi = min(ta, tb), max(ta, tb)
        if lo > 0.1 * L + 0.2 or hi < 0.9 * L - 0.2:
            continue
        s = (sa + sb) / 2
        if 0.72 * h <= s <= 1.35 * h:
            above = p
        elif -0.55 * h <= s <= 0.05 * h:
            below = p
    if above is not None and below is not None:
        return [above, below]
    return None


# ------------------------------------------------------------------------------------------- gạch chân / đường dẫn
def find_shelf(S, t, max_below=1.9):
    h = t.size
    L = t.length
    zone = text_zone(t, -0.5 * h, L + 0.5 * h, -max_below - 0.3, 0.4)
    best = None
    for p in prims_near(S, zone):
        if p.ptype != "s" or not p.straight or p.cls not in ("", C.MANH, C.GIONG):
            continue
        if abs(float(np.dot(p.u, t.d))) < 0.995:
            continue
        ta, sa = t.local(p.p0)
        tb, sb = t.local(p.p1)
        s = (sa + sb) / 2
        if not (-max_below <= s <= 0.35):
            continue
        lo, hi = min(ta, tb), max(ta, tb)
        ov = min(hi, L) - max(lo, 0)
        if ov < 0.5 * L:
            continue
        if best is None or abs(s + 0.8) < abs(best[1] + 0.8):
            best = (p, s)
    return best[0] if best else None


def leaders_from(S, shelf):
    """Các nét nối vào hai đầu giá chữ (không cùng phương)."""
    out = []
    for end in (shelf.p0, shelf.p1):
        zone = (end[0] - 0.6, end[1] - 0.6, end[0] + 0.6, end[1] + 0.6)
        for p in prims_near(S, zone):
            if p is shelf or p.ptype != "s" or p.cls not in ("", C.MANH, C.KT, C.GIONG, C.DAN):
                continue
            if p.straight and abs(float(np.dot(p.u, shelf.u))) > 0.99:
                continue
            for e, far in ((p.p0, p.p1), (p.p1, p.p0)):
                if abs(e[0] - end[0]) < 0.6 and abs(e[1] - end[1]) < 0.6:
                    out.append((p, end, far))
                    break
    return out


# ------------------------------------------------------------------------------------------- bóng chú thích
def detect_balloons(S, dim_size):
    S.balloons = []
    sd = S.sheet_doc or {}
    assembly = sd.get("loai") in ("cum_lap", "cum_han", "tong_lap") or str(sd.get("ky_hieu", "")).upper().endswith(".BL")
    for t in S.texts:
        if t.cls or not re.match(r"^\d{1,3}[a-zа-я]?$", t.text):
            continue
        big = t.size >= 1.25 * dim_size or t.bold or assembly
        if not big:
            continue
        shelf = find_shelf(S, t, 2.6)
        if shelf is None:
            continue
        leads = leaders_from(S, shelf)
        if not leads:
            continue
        p, end, far = max(leads, key=lambda x: x[0].length)
        # đầu đường dẫn: chấm hoặc mũi tên gần đầu xa
        target = far.copy()
        kind = "dau_tu_do"
        for dt in S.dots:
            if np.linalg.norm(dt["c"] - far) < 1.5:
                target, kind = dt["c"].copy(), "cham"
                break
        else:
            for a in S.arrows:
                if np.linalg.norm(a["tip"] - far) < 3.0:
                    target, kind = a["tip"].copy(), "mui_ten"
                    break
        t.cls = "bong"
        shelf.cls = C.BONG
        p.cls = C.BONG
        S.balloons.append({"so": t.text, "vi_tri_mm": [round(float(t.center[0]), 2), round(float(t.center[1]), 2)],
                           "gia_chu_mm": [round(float(v), 2) for v in (*shelf.p0, *shelf.p1)],
                           "diem_dau_mm": [round(float(target[0]), 2), round(float(target[1]), 2)],
                           "kieu_dau": kind, "_target": target})


# ------------------------------------------------------------------------------------------- ghép
def collect_dim_texts(S):
    """Tạo danh sách ứng viên kích thước từ text (ngoài khung tên/bảng kê)."""
    dims = []
    dev_texts = []
    nsz = [t.size for t in S.texts if not t.cls and re.match(r"^[ØRM]?\d", t.text)]
    med_size = float(np.median(nsz)) if nsz else 4.0
    for t in S.texts:
        if t.cls:
            continue
        if RE_DEV.match(t.text) and (t.text[0] in "+-±" or t.text.strip() == "0"):
            dev_texts.append(t)
            continue
        if RE_DEV.match(t.text) and fnum(t.text) < 1 and t.size <= 0.9 * med_size:
            dev_texts.append(t)
            continue
        pd = parse_dim(t.text)
        if pd is None:
            continue
        dims.append((t, pd))
    # gắn sai lệch xếp chồng
    for dt in dev_texts:
        best, bd = None, 1e9
        for t, pd in dims:
            if abs(float(np.dot(t.d, dt.d))) < 0.98:
                continue
            tt, ss = t.local(dt.p0)
            if -0.6 * t.size <= ss <= 1.6 * t.size and 0.2 * t.length - 1 <= tt <= t.length + 1.5 * t.size:
                dd = abs(tt - t.length) + abs(ss)
                if dd < bd:
                    best, bd = (t, pd), dd
        if best is not None:
            t, pd = best
            dt.cls = "dung_sai"
            dt.used = True
            v = fnum(dt.text.replace("±", ""))
            tol = pd.get("dung_sai") or {}
            _, s_dev = t.local(dt.p0)
            if dt.text.startswith("±"):
                tol["tren"], tol["duoi"] = v, -v
            else:
                tol.setdefault("_ds", []).append((s_dev, v))
            pd["dung_sai"] = tol
    for t, pd in dims:
        tol = pd.get("dung_sai")
        if tol and "_ds" in tol:
            lst = tol.pop("_ds")
            if "tren" in tol and len(lst) == 1:
                tol["duoi"] = lst[0][1]
            elif "duoi" in tol and len(lst) == 1:
                tol["tren"] = lst[0][1]
            else:
                lst.sort(key=lambda x: -x[0])
                vals = [v for s, v in lst]
                if "tren" in tol:
                    vals = [tol.pop("tren")] + vals
                if "duoi" in tol:
                    vals = vals + [tol.pop("duoi")]
                if len(vals) >= 2:
                    tol["tren"], tol["duoi"] = vals[0], vals[-1]
                elif vals:
                    tol["tren" if vals[0] >= 0 else "duoi"] = vals[0]
    return dims


def _project(dl, P):
    return float(np.dot(P - dl["origin"], dl["w"]))


def match_linear(S, t, pd):
    """Tìm đường kích thước song song với chữ, ngay dưới chân chữ; chọn cặp mũi tên."""
    best = None
    tc_pt = (t.p0 + t.p1) / 2
    for dl in S.dimlines:
        if dl["kind"] != "line" or dl.get("big"):
            continue
        if abs(float(np.dot(dl["w"], t.d))) < 0.995:
            continue
        # khoảng cách từ chân chữ tới đường
        s_line = float(np.dot(dl["origin"] - t.p0, t.n) + 0)
        # origin là một điểm trên đường; khoảng cách vuông góc theo n (n ⟂ w)
        if not (-2.6 <= s_line <= 0.8):
            continue
        tc = _project(dl, tc_pt)
        half = t.length / 2
        if tc < dl["t0"] - half - 2.0 or tc > dl["t1"] + half + 2.0:
            continue
        arrows = sorted(dl["arrows"], key=lambda a: _project(dl, a["tip"]))
        ts = [_project(dl, a["tip"]) for a in arrows]
        sg = [float(np.dot(a["u"], dl["w"])) for a in arrows]
        pairs = []
        for i in range(len(arrows)):
            for j in range(i + 1, len(arrows)):
                if sg[i] * sg[j] >= 0 or ts[j] - ts[i] < 0.2:
                    continue
                between = sum(1 for k in range(i + 1, j) if ts[i] + 0.05 < ts[k] < ts[j] - 0.05)
                if tc < ts[i]:
                    along = ts[i] - tc
                elif tc > ts[j]:
                    along = tc - ts[j]
                else:
                    along = 0.0
                inside = sg[i] < 0 < sg[j]  # mũi tên chĩa ra ngoài (kiểu thường)
                covered = dl["t0"] - 0.5 <= tc <= dl["t1"] + 0.5  # chữ đặt trên phần kéo dài của đường KT
                pen = (along * 0.6 if not covered else 0.4 + along * 0.04) + between * 4 + (0 if inside else 0.3)
                if along > 0 and inside and ts[j] - ts[i] > 2.5 * t.length:
                    pen += 2  # chữ nằm ngoài một kích thước dài: ít khả năng
                pairs.append((pen, arrows[i], arrows[j]))
        score_s = abs(s_line + 1.0) * 0.8
        for pen, a1, a2 in pairs:
            sc = pen + score_s
            if best is None or sc < best[0]:
                best = (sc, dl, a1, a2)
        if not pairs and len(arrows) == 1 and pd["loai"] in ("duong_kinh", "ren", "thang"):
            sc = 3.0 + score_s + 0.3 * abs(tc - ts[0]) / max(1, t.length)
            if best is None or sc < best[0]:
                best = (sc, dl, arrows[0], None)
    if best is None or best[0] > 7:
        return None
    return best


def half_dim_point(S, dl, a):
    """Kích thước một mũi tên (nửa đối xứng): tìm trục (đường tâm) cắt đường kích thước."""
    T = a["tip"]
    w = dl["w"]
    sgn = float(np.dot(a["u"], w))
    best = None
    for c in dl["carriers"]:
        far = c.p1 if np.dot(c.p1 - T, w) * -sgn > np.dot(c.p0 - T, w) * -sgn else c.p0
        L = abs(float(np.dot(far - T, w)))
        if L < 0.5:
            continue
        seg = (T, far)
        zone = (min(T[0], far[0]) - 0.5, min(T[1], far[1]) - 0.5, max(T[0], far[0]) + 0.5, max(T[1], far[1]) + 0.5)
        for p in S.pgrid.query(*zone):
            if p.cls != C.TAM or not p.straight:
                continue
            if abs(float(np.dot(p.u, w))) > 0.05:
                continue
            # giao điểm
            d = far - T
            M = np.array([[d[0], -(p.p1 - p.p0)[0]], [d[1], -(p.p1 - p.p0)[1]]])
            try:
                st = np.linalg.solve(M, p.p0 - T)
            except np.linalg.LinAlgError:
                continue
            if 0.02 < st[0] <= 1.05:
                X = T + d * st[0]
                dist = float(np.linalg.norm(X - T))
                if best is None or dist < best[0]:
                    best = (dist, X)
    return best


def find_arc_at(S, T, u=None, view_cls=(C.THAY, C.KHUAT, C.MANH, C.TAM), r_expect=None):
    """Cung/đường tròn hình học đi qua điểm T (đầu mũi tên). r_expect (mm giấy, ước từ giá trị ghi và tỷ lệ
    sơ bộ) chỉ dùng để chọn giữa các cung cùng chạm đầu mũi tên."""
    best = None
    els = S.arc_grid.query(T[0] - 0.6, T[1] - 0.6, T[0] + 0.6, T[1] + 0.6) if S.arc_grid is not None else []
    for e in els:
        p = None
        if True:
            c, r = e[1], e[2]
            if r < 0.2:
                continue
            dd = abs(math.hypot(T[0] - c[0], T[1] - c[1]) - r)
            if dd > 0.25 + S.q:
                continue
            if e[0] == "arc" and not _angle_in_arc(T, e, max(0.05, 0.5 / max(r, 0.1))):
                continue
            rad_ok = 1.0
            if u is not None:
                rv = np.array([T[0] - c[0], T[1] - c[1]])
                rv /= (np.linalg.norm(rv) or 1)
                rad_ok = abs(float(np.dot(rv, u)))
                if rad_ok < 0.75:
                    continue
            sc = dd + (1 - rad_ok)
            if r_expect:
                sc += 0.5 * min(3.0, abs(math.log(max(r, 1e-3) / r_expect)))
            if best is None or sc < best[0]:
                best = (sc, c, r, p)
    # nét đứt dạng cung (đường tâm vòng lỗ / lỗ khuất)
    if best is None:
        for run in S.runs:
            if run["kind"] == "line":
                continue
            c, r = run["c"], run["r"]
            dd = abs(math.hypot(T[0] - c[0], T[1] - c[1]) - r)
            if dd <= 0.25 + S.q and (best is None or dd < best[0]):
                best = (dd, c, r, None)
    return best


def _angle_in_arc(T, e, tol=0.05):
    c = e[1]
    a0 = math.atan2(e[3][1] - c[1], e[3][0] - c[0])
    a1 = math.atan2(e[4][1] - c[1], e[4][0] - c[0])
    am = math.atan2(e[5][1] - c[1], e[5][0] - c[0])
    at = math.atan2(T[1] - c[1], T[0] - c[0])

    def ccw(a, b):
        return (b - a) % (2 * math.pi)

    span = ccw(a0, a1)
    if ccw(a0, am) <= span:
        return ccw(a0, at) <= span + tol or ccw(at, a0) < tol
    span = ccw(a1, a0)
    return ccw(a1, at) <= span + tol or ccw(at, a1) < tol


def match_leader(S, t, pd):
    """Kích thước đường kính/bán kính ghi qua đường dẫn: chữ trên giá -> đường dẫn có mũi tên chạm cung."""
    cands = []
    shelf = find_shelf(S, t)
    ends = []
    if shelf is not None:
        ends = [shelf.p0, shelf.p1]
    h = t.size
    c_pt = t.center
    for dl in S.dimlines:
        if dl["kind"] != "line" or dl.get("big"):
            continue
        ok = False
        for c in dl["carriers"]:
            for e in (c.p0, c.p1):
                for se in ends:
                    if abs(e[0] - se[0]) < 0.7 and abs(e[1] - se[1]) < 0.7:
                        ok = True
            d = seg_point_dist(c_pt[0], c_pt[1], c.p0[0], c.p0[1], c.p1[0], c.p1[1])
            if d < 1.0 * h:
                ok = True
        if not ok and not dl["carriers"]:
            for a in dl["arrows"]:
                if np.linalg.norm(a["tip"] - c_pt) < 2.5 * h:
                    ok = True
        if ok:
            cands.append(dl)
    best = None
    for dl in cands:
        arrows = dl["arrows"]
        # hai mũi tên ngược chiều trên cùng đường -> đo thẳng (đường kính qua tâm)
        if pd["loai"] in ("duong_kinh", "ren") and len(arrows) >= 2:
            ar = sorted(arrows, key=lambda a: _project(dl, a["tip"]))
            a1, a2 = ar[0], ar[-1]
            if np.dot(a1["u"], a2["u"]) < -0.9:
                d = float(np.linalg.norm(a2["tip"] - a1["tip"]))
                sc = 0.5
                if best is None or sc < best[0]:
                    best = (sc, "thang", a1["tip"], a2["tip"], d, dl, None)
        r_exp = None
        if getattr(S, "k_est", None):
            r_exp = pd["gia_tri"] / S.k_est / (1 if pd["loai"] == "ban_kinh" else 2)
        for a in arrows:
            arc = find_arc_at(S, a["tip"], a["u"], r_expect=r_exp)
            if arc is None and pd["loai"] == "ban_kinh":
                # đường kích thước bán kính đi từ tâm (giao các đường tâm) tới cung
                for c in dl["carriers"]:
                    far = c.p1 if np.linalg.norm(c.p1 - a["tip"]) > np.linalg.norm(c.p0 - a["tip"]) else c.p0
                    zone = (far[0] - 0.3, far[1] - 0.3, far[0] + 0.3, far[1] + 0.3)
                    n_tam = 0
                    for q in S.pgrid.query(*zone):
                        if q.cls == C.TAM and q.straight:
                            v = far - q.p0
                            if abs(v[0] * q.u[1] - v[1] * q.u[0]) < 0.2 and -0.2 <= float(np.dot(v, q.u)) <= q.length + 0.2:
                                n_tam += 1
                    if n_tam >= 1:
                        d = float(np.linalg.norm(far - a["tip"]))
                        sc = 1.8
                        if best is None or sc < best[0]:
                            best = (sc, "tam", far.copy(), a["tip"], d, dl, None)
                continue
            if arc is None:
                continue
            sc0, c, r, p = arc
            cpt = np.array(c)
            if pd["loai"] == "ban_kinh":
                d = r
                p1, p2 = cpt, a["tip"]
            else:
                d = 2 * r
                p1, p2 = a["tip"], 2 * cpt - a["tip"]
            sc = 1.0 + sc0
            if best is None or sc < best[0]:
                best = (sc, "cung", p1, p2, d, dl, (c, r))
    return best


def match_angle(S, t, pd):
    best = None
    c_pt = t.center
    for dl in S.dimlines:
        if dl["kind"] != "arc" or len(dl["arrows"]) < 1:
            continue
        c, r = dl["c"], dl["r"]
        dd = abs(math.hypot(c_pt[0] - c[0], c_pt[1] - c[1]) - r)
        if dd > 2.2 * t.size:
            continue
        if len(dl["arrows"]) >= 2:
            angs = [math.atan2(a["tip"][1] - c[1], a["tip"][0] - c[0]) for a in dl["arrows"]]
            at = math.atan2(c_pt[1] - c[1], c_pt[0] - c[0])
            # chọn cặp mũi tên kẹp chữ (hoặc gần nhất)
            for i in range(len(angs)):
                for j in range(i + 1, len(angs)):
                    span = (angs[j] - angs[i]) % (2 * math.pi)
                    if span > math.pi:
                        lo, sp = angs[j], 2 * math.pi - span
                    else:
                        lo, sp = angs[i], span
                    rel = (at - lo) % (2 * math.pi)
                    along = 0 if rel <= sp else min(rel - sp, 2 * math.pi - rel) * r
                    sc = dd + along
                    if best is None or sc < best[0]:
                        best = (sc, dl, dl["arrows"][i], dl["arrows"][j], math.degrees(sp))
    if best is None or best[0] > 8:
        return None
    # chính xác hơn: góc giữa hai đường gióng (hướng tâm) đi qua hai đầu mũi tên
    sc, dl, a1, a2, deg = best
    dirs = []
    for a in (a1, a2):
        T = a["tip"]
        rv = T - np.array(dl["c"])
        rv /= (np.linalg.norm(rv) or 1)
        bestp = None
        for p in S.pgrid.query(T[0] - 0.4, T[1] - 0.4, T[0] + 0.4, T[1] + 0.4):
            if p.ptype != "s" or not p.straight or p.length < 2 or p.cls in (C.KT, C.GACH):
                continue
            if abs(float(np.dot(p.u, rv))) < 0.97:
                continue
            v = T - p.p0
            if abs(v[0] * p.u[1] - v[1] * p.u[0]) > 0.2:
                continue
            if bestp is None or p.length > bestp.length:
                bestp = p
        if bestp is None:
            break
        dirs.append(bestp.u * (1 if float(np.dot(bestp.u, rv)) > 0 else -1))
    if len(dirs) == 2:
        ang = math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(dirs[0], dirs[1]))))))
        if abs(ang - deg) < 3:
            deg = ang
    return sc, dl, a1, a2, deg


def match_all(S):
    """Ghép mọi chữ kích thước; trả list dimension dict (chưa có tỷ lệ/hiệu chuẩn)."""
    out = []
    cand = collect_dim_texts(S)
    sizes = [t.size for t, pd in cand]
    S.dim_text_size = float(np.median(sizes)) if sizes else 3.5
    for t, pd in cand:
        rec = {"text_id": t.id, "chu": t.text, "pd": pd, "t": t}
        if pd["loai"] in ("vat_mep", "ghi_chu_kt"):
            t.cls = "ghi_chu"
            continue
        sym = detect_symbol_circles(S, t)
        if sym["phi"] and pd["loai"] == "thang":
            pd["loai"] = "duong_kinh"
            pd["tien_to"] = "Ø"
        if sym["deg"]:
            pd["loai"] = "goc"
        for p in sym["prims"]:
            p.cls = C.KY_HIEU
        if pd["loai"] != "goc" and detect_frame_box(S, t):
            t.cls = "dung_sai_hinh_hoc"
            for p in detect_frame_box(S, t) or []:
                p.cls = C.KY_HIEU
            continue
        if pd["loai"] in ("thang",) and pd["gia_tri"] in RA_SERIES:
            v = detect_roughness(S, t)
            if v:
                t.cls = "nham"
                for p in v:
                    p.cls = C.KY_HIEU
                continue
        if pd["loai"] == "thang" and pd["gia_tri"] <= 30:
            wv = detect_weld(S, t)
            if wv:
                t.cls = "han"
                for p in wv:
                    p.cls = C.KY_HIEU
                continue
        if pd["gia_tri"] == 0:
            continue
        rec["sym"] = sym
        t.cls = "kich_thuoc"
        out.append(rec)
    # ghép
    for rec in out:
        t, pd = rec["t"], rec["pd"]
        rec["match"] = None
        if pd["loai"] == "goc":
            m = match_angle(S, t, pd)
            if m:
                sc, dl, a1, a2, deg = m
                rec["match"] = {"kieu": "goc", "p1": a1["tip"], "p2": a2["tip"], "do_ve": deg, "dl": dl,
                                "tam": dl["c"], "diem": 1 / (1 + sc)}
            continue
        m = None
        if pd["loai"] in ("thang", "duong_kinh", "ren"):
            m = match_linear(S, t, pd)
            if m:
                sc, dl, a1, a2 = m
                if a2 is None:
                    hp = half_dim_point(S, dl, a1)
                    if hp is None:
                        m = None
                    else:
                        dist, X = hp
                        rec["match"] = {"kieu": "nua", "p1": a1["tip"], "p2": 2 * X - a1["tip"], "do_ve": 2 * dist,
                                        "dl": dl, "diem": 1 / (1 + sc)}
                else:
                    rec["match"] = {"kieu": "thang", "p1": a1["tip"], "p2": a2["tip"],
                                    "do_ve": abs(_project(dl, a2["tip"]) - _project(dl, a1["tip"])), "dl": dl,
                                    "diem": 1 / (1 + sc)}
    # tỷ lệ sơ bộ từ các kích thước thẳng đã ghép (để chọn cung cho R/Ø ghi qua đường dẫn)
    rat = [rec["pd"]["gia_tri"] / rec["match"]["do_ve"] for rec in out
           if rec.get("match") and rec["match"]["kieu"] == "thang" and rec["match"]["do_ve"] > 3]
    S.k_est = float(np.median(rat)) if rat else getattr(S, "k_tb", None)
    for rec in out:
        t, pd = rec["t"], rec["pd"]
        if rec.get("match") is None and pd["loai"] in ("duong_kinh", "ban_kinh", "ren", "thang"):
            if pd["loai"] == "thang" and not rec["sym"]["phi"]:
                continue
            ml = match_leader(S, t, pd)
            if ml:
                sc, kieu, p1, p2, d, dl, circ = ml
                rec["match"] = {"kieu": "duong_dan_" + kieu, "p1": p1, "p2": p2, "do_ve": d, "dl": dl,
                                "diem": 1 / (1 + sc), "cung": circ}
    # đánh dấu dùng
    for rec in out:
        m = rec["match"]
        if m:
            m["dl"]["used"] = True
    return out
