# -*- coding: utf-8 -*-
# Port nguyên văn từ pdfparse/views.py của dự án XCH37 (BV XCH37/0.3D/_Quan ly/scripts, bản 09/12/2026).
# Sửa ở đây phải ghi vào CHANGELOG; giữ API như bản gốc để đối chiếu.
"""Tách hình chiếu (phân cụm hình học), gắn nhãn / tỷ lệ riêng, suy phương pháp chiếu và hướng nhìn,
xuất hình học về mm thật trong hệ tọa độ hình chiếu."""
import math
import re
from collections import defaultdict

import numpy as np
import shapely
from shapely import STRtree

from . import classify as C
from .classify import UF, bbox_inside, bbox_overlap
from .common import parse_scale
from .dims import RE_LABEL, RE_SCALE
from .geom import segment_polyline, chain_polylines

CORE = (C.THAY, C.KHUAT, C.GACH, C.TO_DAC)
ATTACH = (C.TAM, C.HAI_CHAM, C.MANH)


def _union_bbox(bbs):
    return (min(b[0] for b in bbs), min(b[1] for b in bbs), max(b[2] for b in bbs), max(b[3] for b in bbs))


def _area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def cluster_views(S, eps=1.6):
    core = [p for p in S.prims if p.cls in CORE and len(p.pts) >= 2]
    S.views = []
    if not core:
        return
    geoms = np.array([shapely.LineString(p.pts) for p in core], dtype=object)
    tree = STRtree(geoms)
    pairs = tree.query(geoms, predicate="dwithin", distance=eps)
    uf = UF(len(core))
    for i, j in zip(pairs[0], pairs[1]):
        if i != j:
            uf.union(int(i), int(j))
    cl = defaultdict(list)
    for i, p in enumerate(core):
        cl[uf.find(i)].append(p)
    clusters = [{"prims": v, "bbox": _union_bbox([p.bbox for p in v])} for v in cl.values()]
    # gộp cụm nằm trong / chồng lấn bbox cụm khác
    changed = True
    while changed:
        changed = False
        clusters.sort(key=lambda c: -_area(c["bbox"]))
        out = []
        for c in clusters:
            merged = False
            for o in out:
                b, ob = c["bbox"], o["bbox"]
                inter = (max(b[0], ob[0]), max(b[1], ob[1]), min(b[2], ob[2]), min(b[3], ob[3]))
                ia = _area(inter) if inter[0] < inter[2] and inter[1] < inter[3] else 0
                if bbox_inside(b, ob, 1.0) or (ia > 0.25 * max(_area(b), 1e-6)):
                    o["prims"].extend(c["prims"])
                    o["bbox"] = _union_bbox([ob, b])
                    merged = changed = True
                    break
            if not merged:
                out.append(c)
        clusters = out
    # cụm nhỏ: gộp vào cụm lớn gần (<= 6 mm) hoặc bỏ thành chú thích
    big = [c for c in clusters if _size_ok(c)]
    small = [c for c in clusters if not _size_ok(c)]
    for c in small:
        best, bd = None, 1e9
        for o in big:
            d = _bbox_dist(c["bbox"], o["bbox"])
            if d < bd:
                best, bd = o, d
        if best is not None and bd <= 6.0:
            best["prims"].extend(c["prims"])
            best["bbox"] = _union_bbox([best["bbox"], c["bbox"]])
        else:
            for p in c["prims"]:
                p.cls = C.KY_HIEU if p.cls != C.GACH else p.cls
    # Cụm bị tách vì phần nối giữa vẽ nét mảnh (vd. bản vẽ lắp: hai đầu cầu tay vặn nét dày, thân thanh nét mảnh):
    # một nét mảnh liền / hai chấm gạch (chi tiết lân cận, vị trí phụ) chạm (≤ 1 mm) cả cụm nhỏ lẫn cụm lớn hơn nhiều
    # (diện tích < 35 %) → gộp cụm nhỏ vào cụm lớn.
    thin = [p for p in S.prims if p.cls in (C.MANH, C.HAI_CHAM) and len(p.pts) >= 2]
    changed = bool(thin) and len(big) > 1
    while changed:
        changed = False
        for p in thin:
            ln = shapely.LineString(p.pts)
            touch = [c for c in big if ln.distance(shapely.box(*c["bbox"])) <= 1.0]
            if len(touch) < 2:
                continue
            touch.sort(key=lambda c: -_area(c["bbox"]))
            host = touch[0]
            for c in touch[1:]:
                b = c["bbox"]
                small = math.hypot(b[2] - b[0], b[3] - b[1]) <= 20.0  # mảnh nhỏ (đầu cầu ~10 mm), không gộp hình chiếu thật
                if small and _area(b) < 0.35 * _area(host["bbox"]):
                    host["prims"].extend(c["prims"])
                    host["bbox"] = _union_bbox([host["bbox"], c["bbox"]])
                    big.remove(c)
                    changed = True
            if changed:
                break
    big.sort(key=lambda c: (round(c["bbox"][1] / 20), c["bbox"][0]))
    # gắn đường tâm, nét mảnh vào cụm
    att = [p for p in S.prims if p.cls in ATTACH]
    for p in att:
        mid = (p.bbox[0] + p.bbox[2]) / 2, (p.bbox[1] + p.bbox[3]) / 2
        best, ba = None, 1e18
        for c in big:
            b = c["bbox"]
            if b[0] - 4 <= mid[0] <= b[2] + 4 and b[1] - 4 <= mid[1] <= b[3] + 4:
                a = _area(b)
                if a < ba:
                    best, ba = c, a
        if best is None:
            for c in big:
                if bbox_overlap(p.bbox, c["bbox"], 1.0):
                    best = c
                    break
        if best is not None:
            best.setdefault("att", []).append(p)
        elif p.cls == C.MANH:
            p.cls = "chu_thich_manh"
    for i, c in enumerate(big):
        vid = "V%d" % (i + 1)
        for p in c["prims"] + c.get("att", []):
            p.view = vid
        S.views.append({"id": vid, "prims": c["prims"] + c.get("att", []), "bbox": c["bbox"],
                        "nhan": None, "ty_le_nhan": None, "loai": "hinh_chieu"})


def _size_ok(c):
    b = c["bbox"]
    diag = math.hypot(b[2] - b[0], b[3] - b[1])
    L = sum(p.length for p in c["prims"])
    return diag >= 8 and L >= 15 and len(c["prims"]) >= 2


def _bbox_dist(a, b):
    dx = max(0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0, max(a[1], b[1]) - min(a[3], b[3]))
    return math.hypot(dx, dy)


# --------------------------------------------------------------------------------------------- nhãn
def assign_labels(S):
    S.section_letters = []
    for t in S.texts:
        if t.cls:
            continue
        txt = t.text.strip()
        m = RE_LABEL.match(txt)
        letter = None
        rest = ""
        if m and m.group("a") == m.group("b"):
            letter = "%s-%s" % (m.group("a"), m.group("b"))
            rest = m.group("rest")
        elif re.match(r"^[A-ZĐА-Я]$", txt):
            letter = txt
        elif re.match(r"^[A-ZĐА-Я]\s*\(", txt):
            letter = txt[0]
            rest = txt[1:]
        if not letter:
            continue
        sc = None
        ms = RE_SCALE.search(rest)
        if ms:
            sc = parse_scale("%s:%s" % (ms.group(1), ms.group(2)))
        # tỷ lệ ghi ở dòng ngay dưới (vd "TL 2:1")
        if sc is None:
            for t2 in S.texts:
                if t2 is t or t2.cls:
                    continue
                if re.match(r"^\(?\s*(TL|TỶ LỆ|TỈ LỆ)?\s*\d+(?:[.,]\d+)?\s*:\s*\d+(?:[.,]\d+)?\s*\)?$", t2.text, re.I):
                    dv = t2.center - t.center
                    if abs(float(np.dot(dv, t.d))) < 12 and 0 < -float(np.dot(dv, t.n)) < 10:
                        ms = RE_SCALE.search(t2.text)
                        sc = parse_scale("%s:%s" % (ms.group(1), ms.group(2)))
                        t2.cls = "nhan_ty_le"
                        break
        t.info["label"] = letter
        t.info["scale"] = sc
        # chữ đơn cạnh vết cắt -> chữ của mặt phẳng cắt
        if len(letter) == 1:
            near_cut = False
            for p in S.section_strokes:
                d = min(np.linalg.norm(p.p0 - t.center), np.linalg.norm(p.p1 - t.center))
                if d < 14:
                    near_cut = True
                    break
            if not near_cut:
                for a in S.arrows:
                    if a.get("section") or a.get("big"):
                        if np.linalg.norm(a["tip"] - t.center) < 12:
                            near_cut = True
                            break
            if near_cut:
                t.cls = "chu_mat_cat"
                arrow = None
                bd = 1e9
                for a in S.arrows:
                    if a.get("section") or a.get("big"):
                        d = np.linalg.norm(a["tip"] - t.center)
                        if d < bd and d < 15:
                            arrow, bd = a, d
                S.section_letters.append({"chu": letter, "vi_tri_mm": [round(float(v), 2) for v in t.center],
                                          "huong": [round(float(v), 3) for v in arrow["u"]] if arrow else None})
                continue
        # nhãn hình chiếu: nằm trên hình chiếu
        best, bd = None, 1e9
        cx, cy = t.center
        for v in S.views:
            b = v["bbox"]
            if b[0] - 15 <= cx <= b[2] + 15 and cy <= b[1] + 3:
                d = b[1] - cy
                if -3 <= d <= 30 and d < bd:
                    best, bd = v, d
        if best is None:
            for v in S.views:
                b = v["bbox"]
                if b[0] - 2 <= cx <= b[2] + 2 and b[1] - 2 <= cy <= b[3] + 2 and len(letter) > 1:
                    best = v
                    break
        if best is not None and best["nhan"] is None:
            best["nhan"] = letter
            best["ty_le_nhan"] = sc
            best["loai"] = "mat_cat" if "-" in letter else "hinh_chieu_phu"
            t.cls = "nhan_hinh_chieu"
            t.view = best["id"]
        elif best is not None:
            t.cls = "nhan_hinh_chieu"
        else:
            # vòng trích chi tiết
            t.cls = "chu_trich"
    for v in S.views:
        if v["nhan"] and "-" in v["nhan"]:
            ch = v["nhan"][0]
            dirs = [s["huong"] for s in S.section_letters if s["chu"] == ch and s["huong"]]
            if dirs:
                v["huong_nhin"] = {"vector_to": dirs[0], "nguon": "mũi tên vết cắt " + ch}


def detect_isometric(S):
    for v in S.views:
        L = defaultdict(float)
        tot = 0.0
        for p in v["prims"]:
            if p.cls == C.THAY and p.straight:
                a = math.degrees(math.atan2(p.u[1], p.u[0])) % 180
                L[round(a)] += p.length
                tot += p.length
        if tot <= 0:
            continue
        iso = sum(l for a, l in L.items() if min(abs(a - 30), abs(a - 150)) <= 2)
        if iso / tot > 0.25:
            v["loai"] = "hinh_truc_do"


# --------------------------------------------------------------------------------------------- phương pháp chiếu
def projection_method(S):
    res = {"phuong_phap": "goc_thu_nhat", "tin_cay": "thap",
           "can_cu": "mặc định ГОСТ/TCVN (góc chiếu thứ nhất), không thấy ký hiệu phương pháp chiếu"}
    main_views = [v for v in S.views if v["loai"] == "hinh_chieu" and v["nhan"] is None]
    if len(main_views) < 2:
        if main_views:
            main_views[0]["huong_nhin"] = {"ten": "chinh", "nguon": "hình chiếu duy nhất không nhãn"}
        res["can_cu"] += "; trang có < 2 hình chiếu cơ bản nên không kiểm được bằng bố cục"
        return res

    def rel(m, v):
        b, mb = v["bbox"], m["bbox"]
        yov = min(b[3], mb[3]) - max(b[1], mb[1])
        xov = min(b[2], mb[2]) - max(b[0], mb[0])
        if yov > 0.6 * min(b[3] - b[1], mb[3] - mb[1]):
            return "phai_cua" if b[0] > mb[2] - 1 else ("trai_cua" if b[2] < mb[0] + 1 else None)
        if xov > 0.6 * min(b[2] - b[0], mb[2] - mb[0]):
            return "duoi_cua" if b[1] > mb[3] - 1 else ("tren_cua" if b[3] < mb[1] + 1 else None)
        return None

    def key(m):
        # bố cục ГОСТ: hình chiếu đứng ở trên-trái, hình chiếu bằng bên dưới, cạnh bên phải
        sc = 0
        for v in main_views:
            if v is m:
                continue
            r = rel(m, v)
            sc += {"phai_cua": 1, "duoi_cua": 1, "trai_cua": -1, "tren_cua": -1}.get(r, 0)
        n_dims = sum(1 for d in S.dims_out if d.get("view_id") == m["id"])
        return (sc, n_dims, _area(m["bbox"]))

    main = max(main_views, key=key)
    main["huong_nhin"] = {"ten": "chinh", "nguon": "bố cục (hình chiếu khác nằm bên phải/bên dưới) + số kích thước"}
    mb = main["bbox"]
    strong = 0
    for v in main_views:
        if v is main:
            continue
        b = v["bbox"]
        yov = min(b[3], mb[3]) - max(b[1], mb[1])
        xov = min(b[2], mb[2]) - max(b[0], mb[0])
        name = None
        if yov > 0.6 * min(b[3] - b[1], mb[3] - mb[1]):
            name = "trai" if b[0] > mb[2] - 1 else ("phai" if b[2] < mb[0] + 1 else None)
            if abs(b[1] - mb[1]) < 1.5 or abs(b[3] - mb[3]) < 1.5:
                strong += 1
        elif xov > 0.6 * min(b[2] - b[0], mb[2] - mb[0]):
            name = "tren" if b[1] > mb[3] - 1 else ("duoi" if b[3] < mb[1] + 1 else None)
            if abs(b[0] - mb[0]) < 1.5 or abs(b[2] - mb[2]) < 1.5:
                strong += 1
        if name:
            v["huong_nhin"] = {"ten": name, "nguon": "vị trí so với hình chiếu chính (góc chiếu thứ nhất)"}
    if strong:
        res["tin_cay"] = "trung_binh"
        res["can_cu"] = ("không có ký hiệu; %d hình chiếu thẳng hàng (gióng mép) với hình chiếu chính, "
                         "bố cục phù hợp ГОСТ góc chiếu thứ nhất (không loại trừ được góc thứ ba chỉ từ vị trí)"
                         % strong)
    return res


# --------------------------------------------------------------------------------------------- hình học xuất
def _to_view(pt, v):
    k = v["k"]
    return [round((float(pt[0]) - v["goc"][0]) * k, 3), round((v["goc"][1] - float(pt[1])) * k, 3)]


def _arc_out(e, v):
    c = _to_view(e[1], v)
    r = round(e[2] * v["k"], 3)
    a = [math.degrees(math.atan2(-(p[1] - e[1][1]), p[0] - e[1][0])) % 360 for p in (e[3], e[4], e[5])]
    a0, a1, am = a

    def ccw(x, y):
        return (y - x) % 360

    if ccw(a0, am) > ccw(a0, a1):
        a0, a1 = a1, a0
    return {"tam": c, "r": r, "goc_dau": round(a0, 3), "goc_cuoi": round(a1, 3)}


def _empty():
    return {"duong_thang": [], "cung": [], "duong_tron": [], "polyline": []}


def view_geometry(S, v):
    out = {}
    bycls = defaultdict(list)
    for p in v["prims"]:
        bycls[p.cls].append(p)
    for cls, prims in bycls.items():
        g = _empty()
        if cls in (C.KHUAT, C.TAM, C.HAI_CHAM):
            runs = {}
            for p in prims:
                if p.info is not None and isinstance(p.info, dict) and "prims" in p.info:
                    runs[id(p.info)] = p.info
            for run in runs.values():
                if run["kind"] == "line":
                    w = run["w"]
                    nrm = np.array([-w[1], w[0]])
                    base = nrm * run["rho"]
                    a = base + w * run["t0"]
                    b = base + w * run["t1"]
                    g["duong_thang"].append(_to_view(a, v) + _to_view(b, v))
                elif run["kind"] == "circle":
                    g["duong_tron"].append({"tam": _to_view(run["c"], v), "r": round(run["r"] * v["k"], 3)})
                else:
                    c = run["c"]
                    r = run["r"]
                    pa = (c[0] + r * math.cos(run["a0"]), c[1] + r * math.sin(run["a0"]))
                    pb = (c[0] + r * math.cos(run["a1"]), c[1] + r * math.sin(run["a1"]))
                    am = (run["a0"] + run["a1"]) / 2
                    pm = (c[0] + r * math.cos(am), c[1] + r * math.sin(am))
                    g["cung"].append(_arc_out(("arc", c, r, pa, pb, pm), v))
            # nét không thuộc chuỗi (đơn lẻ) -> xuất như nét liền
            singles = [p for p in prims if not (isinstance(p.info, dict) and "prims" in p.info)]
            prims = singles
            if not prims:
                out[cls] = g
                continue
        if cls == C.GACH:
            for p in prims:
                g["duong_thang"].append(_to_view(p.p0, v) + _to_view(p.p1, v))
            out[cls] = g
            continue
        polys = chain_polylines([p.pts for p in prims if p.ptype == "s"], tol=max(0.02, 0.6 * S.q))
        for P, closed in polys:
            els = segment_polyline(P, S.tol, closed)
            # T7: gom đoạn tí hon theo từng chuỗi LIỀN KỀ; trước đây gom cả polyline rồi nối tuần tự → đoạn tí hon ở
            # các góc khác nhau bị nối thành dây cung giả (vd p45 V1 chéo xuyên tấm)
            tiny_runs, tiny = [], []
            for e in els:
                if e[0] == "line" and math.hypot(*(e[2] - e[1])) < 0.6 and len(els) > 6:
                    if tiny and float(np.hypot(*(np.asarray(e[1]) - np.asarray(tiny[-1][2])))) > 1e-6:
                        tiny_runs.append(tiny)
                        tiny = []
                    tiny.append(e)
                    continue
                if tiny:
                    tiny_runs.append(tiny)
                    tiny = []
                if e[0] == "line":
                    g["duong_thang"].append(_to_view(e[1], v) + _to_view(e[2], v))
                elif e[0] == "arc":
                    g["cung"].append(_arc_out(e, v))
                else:
                    g["duong_tron"].append({"tam": _to_view(e[1], v), "r": round(e[2] * v["k"], 3)})
            if tiny:
                tiny_runs.append(tiny)
            for run in tiny_runs:
                g["polyline"].append([_to_view(e[1], v) for e in run] + [_to_view(run[-1][2], v)])
        for p in prims:
            if p.ptype != "s":
                g["polyline"].append([_to_view(q, v) for q in p.pts])
        out[cls] = g
    return out


def geometry_counts(g):
    return {cls: sum(len(x) for x in d.values()) for cls, d in g.items()}
