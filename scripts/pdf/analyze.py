# -*- coding: utf-8 -*-
"""analyze_page(pdf_path, page): phân tích một trang bản vẽ PDF vector.

Viết lại từ pdfparse/extract.py (XCH37): giữ nguyên trình tự phân loại – ghép kích thước – tách hình chiếu, bỏ
phụ thuộc pdf_inventory.json / doc\\*.json. Thông tin khung tên lấy tự động (title_block.py) hoặc từ `meta`
người dùng đưa vào (ưu tiên meta). Trả (Sheet, result); Sheet giữ nét/chữ/kích thước để to_spec.py dựng spec."""
import math
import re
import time
from pathlib import Path

import numpy as np
import pymupdf

from . import classify as C
from . import dims as D
from . import title_block as TB
from . import views as V
from .common import PT2MM, STD_SCALES, parse_scale, scale_str
from .geom import read_paths, segment_polyline, chain_polylines
from .text import read_texts

VERSION = "stv-pdf-1.0 (pdfparse gd1b-1.0)"


class Sheet:
    def __init__(self, pdf_path, page_no, meta=None):
        self.pdf_path = str(Path(pdf_path).resolve())
        self.page_no = int(page_no)
        self.doc = pymupdf.open(self.pdf_path)
        if not 1 <= self.page_no <= len(self.doc):
            raise ValueError(f"trang {page_no} ngoài phạm vi 1..{len(self.doc)}")
        self.page = self.doc[self.page_no - 1]
        r = self.page.rect  # đã xoay (hiển thị)
        self.W, self.H = r.width * PT2MM, r.height * PT2MM
        self.rot = self.page.rotation
        # sheet_doc: các mô-đun port (dims.detect_balloons) đọc 'loai', 'ky_hieu' từ đây
        self.sheet_doc = dict(meta or {})
        self._el_cache = {}
        self.flags = []

    def elements_of(self, p):
        e = self._el_cache.get(p.id)
        if e is None:
            e = segment_polyline(p.pts, self.tol, p.closed)
            self._el_cache[p.id] = e
        return e

    def close(self):
        self.doc.close()


def _pt(p, n=3):
    return [round(float(p[0]), n), round(float(p[1]), n)]


def run(pdf_path, page_no, meta=None):
    """Phân tích trang, trả (Sheet, result dict)."""
    t0 = time.time()
    S = Sheet(pdf_path, page_no, meta)
    S.prims, S.q, qfrac = read_paths(S.page)
    S.tol = 0.75 * S.q + 0.012
    S.texts = read_texts(S.page)
    for p in S.prims:
        p.set_straight(S.tol)
    C.width_groups(S)
    C.detect_frame(S)
    C.detect_title_block(S)
    # khung tên: đọc chữ trong ô (meta người dùng ghi đè)
    S.title = TB.read(S)
    for k, v in (meta or {}).items():
        if v not in (None, ""):
            S.title[k] = v
            S.title.setdefault("_nguon", {})[k] = "meta"
    S.sheet_doc.update({k: v for k, v in S.title.items() if not k.startswith("_")})
    trang_loai = S.sheet_doc.get("trang_loai", "")
    is_list = trang_loai == "bang_ke"
    for t in S.texts:
        c = t.center
        if C.bbox_inside((c[0], c[1], c[0], c[1]), S.tb, 0.3):
            t.cls = "khung_ten"
        elif S.table and C.bbox_inside((c[0], c[1], c[0], c[1]), S.table, 0.3):
            t.cls = "bang_ke"
        elif c[0] < S.frame[0] - 0.5 or c[0] > S.frame[2] + 0.5 or c[1] < S.frame[1] - 0.5 or c[1] > S.frame[3] + 0.5:
            t.cls = "ngoai_khung"
    if is_list:
        for p in S.prims:
            if not p.cls:
                p.cls = C.BANG_KE
        for t in S.texts:
            if not t.cls:
                t.cls = "bang_ke"
    C.classify_fills(S)
    C.mark_big_arrows(S)
    classify_dash_attr(S)
    C.detect_dashes(S)
    C.detect_hatch(S)
    C.detect_dim_lines(S)
    C.detect_extension_lines(S)
    C.detect_section_marks(S)
    S.pgrid = C.Grid(S.prims, lambda p: p.bbox, 6.0)
    for p in S.prims:
        if not p.cls:
            if p.ptype == "s":
                p.cls = C.THAY if C.is_thick(p) else C.MANH
            else:
                p.cls = C.TO_DAC
    build_model_elements(S)
    fix_center_runs(S)
    num_sizes = [t.size for t in S.texts if not t.cls and D.parse_dim(t.text)]
    dim_size = float(np.median(num_sizes)) if num_sizes else 4.0
    D.detect_balloons(S, dim_size)
    S.k_tb = parse_scale(S.sheet_doc.get("ty_le", ""))
    recs = D.match_all(S)
    S.recs = recs
    for t in S.texts:
        if t.cls in ("khung_ten", "bang_ke", "ngoai_khung"):
            continue
        sh = D.find_shelf(S, t)
        if sh is not None and sh.cls in ("", C.MANH):
            sh.cls = C.CHAN
            t.info["shelf"] = sh
            for p, end, far in D.leaders_from(S, sh):
                if p.cls in ("", C.MANH):
                    p.cls = C.DAN
                t.info.setdefault("leader_to", []).append(far)
    for dl in S.dimlines:
        if not dl["used"] and dl["kind"] == "line" and len(dl["arrows"]) == 1:
            for c in dl["carriers"]:
                c.cls = C.DAN
    for t in S.texts:
        if t.cls:
            continue
        h = t.size
        zone = (t.bbox[0] - 0.6 * h, t.bbox[1] - 0.6 * h, t.bbox[2] + 0.6 * h, t.bbox[3] + 0.6 * h)
        for p in S.pgrid.query(*zone):
            if p.ptype == "s" and p.wcls == "manh" and p.cls in ("", C.MANH) and p.length <= 2.2 * h and \
                    C.bbox_inside(p.bbox, zone):
                p.cls = C.KY_HIEU
    for p in S.prims:
        if p.cls:
            continue
        if p.ptype == "s":
            p.cls = C.THAY if C.is_thick(p) else C.MANH
        else:
            p.cls = C.TO_DAC
    circles = [e for e in S.model_arcs if e[0] == "circle" and e[-1] == C.THAY]
    circles += [("circle", r["c"], r["r"]) for r in S.runs if r["kind"] == "circle" and r["cls"] == C.KHUAT]
    if circles:
        cg = C.Grid(circles, lambda e: (e[1][0] - e[2], e[1][1] - e[2], e[1][0] + e[2], e[1][1] + e[2]), 8.0)
        for p in S.prims:
            if p.cls == C.MANH and p.straight and p.length < 80:
                mid = (p.p0 + p.p1) / 2
                for e in cg.query(mid[0] - 0.5, mid[1] - 0.5, mid[0] + 0.5, mid[1] + 0.5):
                    v = np.array(e[1]) - p.p0
                    if abs(v[0] * p.u[1] - v[1] * p.u[0]) < 0.15 and p.length < 3.2 * e[2] + 12:
                        p.cls = C.TAM
                        break
    if not is_list:
        V.cluster_views(S)
    else:
        S.views = []
    S.dims_out = []
    V.assign_labels(S)
    V.detect_isometric(S)
    for rec in recs:
        rec["view"] = _view_of(S, rec)
    _build_dims(S, recs, S.k_tb)
    proj = V.projection_method(S) if S.views else {"phuong_phap": None, "tin_cay": None,
                                                   "can_cu": "không có hình chiếu"}
    notes = _notes(S)
    res = _assemble(S, recs, proj, notes, qfrac, trang_loai)
    res["stats"]["thoi_gian_s"] = round(time.time() - t0, 2)
    return S, res


def classify_dash_attr(S):
    """Nét có thuộc tính dashes của PDF (AutoCAD và nhiều phần mềm xuất kiểu này; Inventor thì vẽ từng gạch rời
    – detect_dashes lo). Mẫu 2 số → nét khuất; 4 số gạch dài + chấm → đường tâm, 4 số đều → khuất; 6 số → hai
    chấm gạch."""
    S.n_dash_attr = 0
    for p in S.prims:
        if p.ptype != "s" or p.cls or not p.dashes or p.wcls == "rat_day":
            continue
        d = [abs(x) for x in p.dashes]
        if len(d) % 2:
            d = d * 2                       # PDF: mẫu số lẻ lặp lại
        n = len(d)
        if n == 2:
            p.cls = C.KHUAT
        elif n == 4:
            p.cls = C.TAM if max(d[0], d[2]) > 2.5 * max(min(d[0], d[2]), 1e-6) else C.KHUAT
        elif n >= 6:
            p.cls = C.HAI_CHAM
        else:
            continue
        S.n_dash_attr += 1


def build_model_elements(S):
    S.model_arcs = []
    for cls in (C.THAY, C.MANH):
        polys = [p.pts for p in S.prims if p.cls == cls and p.ptype == "s"]
        for P, closed in chain_polylines(polys, tol=max(0.02, 0.6 * S.q)):
            if len(P) < 4:
                continue
            for e in segment_polyline(P, S.tol, closed):
                if e[0] in ("arc", "circle"):
                    S.model_arcs.append(tuple(e) + (cls,))
    S.arc_grid = C.Grid(S.model_arcs, lambda e: (e[1][0] - e[2], e[1][1] - e[2], e[1][0] + e[2], e[1][1] + e[2]),
                        8.0) if S.model_arcs else None


def fix_center_runs(S):
    cs = [(e[1], e[2]) for e in S.model_arcs if e[0] in ("circle", "arc")]
    cs += [(r["c"], r["r"]) for r in S.runs if r["kind"] != "line"]
    if not cs:
        return
    g = C.Grid(cs, lambda c: (c[0][0] - 0.5, c[0][1] - 0.5, c[0][0] + 0.5, c[0][1] + 0.5), 8.0)
    for run in S.runs:
        if run["kind"] != "line" or run["cls"] != C.KHUAT:
            continue
        w = run["w"]
        nrm = np.array([-w[1], w[0]])
        a = nrm * run["rho"] + w * run["t0"]
        b = nrm * run["rho"] + w * run["t1"]
        L = run["t1"] - run["t0"]
        for (c, r) in g.query(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])):
            v = np.array(c) - a
            if abs(float(np.dot(v, nrm))) < 0.25 and 0 < float(np.dot(v, w)) < L and L < 3 * r + 16:
                run["cls"] = C.TAM
                for p in run["prims"]:
                    p.cls = C.TAM
                break


def _view_of(S, rec):
    t = rec["t"]
    m = rec.get("match")
    pts = [m["p1"], m["p2"]] if m else [t.center]
    best, bd = None, 1e9
    for v in S.views:
        b = v["bbox"]
        for pt in pts:
            dx = max(0, b[0] - pt[0], pt[0] - b[2])
            dy = max(0, b[1] - pt[1], pt[1] - b[3])
            d = math.hypot(dx, dy)
            if d < bd:
                best, bd = v, d
    if best is not None and bd < 25:
        return best
    return None


def _snap_scale(r):
    best = min(STD_SCALES, key=lambda s: abs(math.log(r / s)))
    return best, abs(r / best - 1)


def _build_dims(S, recs, k_tb):
    """Tỷ lệ từng hình chiếu (nhãn > khung tên, kiểm bằng kích thước đo được) và kết quả ghép kích thước."""
    for v in S.views:
        k_decl = v.get("ty_le_nhan") or k_tb
        v["k_khai"] = k_decl
        v["nguon_ty_le"] = "nhan_hinh_chieu" if v.get("ty_le_nhan") else ("khung_ten" if k_tb else None)
        ratios = []
        for rec in recs:
            m = rec.get("match")
            if not m or rec.get("view") is not v or m["kieu"] == "goc":
                continue
            if m["do_ve"] >= 3.0:
                ratios.append(rec["pd"]["gia_tri"] / m["do_ve"])
        v["_ratios"] = ratios
    page_r = [r for v in S.views if not v.get("ty_le_nhan") for r in v["_ratios"]]
    for v in S.views:
        k_decl = v["k_khai"]
        rs = v["_ratios"] if len(v["_ratios"]) >= 2 or v.get("ty_le_nhan") else []
        if not rs and not v.get("ty_le_nhan") and page_r:
            rs = page_r
        k_use, src = k_decl, v["nguon_ty_le"]
        v["ty_le_do"] = None
        if rs:
            med = float(np.median(rs))
            agree = [r for r in rs if abs(r / med - 1) < 0.02]
            v["ty_le_do"] = med
            if len(agree) >= 2 and len(agree) >= 0.5 * len(rs):
                if k_decl is None or abs(med / k_decl - 1) > 0.015:
                    snap, err = _snap_scale(med)
                    if err < 0.015:
                        k_use, src = snap, "suy_tu_kich_thuoc(ty_le_chuan)"
                    else:
                        k_use, src = med, "suy_tu_kich_thuoc(khong_chuan)"
                    S.flags.append("ty_le_%s_khac_khai_bao(%s->%s)" % (v["id"], scale_str(k_decl), scale_str(k_use)))
        if k_use is None:
            k_use, src = 1.0, "mac_dinh_1:1"
            S.flags.append("thieu_ty_le_%s" % v["id"])
        v["k"] = k_use
        v["nguon_ty_le_dung"] = src
        b = v["bbox"]
        v["goc"] = (b[0], b[3])
    qb = S.q
    for rec in recs:
        t, pd, m, v = rec["t"], rec["pd"], rec.get("match"), rec.get("view")
        d = {"id": "D%d" % (len(S.dims_out) + 1), "chu": rec["chu"], "loai": pd["loai"], "gia_tri": pd["gia_tri"],
             "tien_to": pd.get("tien_to") or "", "dung_sai": pd.get("dung_sai"), "so_luong": pd.get("so_luong"),
             "buoc_ren": pd.get("buoc_ren"), "view_id": v["id"] if v else None,
             "vi_tri_chu_mm": _pt(t.center, 2), "bbox_chu_mm": [round(float(x), 2) for x in t.bbox],
             "huong_chu": _pt(t.d, 3), "ghep_duoc": bool(m)}
        if m:
            k = v["k"] if v else (S.k_tb or 1.0)
            d["kieu_ghep"] = m["kieu"]
            d["diem_tin_cay"] = round(m["diem"], 3)
            d["p1_to_mm"] = _pt(m["p1"])
            d["p2_to_mm"] = _pt(m["p2"])
            if m["kieu"] == "goc":
                d["do_duoc"] = round(m["do_ve"], 3)
                d["sai_so"] = round(m["do_ve"] - pd["gia_tri"], 3)
                d["don_vi_sai_so"] = "do"
            else:
                meas = m["do_ve"] * k
                d["do_tren_giay_mm"] = round(m["do_ve"], 4)
                d["he_so_ty_le"] = k
                d["do_duoc"] = round(meas, 3)
                d["sai_so"] = round(meas - pd["gia_tri"], 3)
                d["don_vi_sai_so"] = "mm"
                d["gioi_han_luong_tu_mm"] = round(qb * k * (2 if m["kieu"].startswith("duong_dan_cung") or
                                                         m["kieu"] == "nua" else 1), 3)
                rel = abs(d["sai_so"]) / max(pd["gia_tri"], 1e-6)
                d["khop"] = bool(abs(d["sai_so"]) <= max(d["gioi_han_luong_tu_mm"] * 1.5, 0.05) or rel < 0.005)
                d["lech_lon"] = bool(rel > 0.03 and abs(d["sai_so"]) > 3 * d["gioi_han_luong_tu_mm"])
        S.dims_out.append(d)
        rec["out"] = d


def _notes(S):
    notes = []
    for t in S.texts:
        if t.cls in ("khung_ten", "bang_ke", "ngoai_khung", "kich_thuoc", "dung_sai", "bong", "nhan_hinh_chieu",
                     "nhan_ty_le", "chu_mat_cat"):
            continue
        txt = t.text.strip()
        if not txt:
            continue
        low = txt.lower()
        kind = "khac"
        if t.cls == "nham" or re.match(r"^R[az]\s*\d", txt):
            kind = "nham"
        elif t.cls == "dung_sai_hinh_hoc":
            kind = "dung_sai_hinh_hoc"
        elif t.cls == "han" or re.search(r"\bh[àa]n\b", low):
            kind = "han"
        elif re.search(r"(^|[\s(x×])M\d", txt) or "ren" in low.split():
            kind = "ren"
        elif re.search(r"v[áa]t|x\s*45", low):
            kind = "vat_mep"
        elif len(txt) >= 12 and re.search(r"[A-Za-zÀ-ỹ]{3,}", txt):
            kind = "yeu_cau_ky_thuat"
        elif re.match(r"^\d+([.,]\d+)?$", txt):
            kind = "so_khong_ghep"
        n = {"chu": txt, "loai": kind, "vi_tri_mm": _pt(t.center, 2)}
        if t.info.get("leader_to"):
            n["chi_toi_mm"] = [_pt(p, 2) for p in t.info["leader_to"]]
        notes.append(n)
    return notes


def _assemble(S, recs, proj, notes, qfrac, trang_loai):
    n_dim_text = len(recs)
    n_glyph = sum(1 for p in S.prims if p.cls == C.CHU_NET)
    views_out = []
    for v in S.views:
        views_out.append({
            "id": v["id"], "nhan": v["nhan"], "loai": v["loai"],
            "bbox_to_mm": [round(x, 2) for x in v["bbox"]],
            "ty_le": scale_str(v["k"]), "he_so_ty_le": round(v["k"], 6), "nguon_ty_le": v["nguon_ty_le_dung"],
            "ty_le_khai_bao": scale_str(v["k_khai"]) if v["k_khai"] else None,
            "ty_le_do_tu_kich_thuoc": round(v["ty_le_do"], 4) if v.get("ty_le_do") else None,
            "huong_nhin": v.get("huong_nhin"), "so_net": len(v["prims"]),
            "la_mat_cat": sum(1 for p in v["prims"] if p.cls == C.GACH) >= 6})
    m_dims = [d for d in S.dims_out if d.get("ghep_duoc") and d.get("don_vi_sai_so") == "mm"]
    errs = [abs(d["sai_so"]) for d in m_dims]
    cls_count = {}
    for p in S.prims:
        cls_count[p.cls] = cls_count.get(p.cls, 0) + 1
    stats = {
        "so_hinh_chieu": len(views_out), "so_chu_kich_thuoc": n_dim_text,
        "so_ghep_duoc": sum(1 for d in S.dims_out if d.get("ghep_duoc")),
        "so_ghep_duoc_mm": len(m_dims),
        "sai_so_trung_vi_mm": round(float(np.median(errs)), 4) if errs else None,
        "sai_so_max_mm": round(float(max(errs)), 4) if errs else None,
        "so_lech_lon": sum(1 for d in m_dims if d.get("lech_lon")),
        "buoc_luong_tu_toa_do_mm": round(S.q, 4), "ti_le_diem_tren_luoi": round(qfrac, 3),
        "do_day_net_pt": {"day": S.thick_w, "manh": S.thin_w},
        "so_net": len(S.prims), "so_net_theo_loai": cls_count, "so_chu": len(S.texts),
        "so_glyph_chu_thanh_net": n_glyph, "so_net_dut_theo_thuoc_tinh_pdf": S.n_dash_attr,
        "khung_ban_ve_tim_thay": S.frame_found, "khung_ten_tim_thay": S.tb_found, "co": S.flags,
    }
    return {
        "phien_ban": VERSION, "pdf": S.pdf_path, "page": S.page_no,
        "kho_giay_mm": [round(S.W, 1), round(S.H, 1)], "rotation": S.rot, "trang_loai": trang_loai or None,
        "he_toa_do_to": "mm, gốc góc trên-trái trang hiển thị (đã xoay), trục y xuống",
        "khung_ban_ve_mm": [round(x, 2) for x in S.frame], "khung_ten_mm": [round(x, 2) for x in S.tb],
        "bang_ke_tren_ban_ve_mm": [round(x, 2) for x in S.table] if S.table else None,
        "chu_doc_duoc": n_dim_text > 0 or len([t for t in S.texts if t.cls not in ("ngoai_khung",)]) > 0,
        "chu_thanh_net": n_dim_text <= 2 and n_glyph > 20,
        "phuong_phap_chieu": proj, "views": views_out, "dimensions": S.dims_out, "notes": notes,
        "title_block": {k: v for k, v in S.title.items()},
        "balloons": [{k: v for k, v in b.items() if not k.startswith("_")} for b in S.balloons],
        "vet_mat_cat": S.section_letters, "stats": stats,
    }


def analyze_page(pdf_path, page, meta=None):
    """Phân tích trang; trả (Sheet, result). Gọi Sheet.close() khi xong."""
    return run(pdf_path, page, meta)
