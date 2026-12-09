# -*- coding: utf-8 -*-
"""W3 – rà soát bản vẽ (ezdxf doc) theo TCVN: đơn vị, layer, thuộc tính đối tượng, chữ (font, TCVN3, chiều cao),
kích thước (dấu phẩy, mũi tên, ghi đè), khung + khung tên (C01), lỗi vẽ (chữ rỗng, nét dài 0, nét trùng), mục
dọn được, và các mục C10 tự kiểm được. Trả (Report, findings) – findings dùng cho tcvn_fix (theo handle)."""
import math
import re
import unicodedata
from collections import Counter, defaultdict

from . import config, khung, tcvn3
from .report import Report

STD_SCALES = [1 / 10, 1 / 5, 1 / 4, 1 / 2.5, 1 / 2, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 7.5, 8.0, 10.0, 12.5,
              15.0, 20.0, 25.0, 30.0, 40.0, 50.0, 75.0, 100.0]
GEOM = {"LINE", "ARC", "CIRCLE", "LWPOLYLINE", "POLYLINE", "SPLINE", "ELLIPSE"}
TEXTS = {"TEXT", "MTEXT", "ATTRIB", "ATTDEF"}


def cfg():
    return config.load_data("w3_tcvn.json")


def _norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower()).replace("đ", "d")
    return re.sub(r"[\s\-_.]", "", "".join(c for c in s if not unicodedata.combining(c)))


def _spaces(doc):
    """(tên không gian, layout/block) cho model, paper và block định nghĩa (bỏ block kích thước ẩn danh *D)."""
    out = [("model", doc.modelspace())]
    for lay in doc.layouts:
        if lay.name != "Model":
            out.append(("layout:" + lay.name, lay))
    for b in doc.blocks:
        n = b.name
        if b.is_any_layout or n.upper().startswith("*D") or n.upper().startswith("*X"):
            continue
        out.append(("block:" + n, b))
    return out


def _plain(e):
    t = e.dxftype()
    if t == "MTEXT":
        try:
            return e.plain_text()
        except Exception:
            return e.text
    return e.dxf.get("text", "")


def _text_height(e):
    return float(e.dxf.get("char_height" if e.dxftype() == "MTEXT" else "height", 0) or 0)


# ---------------------------------------------------------------- khung

def _rect(pts):
    """bbox nếu 4–5 điểm tạo hình chữ nhật song song trục, không thì None."""
    p = [tuple(map(float, q[:2])) for q in pts]
    if len(p) == 5 and math.dist(p[0], p[-1]) < 1e-6:
        p = p[:-1]
    if len(p) != 4:
        return None
    xs, ys = sorted({round(x, 3) for x, _ in p}), sorted({round(y, 3) for _, y in p})
    if len(xs) != 2 or len(ys) != 2:
        return None
    return (xs[0], ys[0], xs[1], ys[1])


def _line_rects(msp, min_len=80.0, tol=0.05):
    """Hình chữ nhật ghép từ 4 LINE rời song song trục (khung vẽ bằng đoạn thẳng, vd bản dựng từ PDF)."""
    H, V = [], []
    for e in msp.query("LINE"):
        (x1, y1), (x2, y2) = (e.dxf.start[0], e.dxf.start[1]), (e.dxf.end[0], e.dxf.end[1])
        if abs(y1 - y2) < tol and abs(x2 - x1) >= min_len:
            H.append((y1, min(x1, x2), max(x1, x2)))
        elif abs(x1 - x2) < tol and abs(y2 - y1) >= min_len:
            V.append((x1, min(y1, y2), max(y1, y2)))
    H = sorted(H, key=lambda l: l[1] - l[2])[:400]       # giữ 400 đoạn dài nhất mỗi hướng
    V = sorted(V, key=lambda l: l[1] - l[2])[:400]
    out = []

    def has_v(x, y0, y1):
        return any(abs(v[0] - x) < tol and v[1] <= y0 + tol and v[2] >= y1 - tol for v in V)

    for i, a in enumerate(H):
        for b in H[i + 1:]:
            if abs(a[0] - b[0]) < min_len or abs(a[1] - b[1]) > tol or abs(a[2] - b[2]) > tol:
                continue
            y0, y1 = sorted((a[0], b[0]))
            if has_v(a[1], y0, y1) and has_v(a[2], y0, y1):
                out.append((a[1], y0, a[2], y1))
    return out


def find_frames(doc):
    """Khung tìm thấy trong model: block STV_KHUNG_A*, hoặc hình chữ nhật (polyline, cả trong block) có kích thước
    khổ A × k chuẩn. Trả [{kho, huong, k, giay, khung, le, nguon}]."""
    papers = khung.data()["kho_giay"]
    rects = []
    msp = doc.modelspace()
    for e in msp:
        t = e.dxftype()
        if t == "INSERT":
            nm = e.dxf.name.upper()
            if nm.startswith("STV_KHUNG_A") and nm[-2:] in papers:
                k = float(e.dxf.xscale)
                W, H = papers[nm[-2:]]["rong"], papers[nm[-2:]]["cao"]
                x, y = e.dxf.insert[0], e.dxf.insert[1]
                rects.append(((x - W * k, y, x, y + H * k), "block " + e.dxf.name))
                continue
            try:
                for v in e.virtual_entities():
                    if v.dxftype() == "LWPOLYLINE" and v.closed:
                        r = _rect(list(v.get_points("xy")))
                        if r:
                            rects.append((r, "block " + e.dxf.name))
            except Exception:
                pass
        elif t == "LWPOLYLINE":
            r = _rect(list(e.get_points("xy")))
            if r:
                rects.append((r, "polyline"))
    rects += [(r, "line") for r in _line_rects(msp)]
    frames = []
    le = papers["le"]
    for r, src in list(rects):
        cand = []
        w, h = r[2] - r[0], r[3] - r[1]
        for kho in ("A0", "A1", "A2", "A3", "A4"):
            d = papers[kho]
            for k in STD_SCALES:
                tol_w, tol_h = 0.002 * d["rong"] * k + 1.5 * k, 0.002 * d["cao"] * k + 1.5 * k
                if abs(w - d["rong"] * k) <= tol_w and abs(h - d["cao"] * k) <= tol_h:
                    err = abs(w / (d["rong"] * k) - 1) + abs(h / (d["cao"] * k) - 1)
                    cand.append((err, {"kho": kho, "huong": "ngang" if w > h else "dung", "k": k, "giay": r,
                                       "nguon": src}))
                elif abs(w - (d["rong"] - le["trai"] - le["phai"]) * k) <= tol_w and \
                        abs(h - (d["cao"] - le["tren"] - le["duoi"]) * k) <= tol_h:
                    # chỉ có khung trong (lề 20/5) – suy ra tờ giấy
                    g = (r[0] - le["trai"] * k, r[1] - le["duoi"] * k, r[2] + le["phai"] * k, r[3] + le["tren"] * k)
                    err = abs(w / ((d["rong"] - le["trai"] - le["phai"]) * k) - 1) + \
                        abs(h / ((d["cao"] - le["tren"] - le["duoi"]) * k) - 1)
                    cand.append((err + 1e-6, {"kho": kho, "huong": "ngang" if w > h else "dung", "k": k, "giay": g,
                                              "nguon": src + " (khung trong)"}))
        if cand:
            frames.append(min(cand, key=lambda c: c[0])[1])      # khổ khớp nhất (A3 ×1, không phải A1 ×0,5)
    # bỏ trùng; khung trong (lề) = hình chữ nhật nằm trong giấy, lệch 20/5
    out = []
    for f in frames:
        if any(abs(f["giay"][0] - g["giay"][0]) < 1e-3 and abs(f["giay"][1] - g["giay"][1]) < 1e-3 for g in out):
            continue
        k = f["k"]
        inner, best = None, None
        std = papers["le"]
        for r, _ in rects:
            if r[0] > f["giay"][0] and r[2] < f["giay"][2] and r[1] > f["giay"][1] and r[3] < f["giay"][3]:
                le = {"trai": round((r[0] - f["giay"][0]) / k, 2), "phai": round((f["giay"][2] - r[2]) / k, 2),
                      "duoi": round((r[1] - f["giay"][1]) / k, 2), "tren": round((f["giay"][3] - r[3]) / k, 2)}
                dev = max(abs(le[s2] - std[s2]) for s2 in ("trai", "phai", "duoi", "tren"))
                if max(le.values()) < 30 and (best is None or dev < best):      # gần lề 20/5 nhất
                    inner, best, f["le"] = r, dev, le
        f["khung"] = inner
        out.append(f)
    return out


def _on_rect(e, rects, tol):
    """Đối tượng là chính nét khung: polyline kín trùng một hình chữ nhật khung, hoặc LINE nằm trên cạnh của nó."""
    t = e.dxftype()
    if t == "LWPOLYLINE":
        r = _rect(list(e.get_points("xy")))
        return bool(r) and any(all(abs(a - b) <= tol for a, b in zip(r, q)) for q in rects)
    if t == "LINE":
        (x1, y1), (x2, y2) = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        for x0, y0, xa, ya in rects:
            for ex, ey, fx, fy in ((x0, y0, xa, y0), (x0, ya, xa, ya), (x0, y0, x0, ya), (xa, y0, xa, ya)):
                if ex == fx and abs(x1 - ex) <= tol and abs(x2 - ex) <= tol and                         min(y1, y2) >= ey - tol and max(y1, y2) <= fy + tol:
                    return True
                if ey == fy and abs(y1 - ey) <= tol and abs(y2 - ey) <= tol and                         min(x1, x2) >= ex - tol and max(x1, x2) <= fx + tol:
                    return True
    return False


def frame_fit(doc, tol=0.5, all_frames=False):
    """Đối tượng model nằm ngoài khung trong (lề 20/5 × k) và đối tượng chồng lên khung tên.
    Mặc định chỉ xét khung là block STV_KHUNG_A* (khung tên STV tách được). all_frames=True (W3, bản vẽ cũ): xét
    cả khung polyline, 4 LINE rời, block thường – nét khung và block chứa khung bị loại khỏi phép kiểm; khung
    trong lấy theo khung trong vẽ được, không có thì theo lề chuẩn; không xét chồng khung tên (không tách được).
    Không có khung → None. Trả {khung: [...], ngoai: [...], de_khung_ten: [...]}."""
    from ezdxf import bbox
    frames = [f for f in find_frames(doc)
              if all_frames or f["nguon"].upper().startswith("BLOCK STV_KHUNG_A")]
    if not frames:
        return None
    names = khung.data()["ten_block"]
    frame_names = {n.upper() for n in names["khung"].values()}
    title_names = {n.upper() for n in names["khung_ten"].values()}
    frame_names |= {f["nguon"].split(" (")[0][6:].upper() for f in frames if f["nguon"].startswith("block ")}
    le = khung.data()["kho_giay"]["le"]
    inner, border = [], []
    for f in frames:
        g, k = f["giay"], f["k"]
        r = f.get("khung") or (g[0] + le["trai"] * k, g[1] + le["duoi"] * k, g[2] - le["phai"] * k,
                               g[3] - le["tren"] * k)
        inner.append((r, k))
        border += [tuple(g), tuple(r)]
    tol_line = max(tol, 0.5) * max(f["k"] for f in frames)
    titles, others = [], []
    for e in doc.modelspace():
        nm = e.dxf.name.upper() if e.dxftype() == "INSERT" else ""
        if nm in frame_names or (all_frames and _on_rect(e, border, tol_line)):
            continue
        try:
            b = bbox.extents([e], fast=True)
        except Exception:
            continue
        if not b.has_data:
            continue
        box = (b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y)
        (titles if nm in title_names else others).append((e, box))
    out, over = [], []
    for e, (a, b2, c, d) in others:
        item = {"loai": e.dxftype(), "handle": e.dxf.handle, "bao": [round(v, 3) for v in (a, b2, c, d)]}
        if not any(a >= x0 - tol * k and b2 >= y0 - tol * k and c <= x1 + tol * k and d <= y1 + tol * k
                   for (x0, y0, x1, y1), k in inner):
            out.append(item)
        elif any(a < x1 - tol and c > x0 + tol and b2 < y1 - tol and d > y0 + tol for _, (x0, y0, x1, y1) in titles):
            over.append(item)
    return {"khung": [{"kho": f["kho"], "k": f["k"], "khung_trong": [round(v, 4) for v in r]}
                      for f, (r, _) in zip(frames, inner)], "ngoai": out, "de_khung_ten": over}


def check_frame_fit(doc, rep, all_frames=False, level="loi"):
    """Ghi hai mục kiểm trong_khung (mặc định lỗi) và de_khung_ten (cảnh báo) vào rep; không có khung thì bỏ qua.
    W3 gọi với all_frames=True, level="canh_bao": bản vẽ cũ có thể ghi chú ngoài lề có chủ ý."""
    fit = frame_fit(doc, all_frames=all_frames)
    if fit is None:
        return None
    no, ov = fit["ngoai"], fit["de_khung_ten"]
    desc = ", ".join(f"{f['kho']} k={f['k']:g} khung trong {f['khung_trong']}" for f in fit["khung"])
    rep.check("trong_khung", not no, f"{len(no)} đối tượng ra ngoài khung trong ({desc}): {no[:5]}. Đổi tỷ lệ "
              "(metadata.drawing_scale) hoặc dùng khổ giấy lớn hơn.", level)
    rep.check("de_khung_ten", not ov, f"{len(ov)} đối tượng chồng lên khung tên: {ov[:5]}", "canh_bao")
    return fit


def find_title_blocks(doc, frames):
    """Khung tên có thuộc tính ở góc dưới-phải mỗi khung: {tag: giá trị}. Không có thuộc tính → None."""
    res = []
    refs = [e for e in doc.modelspace().query("INSERT") if e.attribs]
    le = khung.data()["kho_giay"]["le"]
    for f in frames:
        box = f["khung"] or f["giay"]
        corners = [(box[2], box[1])]
        if f["khung"] is None:      # khung là block (không tách được khung trong): góc khung trong theo lề chuẩn
            g, k = f["giay"], f["k"]
            corners.append((g[2] - le["phai"] * k, g[1] + le["duoi"] * k))
        best = None
        for r in refs:
            x, y = r.dxf.insert[0], r.dxf.insert[1]
            if any(abs(x - cx) < 3 * f["k"] and abs(y - cy) < 3 * f["k"] for cx, cy in corners):
                best = r
        res.append({a.dxf.tag: a.dxf.text for a in best.attribs} if best is not None else None)
    return res


# ---------------------------------------------------------------- gợi ý layer

def suggest_layer(name, types, lt, lw):
    """(layer TCVN, căn cứ, suy_doan?) cho một layer cũ."""
    c = cfg()
    n = _norm(name)
    tcvn = {l.lower(): l for l in config.tcvn_cad()["layers"] if not l.startswith("_")}
    if name.lower() in tcvn:
        return tcvn[name.lower()], "đã là layer TCVN", False
    for r in c["theo_ten"]:
        if re.search(r["mau"], n):
            return r["layer"], f"tên khớp '{r['mau']}'", False
    total = sum(types.values()) or 1
    for lay, kinds in c["theo_noi_dung"].items():
        if kinds != "_ghi_chu" and isinstance(kinds, list) and sum(types[k] for k in kinds) >= 0.6 * total:
            return lay, f"≥ 60 % đối tượng là {'/'.join(kinds)}", False
    for r in c["theo_kieu_net"]:
        if lt and re.search(r["mau"], lt.upper()):
            return r["layer"], f"kiểu nét {lt}", False
    if lw is not None and lw >= 0:
        return ("Net dam" if lw / 100 >= c["net_dam_tu_mm"] else "Net manh"), f"bề rộng nét {lw / 100:.2f} mm", True
    geom = sum(types[k] for k in GEOM)
    return ("Net dam" if geom >= 0.5 * total else "Chu"), "bề rộng mặc định – theo loại đối tượng", True


# ---------------------------------------------------------------- rà soát

def audit(doc, name="ban_ve", group=None):
    c = cfg()
    tc = config.tcvn_cad()
    rep = Report("stv.tcvn_audit", None, [])
    f = {"layer_map": {}, "empty_text": [], "zero_len": [], "dup_line": [], "tcvn3_text": [], "override": [],
         "style_text": []}
    hdr = doc.header
    units = hdr.get("$INSUNITS", 0)
    rep.check("don_vi", units == 4 and hdr.get("$MEASUREMENT", 0) == 1,
              f"INSUNITS = {units} (cần 4 = mm), MEASUREMENT = {hdr.get('$MEASUREMENT')} (cần 1 = mét)", "canh_bao")

    frames = find_frames(doc)
    k = Counter(round(fr["k"], 6) for fr in frames).most_common(1)[0][0] if frames else 1.0
    paper = frames[0]["kho"] if frames else None
    grp = config.line_group(paper, group)

    # thống kê đối tượng
    per_layer, types_layer = Counter(), defaultdict(Counter)
    on_layer0 = 0
    overrides, overrides_blk = Counter(), Counter()
    styles_used, dimstyles_used, blocks_used = Counter(), Counter(), Counter()
    small_text, line_keys = [], defaultdict(list)
    n_ent = 0
    for sp_name, sp in _spaces(doc):
        for e in sp:
            n_ent += 1
            t = e.dxftype()
            lay = e.dxf.get("layer", "0")
            per_layer[lay] += 1
            if lay == "0" and (sp_name == "model" or sp_name.startswith("layout")):
                on_layer0 += 1
            types_layer[lay][t] += 1
            if _has_override(e):
                if sp_name == "model" or sp_name.startswith("layout"):
                    overrides[t] += 1
                    f["override"].append(e.dxf.handle)
                else:
                    overrides_blk[t] += 1
            if t == "INSERT":
                blocks_used[e.dxf.name] += 1
                for a in e.attribs:
                    styles_used[a.dxf.get("style", "Standard")] += 1
            if t in TEXTS or t == "MTEXT":
                st = e.dxf.get("style", "Standard")
                styles_used[st] += 1
                txt = _plain(e)
                if not txt.strip() and t in ("TEXT", "MTEXT"):
                    f["empty_text"].append(e.dxf.handle)
                    continue
                font = _style_font(doc, st)
                mtext_vn = t == "MTEXT" and re.search(r"\\f\.?vn", e.text, re.I)
                if tcvn3.is_tcvn3_font(font) or (not font.lower().endswith(".ttf") and tcvn3.looks_tcvn3(txt)) \
                        or mtext_vn:
                    f["tcvn3_text"].append(e.dxf.handle)
                h = _text_height(e) / k if k else _text_height(e)
                if t in ("TEXT", "MTEXT") and 0 < h < c["chu_toi_thieu_mm"] * 0.95:     # sai số đo 5 %
                    small_text.append(round(h, 2))
                if st != tc["text_style"]["ten"] and t in ("TEXT", "MTEXT"):
                    f["style_text"].append(e.dxf.handle)
            elif t == "DIMENSION":
                dimstyles_used[e.dxf.get("dimstyle", "Standard")] += 1
            elif t == "LINE":
                a, b = e.dxf.start, e.dxf.end
                if math.dist((a[0], a[1]), (b[0], b[1])) < 1e-9:
                    f["zero_len"].append(e.dxf.handle)
                elif sp_name == "model" or sp_name.startswith("layout"):
                    key = (lay,) + tuple(sorted([(round(a[0], 4), round(a[1], 4)), (round(b[0], 4), round(b[1], 4))]))
                    line_keys[key].append(e.dxf.handle)
            elif t in ("ARC", "CIRCLE") and e.dxf.radius < 1e-9:
                f["zero_len"].append(e.dxf.handle)
    for hs in line_keys.values():
        f["dup_line"].extend(hs[1:])

    # layer
    tcvn_layers = tc["layers"]
    tcvn_lower = {l.lower() for l in tcvn_layers}
    keep = {x.lower() for x in c["giu_nguyen"]}
    rows = []
    for lay in sorted(per_layer, key=lambda x: -per_layer[x]):
        L = doc.layers.get(lay) if lay in doc.layers else None
        lt = L.dxf.get("linetype", "Continuous") if L is not None else ""
        lw = L.dxf.get("lineweight", -3) if L is not None else -3
        row = {"layer": lay, "so_doi_tuong": per_layer[lay], "linetype": lt, "lineweight": lw,
               "loai_chinh": types_layer[lay].most_common(2)}
        if lay.lower() not in keep and lay.lower() not in tcvn_lower:
            tgt, why, guess = suggest_layer(lay, types_layer[lay], lt, lw)
            row.update(goi_y=tgt, can_cu=why, suy_doan=guess)
            f["layer_map"][lay] = {"layer": tgt, "can_cu": why, "suy_doan": guess}
        rows.append(row)
    nonstd = [r for r in rows if "goi_y" in r]
    rep.check("layer_tcvn", not nonstd, f"{len(nonstd)} layer có đối tượng không thuộc bảng TCVN (gợi ý ánh xạ trong "
              "metrics.layer)", "canh_bao")
    guesses = [r["layer"] for r in nonstd if r["suy_doan"]]
    if guesses:
        rep.check("layer_suy_doan", False, f"{len(guesses)} layer chỉ gợi ý được theo bề rộng nét/loại đối tượng: "
                  + ", ".join(guesses[:12]), "can_duyet")
    vals = {"dam": tc["nhom_net"][grp]["lineweight_dam"], "manh": tc["nhom_net"][grp]["lineweight_manh"]}
    bad_props = []
    for lay, d in tcvn_layers.items():
        if lay.startswith("_") or lay not in doc.layers:
            continue
        L = doc.layers.get(lay)
        if L.dxf.get("lineweight") != vals[d["net"]] or L.dxf.get("linetype", "").upper() != d["linetype"].upper():
            bad_props.append(lay)
    rep.check("layer_thuoc_tinh", not bad_props, f"layer TCVN sai bề rộng/kiểu nét (nhóm {grp}): {bad_props}",
              "canh_bao")
    rep.check("layer_0", on_layer0 == 0, f"{on_layer0} đối tượng ở model/layout nằm trên layer 0", "canh_bao")
    rep.check("doi_tuong_bylayer", not overrides, f"thuộc tính gán riêng (không ByLayer) ở model/layout: "
              f"{dict(overrides)}", "canh_bao")
    if overrides_blk:
        rep.check("block_bylayer", False, f"trong định nghĩa block có thuộc tính gán riêng (không sửa tự động): "
                  f"{dict(overrides_blk)}", "thong_tin")

    # chữ
    font_rows = {s.dxf.name: _style_font(doc, s.dxf.name) for s in doc.styles}
    shx_bad = [s for s in styles_used if _is_non_unicode_shx(font_rows.get(s, ""))]
    rep.check("chu_font", not shx_bad, f"kiểu chữ dùng font SHX không Unicode: {shx_bad}", "canh_bao")
    if tc["text_style"].get("nghieng"):
        upright = [s for s in styles_used if s in doc.styles and not style_italic(doc.styles.get(s))]
        rep.check("chu_nghieng", not upright, f"kiểu chữ đứng (cấu hình yêu cầu chữ nghiêng): {upright}", "canh_bao")
    rep.check("chu_tcvn3", not f["tcvn3_text"], f"{len(f['tcvn3_text'])} chữ mã TCVN3 (cần chuyển Unicode)",
              "canh_bao")
    rep.check("chu_rong", not f["empty_text"], f"{len(f['empty_text'])} chữ rỗng", "canh_bao")
    rep.check("chu_co_nho", not small_text, f"{len(small_text)} chữ cao < {c['chu_toi_thieu_mm']} mm trên giấy "
              f"(tỷ lệ 1:{k:g}); nhỏ nhất {min(small_text) if small_text else '-'}", "canh_bao")

    # kích thước
    dsep_bad, arrow_bad, tad_bad = [], [], []
    for ds in dimstyles_used:
        if ds not in doc.dimstyles:
            continue
        d = doc.dimstyles.get(ds)
        if chr(int(d.dxf.get("dimdsep", 46))) != ",":
            dsep_bad.append(ds)
        if d.dxf.get("dimblk", "") != tc["dim_style"]["mui_ten_block"] and \
                d.dxf.get("dimblk1", "") != tc["dim_style"]["mui_ten_block"]:
            arrow_bad.append(ds)
        if int(d.dxf.get("dimtad", 0)) != 1:
            tad_bad.append(ds)
    ovr, ovr_no_ul = 0, 0
    for e in doc.modelspace().query("DIMENSION"):
        txt = e.dxf.get("text", "")
        if txt and "<>" not in txt and txt.strip() not in (" ",):
            ovr += 1
            if not re.search(r"\\L|%%u", txt, re.I):
                ovr_no_ul += 1
    rep.check("kt_dau_phay", not dsep_bad, f"dimstyle dùng dấu thập phân khác ',': {dsep_bad}", "canh_bao")
    rep.check("kt_mui_ten", not arrow_bad, f"dimstyle không dùng mũi tên 30° {tc['dim_style']['mui_ten_block']}: "
              f"{arrow_bad}", "canh_bao")
    rep.check("kt_chu_tren", not tad_bad, f"dimstyle chữ số không đặt trên đường kích thước (DIMTAD≠1): {tad_bad}",
              "canh_bao")
    rep.check("kt_ghi_de", ovr_no_ul == 0, f"{ovr_no_ul}/{ovr} kích thước ghi đè chữ không gạch dưới (C10 C6)",
              "can_duyet")

    # lỗi vẽ
    rep.check("net_dai_0", not f["zero_len"], f"{len(f['zero_len'])} nét/cung dài 0", "canh_bao")
    rep.check("net_trung", not f["dup_line"], f"{len(f['dup_line'])} đoạn thẳng trùng hoàn toàn", "canh_bao")

    # khung
    tbs = find_title_blocks(doc, frames)
    rep.check("khung", bool(frames), f"{len(frames)} khung khổ A (k = {k:g})" if frames else
              "không tìm thấy khung khổ A0–A4 (polyline/block)", "can_duyet")
    fit = check_frame_fit(doc, rep, all_frames=True, level="canh_bao") if frames else None

    # dọn được
    used_layers = set(per_layer) | {"0", "Defpoints"}
    unused_layers = [l.dxf.name for l in doc.layers if l.dxf.name not in used_layers
                     and l.dxf.name.lower() not in tcvn_lower]          # layer TCVN giữ lại dù chưa dùng
    used_styles = set(styles_used) | {doc.dimstyles.get(d).dxf.get("dimtxsty", "Standard") for d in dimstyles_used
                                      if d in doc.dimstyles}
    unused_styles = [s.dxf.name for s in doc.styles if s.dxf.name not in used_styles and s.dxf.name != "Standard"
                     and s.dxf.name]
    unused_blocks = [b.name for b in doc.blocks if not b.is_any_layout and not b.name.startswith(("*", "_"))
                     and b.name not in blocks_used]                     # "_…": block mũi tên của dimstyle
    unused_dims = [d.dxf.name for d in doc.dimstyles if d.dxf.name not in dimstyles_used
                   and d.dxf.name not in ("Standard",)]
    rep.check("don_dep", not (unused_layers or unused_styles or unused_blocks),
              f"dọn được: {len(unused_layers)} layer, {len(unused_styles)} kiểu chữ, {len(unused_dims)} dimstyle, "
              f"{len(unused_blocks)} block không dùng", "thong_tin")

    # C10
    c10 = _c10(frames, tbs, grp, small_text, f, dsep_bad, arrow_bad, tad_bad, ovr_no_ul, doc, tc)
    for item, (state, note) in c10.items():
        if state == "khong_dat":
            rep.check("c10:" + item, False, note, "can_duyet" if item in ("A2", "A3") else "canh_bao")
    rep.metrics.update({
        "ten": name, "so_doi_tuong": n_ent, "ty_le_k": k, "kho": paper, "nhom_net": grp,
        "khung": [{kk: v for kk, v in fr.items()} for fr in frames], "khung_ten": tbs,
        "ngoai_khung": fit["ngoai"][:50] if fit else [],
        "layer": rows, "kieu_chu": {s: font_rows.get(s) for s in styles_used},
        "dimstyle_dung": dict(dimstyles_used), "doi_tuong_theo_loai": dict(sum(types_layer.values(), Counter())),
        "don_duoc": {"layer": unused_layers, "kieu_chu": unused_styles, "dimstyle": unused_dims,
                     "block": len(unused_blocks)},
        "c10": {k2: {"ket_qua": v[0], "ghi_chu": v[1], "muc": c["c10_tu_kiem"][k2]} for k2, v in c10.items()},
        "c10_con_lai": "B, C1–C4, C7–C8, D1–D6, E, F, G, H, I: cần người kiểm (không suy được từ DWG)",
    })
    return rep, f


def _has_override(e):
    """Màu / kiểu nét / bề rộng nét gán riêng (không ByLayer, không ByBlock)."""
    return (e.dxf.get("color", 256) not in (256, 0)
            or str(e.dxf.get("linetype", "BYLAYER")).upper() not in ("BYLAYER", "BYBLOCK")
            or e.dxf.get("lineweight", -1) not in (-1, -2))


ITALIC_TTF = {"ariali", "arialbi", "timesi", "timesbi", "calibrii", "calibriz", "verdanai", "verdanaz", "segoeuii",
              "couri", "courbi", "tahomai"}


def style_italic(st):
    """Kiểu chữ nghiêng: dữ liệu font mở rộng có cờ nghiêng, file font nghiêng (ariali.ttf, …Italic), hoặc góc
    nghiêng ≠ 0."""
    try:
        if st.has_extended_font_data() and st.get_extended_font_data()[1]:
            return True
    except Exception:
        pass
    stem = (st.dxf.get("font", "") or "").lower().rsplit(".", 1)[0]
    if abs(float(st.dxf.get("oblique", 0) or 0)) > 1e-6:
        return True
    return stem in ITALIC_TTF or "italic" in stem or "oblique" in stem


def _style_font(doc, style):
    if style in doc.styles:
        s = doc.styles.get(style)
        return s.dxf.get("font", "") or ""
    return ""


def _is_non_unicode_shx(font):
    f = font.lower()
    if not f or f.endswith(".ttf") or f.endswith(".otf"):
        return False
    stem = f.rsplit(".", 1)[0]
    return any(stem.startswith(x) for x in cfg()["chu_shx_khong_unicode"]) or tcvn3.is_tcvn3_font(font)


def _c10(frames, tbs, grp, small_text, f, dsep_bad, arrow_bad, tad_bad, ovr_no_ul, doc, tc):
    out = {}
    if frames:
        bad = [fr["kho"] for fr in frames if (fr["kho"] == "A4") != (fr["huong"] == "dung")]
        out["A1"] = ("khong_dat", f"khổ đặt sai hướng: {bad}") if bad else ("dat", ", ".join(
            f"{fr['kho']} {fr['huong']}" for fr in frames))
        le_bad = [fr["kho"] for fr in frames if not fr.get("le") or
                  any(abs(fr["le"][s] - v) > 1.0 for s, v in khung.data()["kho_giay"]["le"].items())]
        out["A2"] = ("khong_dat", f"lề khung khác 20/5 hoặc không thấy khung trong: {le_bad}") if le_bad else \
            ("dat", "lề 20/5")
        req = ["TEN", "KY_HIEU", "TY_LE"]
        if any(tb for tb in tbs):
            miss = [i for i, tb in enumerate(tbs) if not tb or any(not (tb.get(t) or "").strip() for t in req)]
            out["A3"] = ("khong_dat", f"khung tên thiếu ô {req} ở khung {miss}") if miss else ("dat", "đủ ô chính")
            scales = [tb.get("TY_LE") for tb in tbs if tb and tb.get("TY_LE")]
            from pdf.common import parse_scale
            nonstd = [s for s in scales if not parse_scale(s) or
                      all(abs(parse_scale(s) / x - 1) > 1e-6 for x in STD_SCALES)]
            out["A5"] = ("khong_dat", f"tỷ lệ ngoài dãy chuẩn: {nonstd}") if nonstd else ("dat", ", ".join(scales))
        else:
            out["A3"] = ("khong_xac_dinh", "khung tên không có thuộc tính – không đọc được ô (dùng khung mẫu R5)")
            out["A5"] = ("khong_xac_dinh", "không đọc được ô tỷ lệ")
    else:
        for it in ("A1", "A2", "A3", "A5"):
            out[it] = ("khong_xac_dinh", "không tìm thấy khung")
    a6 = []
    if small_text:
        a6.append(f"{len(small_text)} chữ < 2,5 mm")
    if f["tcvn3_text"]:
        a6.append(f"{len(f['tcvn3_text'])} chữ TCVN3")
    out["A6"] = ("khong_dat", "; ".join(a6)) if a6 else ("dat", f"nhóm nét {grp}")
    c5 = arrow_bad + tad_bad
    out["C5"] = ("khong_dat", f"dimstyle {sorted(set(c5))}") if c5 else ("dat", "mũi tên 30°, chữ trên đường KT")
    out["C6"] = ("khong_dat", f"{ovr_no_ul} kích thước ghi đè không gạch dưới") if ovr_no_ul else ("dat", "")
    out["D7"] = ("khong_dat", f"dimstyle {dsep_bad}") if dsep_bad else ("dat", "dấu phẩy")
    return out
