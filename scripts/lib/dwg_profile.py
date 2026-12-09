# -*- coding: utf-8 -*-
"""Hồ sơ bản vẽ (W5): định danh, phân bố entity theo không gian/loại/layer, block, kiểu chữ, dimstyle, kích thước,
bao hình, khung, phân loại và rủi ro. Đọc bằng ezdxf (DWG thì qua dwg_doc.load: AutoCAD lưu bản sao thành DXF).

Kế thừa ý tưởng 'drawing fingerprint' của dwg_prompt_builder (repo tham khảo, NOTICE.md); mã viết lại."""
import re
from collections import Counter
from pathlib import Path

from . import khung, tcvn3, tcvn_audit
from .report import sha256

INSUNITS = {0: "unitless", 1: "in", 2: "ft", 4: "mm", 5: "cm", 6: "m"}
DIM_KIND = {0: "linear", 1: "aligned", 2: "angular", 3: "diameter", 4: "radius", 5: "angular_3p", 6: "ordinate"}
ANNOT = {"TEXT", "MTEXT", "DIMENSION", "ARC_DIMENSION", "LEADER", "MULTILEADER", "TOLERANCE"}
# loại entity chép được nhưng không dựng lại được bằng spec (dwg_to_spec báo cần duyệt)
RISKY = {"ACAD_PROXY_ENTITY": "đối tượng proxy (ứng dụng khác tạo)", "3DSOLID": "khối ACIS", "REGION": "region ACIS",
         "BODY": "body ACIS", "OLE2FRAME": "đối tượng OLE", "IMAGE": "ảnh raster", "WIPEOUT": "wipeout",
         "UNDERLAY": "underlay PDF/DWF/DGN", "PDFUNDERLAY": "underlay PDF"}
PL_HEAD = ("vitri", "kyhieu", "soluong")          # tiêu đề bảng kê trên bản vẽ lắp (đã bỏ dấu, bỏ khoảng trắng)


def _spaces(doc):
    """[(tên, layout)]: Model trước, rồi các layout giấy theo thứ tự tab."""
    out = [("Model", doc.modelspace())]
    lays = [l for l in doc.layouts if l.name != "Model"]
    lays.sort(key=lambda l: l.dxf_layout.dxf.get("taborder", 0))
    return out + [(l.name, l) for l in lays]


def entity_kind(e):
    """Tên loại dùng để đếm: DIMENSION tách theo kiểu (DIMENSION:linear…)."""
    t = e.dxftype()
    if t == "DIMENSION":
        return "DIMENSION:" + DIM_KIND.get(e.dimtype, str(e.dimtype))
    return t


def _text_of(e):
    t = e.dxftype()
    if t == "MTEXT":
        try:
            return e.plain_text()
        except Exception:
            return e.text
    if t in ("TEXT", "ATTRIB"):
        return e.dxf.get("text", "")
    return ""


def _bbox(entities):
    from ezdxf import bbox
    try:
        b = bbox.extents(entities, fast=True)
    except Exception:
        return None
    if not b.has_data:
        return None
    return [round(b.extmin.x, 4), round(b.extmin.y, 4), round(b.extmax.x, 4), round(b.extmax.y, 4)]


def dimension_info(e):
    """{kieu, do, chu, layer, style}: 'do' là trị số đo hình học (chưa nhân DIMLFAC; góc theo độ), làm tròn 6 số."""
    try:
        m = round(float(e.get_measurement()), 6)        # góc: ezdxf trả độ
    except Exception:
        m = None
    return {"kieu": DIM_KIND.get(e.dimtype, str(e.dimtype)), "do": m, "chu": e.dxf.get("text", ""),
            "layer": e.dxf.get("layer", "0"), "style": e.dxf.get("dimstyle", "")}


def _annotative(obj):
    try:
        return obj.has_xdata("AcadAnnotative")
    except Exception:
        return False


def profile(doc, src=None, via_acad=False):
    """Hồ sơ bản vẽ (dict thuần JSON)."""
    p = Path(src) if src else None
    info = {"file": str(p) if p else None, "sha256": sha256(p) if p and p.is_file() else None,
            "kich_thuoc_file": p.stat().st_size if p and p.is_file() else None,
            "dxfversion": doc.dxfversion, "acad_release": doc.acad_release,
            "insunits": INSUNITS.get(doc.header.get("$INSUNITS", 0), str(doc.header.get("$INSUNITS"))),
            "qua_autocad": via_acad}
    spaces, by_layer, dims, texts = {}, Counter(), [], []
    inserts = Counter()
    risky = Counter()
    for name, lay in _spaces(doc):
        kinds = Counter()
        ents = list(lay)
        for e in ents:
            k = entity_kind(e)
            kinds[k] += 1
            by_layer[e.dxf.get("layer", "0")] += 1
            if e.dxftype() in RISKY:
                risky[e.dxftype()] += 1
            if e.dxftype() == "DIMENSION":
                dims.append(dimension_info(e) | {"khong_gian": name})
            elif e.dxftype() == "INSERT":
                inserts[e.dxf.name] += 1
                for a in e.attribs:
                    texts.append(_text_of(a))
            s = _text_of(e)
            if s:
                texts.append(s)
        geom = [e for e in ents if e.dxftype() not in ANNOT and e.dxftype() not in ("INSERT", "VIEWPORT")]
        spaces[name] = {"tong": len(ents), "theo_loai": dict(sorted(kinds.items())), "bao_hinh": _bbox(ents),
                        "bao_hinh_hinh_hoc": _bbox(geom),
                        "chu_thich": sum(n for k, n in kinds.items() if k.split(":")[0] in ANNOT)}
    used_st, used_ds = _used_styles(doc)
    blocks = []
    for b in doc.blocks:
        n = b.name
        if b.is_any_layout or n.startswith("*"):     # layout, block ẩn danh của kích thước/hatch/dynamic
            continue
        attdefs = [a.dxf.tag for a in b.query("ATTDEF")]
        blk = b.block
        blocks.append({"ten": n, "so_entity": len(b), "so_lan_chen": inserts.get(n, 0), "thuoc_tinh": attdefs,
                       "xref": bool(blk.is_xref or blk.is_xref_overlay)})
    styles = {}
    tcvn3_fonts = []
    for s in doc.styles:
        font = s.dxf.get("font", "") or ""
        shx = tcvn_audit._is_non_unicode_shx(font)
        styles[s.dxf.name] = {"font": font, "bigfont": s.dxf.get("bigfont", "") or "", "shx_khong_unicode": shx,
                              "annotative": _annotative(s), "dang_dung": s.dxf.name in used_st}
        if tcvn3.is_tcvn3_font(font):
            tcvn3_fonts.append(s.dxf.name)
    dimstyles = {}
    for d in doc.dimstyles:
        dimstyles[d.dxf.name] = {k: d.dxf.get(k) for k in ("dimtxt", "dimasz", "dimscale", "dimlfac", "dimdsep",
                                                           "dimblk", "dimtxsty") if d.dxf.hasattr(k)}
        dimstyles[d.dxf.name]["annotative"] = _annotative(d)
        dimstyles[d.dxf.name]["dang_dung"] = d.dxf.name in used_ds
        if "dimdsep" in dimstyles[d.dxf.name]:
            dimstyles[d.dxf.name]["dimdsep"] = chr(dimstyles[d.dxf.name]["dimdsep"] or 46)
    layers = {l.dxf.name: {"color": l.dxf.get("color", 7), "linetype": l.dxf.get("linetype", "Continuous"),
                           "lineweight": l.dxf.get("lineweight", -3), "plot": bool(l.dxf.get("plot", 1)),
                           "so_entity": by_layer.get(l.dxf.name, 0)} for l in doc.layers}
    linetypes = sorted(lt.dxf.name for lt in doc.linetypes)
    frames = tcvn_audit.find_frames(doc)
    tbs = tcvn_audit.find_title_blocks(doc, frames) if frames else []
    tcvn3_texts = sum(1 for t in texts if tcvn3.looks_tcvn3(t))
    pr = {"dinh_danh": info, "khong_gian": spaces, "layer": layers, "block": blocks, "kieu_chu": styles,
          "dimstyle": dimstyles, "linetype": linetypes, "kich_thuoc": dims,
          "chu": {"so_dong": len(texts), "nghi_tcvn3": tcvn3_texts, "noi_dung": sorted(Counter(texts).items())},
          "khung": [{k: f[k] for k in ("kho", "huong", "k", "giay", "nguon")} for f in frames],
          "khung_ten": tbs}
    pr["phan_loai"], pr["ly_do_phan_loai"] = classify(pr, doc)
    pr["rui_ro"] = risks(pr, risky, tcvn3_fonts)
    return pr


def _used_styles(doc):
    """Kiểu chữ và dimstyle được entity tham chiếu, chỉ tính các layout và block thực sự được chèn (đệ quy);
    dimstyle kéo theo kiểu chữ DIMTXSTY."""
    st, ds = set(), set()
    todo = [b.name for b in doc.blocks if b.is_any_layout]
    seen = set()
    while todo:
        name = todo.pop()
        if name in seen or name not in doc.blocks:
            continue
        seen.add(name)
        for e in doc.blocks.get(name):
            if e.dxftype() == "INSERT":
                todo.append(e.dxf.name)
            elif e.dxftype() == "DIMENSION" and e.dxf.get("geometry"):
                todo.append(e.dxf.geometry)
    for name in seen:
        for e in doc.blocks.get(name):
            t = e.dxftype()
            if t in ("TEXT", "MTEXT", "ATTRIB", "ATTDEF"):
                st.add(e.dxf.get("style", "Standard"))
            elif t in ("DIMENSION", "ARC_DIMENSION", "LEADER", "TOLERANCE"):
                ds.add(e.dxf.get("dimstyle", "Standard"))
            if t == "INSERT":
                for a in e.attribs:
                    st.add(a.dxf.get("style", "Standard"))
    for name in ds:
        if name in doc.dimstyles:
            h = doc.dimstyles.get(name).dxf.get("dimtxsty_handle")
            if h and h in doc.entitydb:
                st.add(doc.entitydb[h].dxf.name)
    return st, ds


def classify(pr, doc):
    """(loại, lý do): ban_ve_lap, chi_tiet, bang_ke, khung_mau, chi_hinh_hoc."""
    names = {b["ten"].upper() for b in pr["block"] if b["so_lan_chen"]}
    bk_block = khung.block_names("A4", "BK")[1].upper()
    norm = [tcvn_audit._norm(t) for t, _ in pr["chu"]["noi_dung"]]
    if bk_block in names or any("bangke" in t for t in norm):
        return "bang_ke", "có khung tên BK hoặc chữ 'Bảng kê'"
    model = pr["khong_gian"]["Model"]["theo_loai"]
    balloons = model.get("MULTILEADER", 0)
    if all(any(h in t for t in norm) for h in PL_HEAD) or balloons >= 3:
        return "ban_ve_lap", "có tiêu đề bảng kê (Vị trí, Ký hiệu, Số lượng) hoặc ≥ 3 số vị trí"
    ndim = sum(1 for d in pr["kich_thuoc"])
    if ndim:
        return "chi_tiet", f"có {ndim} kích thước"
    geom = sum(n for k, n in model.items() if k not in ("INSERT",) and k.split(":")[0] not in ANNOT)
    if pr["khung"] and geom == 0:
        return "khung_mau", "chỉ có khung/khung tên"
    return "chi_hinh_hoc", "không có kích thước, khung tên hay bảng kê"


def risks(pr, risky, tcvn3_fonts):
    out = []
    for t, n in risky.items():
        out.append(f"{n} {RISKY[t]} ({t})")
    xr = [b["ten"] for b in pr["block"] if b["xref"]]
    if xr:
        out.append(f"xref: {', '.join(xr)} – chép bản vẽ không kéo theo file tham chiếu")
    shx = [n for n, s in pr["kieu_chu"].items() if s["shx_khong_unicode"]]
    if shx:
        out.append(f"kiểu chữ font SHX không Unicode: {', '.join(shx)}")
    if tcvn3_fonts or pr["chu"]["nghi_tcvn3"]:
        out.append(f"chữ mã TCVN3: {pr['chu']['nghi_tcvn3']} dòng, kiểu {', '.join(tcvn3_fonts) or '–'} (W3 chuyển Unicode)")
    ann = [n for n, s in list(pr["kieu_chu"].items()) + list(pr["dimstyle"].items()) if s.get("annotative")]
    if ann:
        out.append(f"kiểu annotative: {', '.join(ann)} – kiểm lại bằng mắt sau khi chép")
    over = [d for d in pr["kich_thuoc"] if d["chu"] and "<>" not in d["chu"]]
    if over:
        out.append(f"{len(over)} kích thước ghi đè chữ (mất trị số đo)")
    if "ordinate" in {d["kieu"] for d in pr["kich_thuoc"]}:
        out.append("có kích thước tọa độ (ordinate) – dwg_to_spec chưa dựng lại được")
    return out


# ---------------------------------------------------------------- Markdown

def _table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for r in rows:
        lines.append("| " + " | ".join(str(c).replace("|", "\\|") for c in r) + " |")
    return "\n".join(lines) if rows else "_(không có)_"


def markdown(pr, scripts_hint="scripts"):
    """Hồ sơ dạng Markdown, dùng làm 'prompt riêng' cho việc dựng lại bản vẽ này."""
    d = pr["dinh_danh"]
    name = Path(d["file"]).name if d["file"] else "ban_ve"
    stem = Path(name).stem
    sp = pr["khong_gian"]
    ndim = len(pr["kich_thuoc"])
    nann = sum(s["chu_thich"] for s in sp.values())
    out = [f"# Hồ sơ bản vẽ {name}", "",
           "## 1. Định danh",
           f"- File: `{name}` ({d['kich_thuoc_file']} byte), sha256 `{(d['sha256'] or '')[:16]}…`",
           f"- Phiên bản: {d['acad_release']} ({d['dxfversion']}), đơn vị INSUNITS: {d['insunits']}",
           f"- Đọc qua AutoCAD (bản sao → DXF): {'có' if d['qua_autocad'] else 'không'}",
           f"- Phân loại: **{pr['phan_loai']}** – {pr['ly_do_phan_loai']}",
           f"- Số entity: " + ", ".join(f"{k} {v['tong']}" for k, v in sp.items()),
           f"- Kích thước: {ndim}; chú thích (chữ, kích thước, leader, dung sai): {nann}", ""]
    if pr["khung"]:
        out += ["## 2. Khung bản vẽ",
                _table(["Khổ", "Hướng", "Tỷ lệ chèn k", "Nguồn"],
                       [(f["kho"], f["huong"], f["k"], f["nguon"]) for f in pr["khung"]]), ""]
        for i, tb in enumerate(pr["khung_ten"]):
            if tb:
                out += [f"Khung tên {i + 1}: " + "; ".join(f"{k} = {v}" for k, v in tb.items() if v), ""]
    else:
        out += ["## 2. Khung bản vẽ", "Không nhận ra khung khổ A0–A4.", ""]
    out += ["## 3. Cách dựng lại khuyến nghị",
            "- Bản sao chính xác (giữ nguyên mọi entity, layout, block, kiểu): "
            f"`{scripts_hint}/dwg_copy.py --src \"{name}\" --out \"{stem}_ban_sao.dwg\"`.",
            f"- Dựng lại có mã nguồn kiểm tra được: `{scripts_hint}/dwg_to_spec.py --dwg \"{name}\" --out \"{stem}.spec.json\"`"
            f" → `{scripts_hint}/draw_spec.py --spec \"{stem}.spec.json\" --out \"{stem}_dung_lai.dwg\"`"
            f" (hoặc `{scripts_hint}/spec_to_lisp.py` để có AutoLISP).",
            f"- Đối chứng: `{scripts_hint}/dwg_compare.py --a \"{name}\" --b <file mới>`.",
            "- Không ghi đè file nguồn. Mọi kích thước phải còn đủ; thiếu kích thước/leader là lỗi.", ""]
    for i, (name_sp, s) in enumerate(sp.items()):
        out += [f"## 4.{i + 1} Không gian `{name_sp}` – {s['tong']} entity, bao hình {s['bao_hinh']}",
                _table(["Loại", "Số lượng"], list(s["theo_loai"].items())), ""]
    lay = [(n, v["color"], v["linetype"], v["lineweight"], "có" if v["plot"] else "không", v["so_entity"])
           for n, v in pr["layer"].items()]
    out += ["## 5. Layer", _table(["Tên", "Màu", "Linetype", "Lineweight", "In", "Số entity"], lay), ""]
    out += ["## 6. Block", _table(["Tên", "Entity", "Số lần chèn", "Thuộc tính", "Xref"],
                                  [(b["ten"], b["so_entity"], b["so_lan_chen"], ", ".join(b["thuoc_tinh"]),
                                    "có" if b["xref"] else "") for b in pr["block"]]), ""]
    out += ["## 7. Kiểu chữ", _table(["Tên", "Font", "Bigfont", "SHX không Unicode", "Annotative", "Đang dùng"],
                                     [(n, s["font"], s["bigfont"], "có" if s["shx_khong_unicode"] else "",
                                       "có" if s["annotative"] else "", "có" if s["dang_dung"] else "")
                                      for n, s in pr["kieu_chu"].items()]), ""]
    out += ["## 8. Dimstyle", _table(["Tên", "Thiết lập"],
                                     [(n, ", ".join(f"{k}={v}" for k, v in s.items())) for n, s in pr["dimstyle"].items()]), ""]
    cnt = Counter((x["kieu"], x["do"], x["chu"]) for x in pr["kich_thuoc"])
    out += ["## 9. Kích thước", _table(["Kiểu", "Trị số đo", "Chữ", "Số lượng"],
                                       [(k[0], k[1], k[2] or "<>", n) for k, n in sorted(cnt.items(), key=str)]), ""]
    crit = [f"- Số entity mỗi không gian bằng nguồn: " + ", ".join(f"{k} = {v['tong']}" for k, v in sp.items()),
            f"- Số kích thước bằng nguồn: {ndim}; trị số đo khớp từng cái.",
            f"- Số chú thích bằng nguồn: {nann}.",
            "- Phân bố theo loại, theo layer, số lần chèn block khớp nguồn; bao hình lệch ≤ 0,01.",
            "- Khung tên, bảng kê, chữ, đường tâm, nét khuất, mặt cắt nhìn khớp (xem ảnh xem trước)."]
    out += ["## 10. Tiêu chí nghiệm thu"] + crit + [""]
    out += ["## 11. Rủi ro"] + ([f"- {r}" for r in pr["rui_ro"]] or ["- Không thấy."]) + [""]
    return "\n".join(out)


def counts_by_kind(pr):
    """{không gian: {loại: n}} – dùng khi so hai hồ sơ."""
    return {k: v["theo_loai"] for k, v in pr["khong_gian"].items()}


def normalize_text(s):
    return re.sub(r"\s+", " ", s or "").strip()
