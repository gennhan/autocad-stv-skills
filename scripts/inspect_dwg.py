# -*- coding: utf-8 -*-
"""Kiểm cấu trúc DWG (chỉ đọc) qua AutoCAD COM, phiên riêng; đối chiếu với thiết lập TCVN (data/tcvn_cad.json) và
(tùy chọn) với yêu cầu của spec/profile: đơn vị, layer bắt buộc, loại entity bị cấm (geometry-only).

  py -3.14 scripts/inspect_dwg.py --dwg outputs/mau.dwg --report outputs/mau_inspect.json [--kho-giay A3]
  py -3.14 scripts/inspect_dwg.py --dwg ra.dwg --spec ra.spec.json          # lấy units, required_layers, cấm từ spec
  py -3.14 scripts/inspect_dwg.py --dwg ra.dwg --chi-hinh-hoc --don-vi mm --layer-bat-buoc "Net dam,Duong tam"
Ngoài ra kiểm: số entity mỗi layout, đối tượng nằm xa vùng chính, chữ có ký tự thay thế (?, U+FFFD), khối 3D, và
khi model có block khung STV_KHUNG_A*: mọi đối tượng phải nằm trong khung trong (trong_khung, lỗi), không đè lên
khung tên (canh_bao)."""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import config, khung, tcvn_setup  # noqa: E402
from lib.acad_link import ComSession, com_retry  # noqa: E402
from lib.report import Report  # noqa: E402

INSUNITS = {0: "unitless", 1: "in", 2: "ft", 4: "mm", 5: "cm", 6: "m"}
ANNOT_ACAD = ("Text", "MText", "Dimension", "Leader", "MLeader", "Tolerance", "Table", "Fcf")
SOLID = ("AcDb3dSolid", "AcDbRegion", "AcDbBody")
BAD_GLYPH = re.compile(r"\?{2,}|\ufffd")
SPEC_TO_ACAD = {"text": "AcDbText", "mtext": "AcDbMText", "linear_dimension": "Dimension", "aligned_dimension":
                "AlignedDimension", "radial_dimension": "RadialDimension", "diameter_dimension": "DiametricDimension",
                "angular_dimension": "AngularDimension", "mleader": "MLeader", "balloon": "MLeader", "gdt": "Fcf",
                "hatch": "Hatch", "spline": "Spline", "ellipse": "Ellipse", "solid3d": "3dSolid"}


def collect(doc):
    layers = {}
    for i in range(doc.Layers.Count):
        l = doc.Layers.Item(i)
        layers[l.Name] = {"color": l.color, "linetype": l.Linetype, "lineweight": l.Lineweight, "plot": bool(l.Plottable)}
    styles = {}
    for i in range(doc.TextStyles.Count):
        s = doc.TextStyles.Item(i)
        try:
            fnt = s.GetFont()        # (typeface, đậm, nghiêng, charset, pitch)
            face, italic = fnt[0], bool(fnt[2])
        except Exception:
            face, italic = "", False
        styles[s.Name] = {"font_file": s.fontFile, "typeface": face, "nghieng": italic or abs(s.ObliqueAngle) > 1e-9}
    dimstyles = [doc.DimStyles.Item(i).Name for i in range(doc.DimStyles.Count)]
    by_type, by_layer, dims = Counter(), Counter(), []
    boxes, bad_text, solids = [], [], []
    frames, title_boxes = [], []
    ms = doc.ModelSpace
    for i in range(com_retry(lambda: ms.Count)):
        e = com_retry(lambda i=i: ms.Item(i))
        t = e.ObjectName
        by_type[t] += 1
        by_layer[e.Layer] += 1
        try:
            lo, hi = e.GetBoundingBox()
            boxes.append((t, e.Handle, lo[0], lo[1], hi[0], hi[1]))
        except Exception:
            pass
        if t == "AcDbBlockReference":
            _frame_ref(e, frames, title_boxes)
        if t in ("AcDbText", "AcDbMText"):
            s = e.TextString
            if BAD_GLYPH.search(s or ""):
                bad_text.append({"handle": e.Handle, "chu": s[:60]})
        if t in SOLID:
            try:
                vol = round(e.Volume, 6) if t == "AcDb3dSolid" else None
            except Exception:
                vol = None
            solids.append({"handle": e.Handle, "loai": t, "the_tich": vol, "layer": e.Layer})
        if "Dimension" in t:
            try:
                meas = round(e.Measurement, 6)
            except Exception:
                # kích thước nhập từ DXF chưa được AutoCAD tính lại: Update() rồi đọc (cần mở ghi được)
                try:
                    e.Update()
                    meas = round(e.Measurement, 6)
                except Exception:
                    meas = None
            dims.append({"type": t, "style": e.StyleName, "measurement": meas,
                         "override": e.TextOverride, "layer": e.Layer})
    sysvars = {k: doc.GetVariable(k) for k in ("INSUNITS", "LTSCALE", "DIMSTYLE", "DIMDSEP", "DIMTXT", "DIMASZ",
                                                 "DIMEXE", "DIMEXO", "DIMGAP", "DIMTAD", "DIMBLK", "DIMTXSTY")}
    lays = {}
    for i in range(doc.Layouts.Count):
        lay = com_retry(lambda i=i: doc.Layouts.Item(i))
        if lay.Name != "Model":
            lays[lay.Name] = com_retry(lambda lay=lay: lay.Block.Count)
    return {"layers": layers, "text_styles": styles, "dim_styles": dimstyles, "entities_by_type": dict(by_type),
            "entities_by_layer": dict(by_layer), "dimensions": dims, "sysvars": sysvars, "layouts": lays,
            "chu_ky_tu_loi": bad_text, "khoi_3d": solids, "doi_tuong_xa": outliers(boxes),
            "khung": frames, "khung_ten": title_boxes, "ngoai_khung": outside_frames(boxes, frames, title_boxes)}


def _frame_ref(e, frames, title_boxes):
    """Ghi nhận block khung STV_KHUNG_A* (gốc ở góc dưới-phải tờ giấy) và khung tên STV_KHUNG_TEN*."""
    try:
        name = e.EffectiveName
    except Exception:
        name = e.Name
    up = name.upper()
    names = khung.data()["ten_block"]
    kho = next((k for k, n in names["khung"].items() if n.upper() == up), None)
    if kho:
        W, H, le = khung.paper(kho)
        k = abs(float(e.XScaleFactor))
        x, y = e.InsertionPoint[0], e.InsertionPoint[1]
        sheet = (x - W * k, y, x, y + H * k)
        inner = (sheet[0] + le["trai"] * k, sheet[1] + le["duoi"] * k, sheet[2] - le["phai"] * k,
                 sheet[3] - le["tren"] * k)
        frames.append({"handle": e.Handle, "kho": kho, "k": k, "giay": [round(v, 4) for v in sheet],
                       "khung_trong": [round(v, 4) for v in inner]})
    elif up in {n.upper() for n in names["khung_ten"].values()}:
        try:
            lo, hi = e.GetBoundingBox()
            title_boxes.append({"handle": e.Handle, "bao": [lo[0], lo[1], hi[0], hi[1]]})
        except Exception:
            pass


def outside_frames(boxes, frames, title_boxes, tol=0.5):
    """{ngoai: [...], de_khung_ten: [...]}: đối tượng không nằm trọn trong khung trong nào (cho phép tol × k mm),
    đối tượng có bao chồng lên khung tên. Không có khung → rỗng."""
    if not frames:
        return {"ngoai": [], "de_khung_ten": []}
    skip = {f["handle"] for f in frames} | {t["handle"] for t in title_boxes}
    out, over = [], []
    for t, h, a, b, c, d in boxes:
        if h in skip:
            continue
        inside = False
        for f in frames:
            x0, y0, x1, y1 = f["khung_trong"]
            e = tol * f["k"]
            if a >= x0 - e and b >= y0 - e and c <= x1 + e and d <= y1 + e:
                inside = True
                break
        if not inside:
            out.append({"loai": t, "handle": h, "bao": [round(v, 3) for v in (a, b, c, d)]})
            continue
        for tb in title_boxes:
            x0, y0, x1, y1 = tb["bao"]
            e = tol
            if a < x1 - e and c > x0 + e and b < y1 - e and d > y0 + e:
                over.append({"loai": t, "handle": h, "bao": [round(v, 3) for v in (a, b, c, d)]})
                break
    return {"ngoai": out, "de_khung_ten": over}


def outliers(boxes, factor=10.0):
    """Đối tượng có tâm nằm xa vùng chính: ngoài hộp của 90 % tâm ở giữa, nới rộng factor × cỡ hộp đó."""
    if len(boxes) < 5:
        return []
    cx = sorted((b[2] + b[4]) / 2 for b in boxes)
    cy = sorted((b[3] + b[5]) / 2 for b in boxes)
    n = len(cx)
    lo, hi = int(0.05 * n), max(int(0.95 * n) - 1, 0)
    x0, x1, y0, y1 = cx[lo], cx[hi], cy[lo], cy[hi]
    size = max(x1 - x0, y1 - y0, 1.0)
    out = []
    for t, h, a, b, c, d in boxes:
        mx, my = (a + c) / 2, (b + d) / 2
        if mx < x0 - factor * size or mx > x1 + factor * size or my < y0 - factor * size or my > y1 + factor * size:
            out.append({"loai": t, "handle": h, "tam": [round(mx, 3), round(my, 3)]})
    return out


def check_requirements(info, rep, units=None, required=(), geometry_only=False, forbidden=()):
    """Yêu cầu của spec/profile (kế thừa inspect_dwg_output của repo tham khảo)."""
    if units:
        got = INSUNITS.get(info["sysvars"]["INSUNITS"], str(info["sysvars"]["INSUNITS"]))
        rep.check("don_vi_mong_doi", got == units, f"INSUNITS = {got}, cần {units}")
    for name in required:
        n = info["entities_by_layer"].get(name, 0)
        rep.check(f"layer_bat_buoc:{name}", name in info["layers"] and n > 0,
                  f"layer {name}: {'không có' if name not in info['layers'] else 'rỗng'}")
    if geometry_only:
        bad = {t: n for t, n in info["entities_by_type"].items() if any(a in t for a in ANNOT_ACAD)}
        rep.check("chi_hinh_hoc", not bad, f"bản vẽ chỉ hình học nhưng có chú thích: {bad}")
    for t in forbidden:
        acad = SPEC_TO_ACAD.get(t, t)
        bad = {k: n for k, n in info["entities_by_type"].items() if acad.lower() in k.lower()}
        rep.check(f"cam:{t}", not bad, f"loại bị cấm có trong bản vẽ: {bad}")


def check_frame(info, rep):
    """Hình phải nằm trong khung trong (lề 20/5 × k); đè khung tên là cảnh báo."""
    fr = info.get("khung") or []
    if not fr:
        rep.check("trong_khung", True, "không có block khung STV trong model: bỏ qua", "thong_tin")
        return
    no = info["ngoai_khung"]["ngoai"]
    desc = ", ".join(f"{f['kho']} k={f['k']:g} khung trong {f['khung_trong']}" for f in fr)
    rep.check("trong_khung", not no, f"{len(no)} đối tượng ra ngoài khung trong ({desc}): {no[:5]}. Đổi tỷ lệ "
              "(drawing_scale) hoặc khổ giấy lớn hơn.")
    ov = info["ngoai_khung"]["de_khung_ten"]
    rep.check("de_khung_ten", not ov, f"{len(ov)} đối tượng chồng lên khung tên: {ov[:5]}", "canh_bao")


def compare(info, group, rep):
    t = config.tcvn_cad()
    v = tcvn_setup.style_values(group)
    for name, color, ltype, lw, plot in tcvn_setup.layer_rows(group):
        got = info["layers"].get(name)
        if not got:
            rep.check(f"layer:{name}", False, "thiếu layer TCVN", "canh_bao")
            continue
        bad = []
        if got["linetype"].upper() != ltype.upper():
            bad.append(f"linetype {got['linetype']} ≠ {ltype}")
        if got["lineweight"] != lw:
            bad.append(f"lineweight {got['lineweight']} ≠ {lw}")
        if got["plot"] != plot:
            bad.append(f"in = {got['plot']}")
        rep.check(f"layer:{name}", not bad, "; ".join(bad), "canh_bao")
    ds = t["dim_style"]
    rep.check("dimstyle", ds["ten"] in info["dim_styles"], f"có: {info['dim_styles']}", "canh_bao")
    sv = info["sysvars"]
    rep.check("insunits", sv["INSUNITS"] == 4, f"INSUNITS = {sv['INSUNITS']} ({INSUNITS.get(sv['INSUNITS'])})", "canh_bao")
    rep.check("dimdsep", sv["DIMDSEP"] == v["dimdsep"], f"DIMDSEP = {sv['DIMDSEP']!r}", "canh_bao")
    rep.check("dimblk", str(sv["DIMBLK"]).upper() == ds["mui_ten_block"].upper(), f"DIMBLK = {sv['DIMBLK']!r}", "canh_bao")
    for k in ("dimtxt", "dimasz", "dimexe"):
        rep.check(k, abs(float(sv[k.upper()]) - v[k]) < 1e-6, f"{k.upper()} = {sv[k.upper()]} (cần {v[k]})", "canh_bao")
    ts = info["text_styles"].get(t["text_style"]["ten"])
    rep.check("text_style", bool(ts), f"{t['text_style']['ten']}: {ts}", "canh_bao")
    if ts and t["text_style"].get("nghieng"):
        rep.check("chu_nghieng", ts["nghieng"], f"kiểu chữ {t['text_style']['ten']} đang đứng (cần nghiêng)", "canh_bao")
    over = [d for d in info["dimensions"] if d["override"] and "<>" not in d["override"]]
    rep.check("kich_thuoc_override", not over, f"{len(over)} kích thước ghi đè chữ (mất trị số đo)", "canh_bao")
    rep.check("chu_ky_tu_loi", not info["chu_ky_tu_loi"], f"{len(info['chu_ky_tu_loi'])} chữ có ký tự thay thế "
              f"(font thiếu glyph?): {info['chu_ky_tu_loi'][:3]}", "canh_bao")
    rep.check("doi_tuong_xa", not info["doi_tuong_xa"], f"{len(info['doi_tuong_xa'])} đối tượng nằm rất xa vùng "
              f"chính (ZOOM EXTENTS sẽ thu nhỏ bản vẽ): {info['doi_tuong_xa'][:3]}", "canh_bao")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Kiểm cấu trúc DWG (chỉ đọc).")
    ap.add_argument("--dwg", required=True)
    ap.add_argument("--report")
    ap.add_argument("--kho-giay")
    ap.add_argument("--nhom-net", choices=["0.5", "0.7"])
    ap.add_argument("--version")
    ap.add_argument("--attach", action="store_true")
    ap.add_argument("--spec", help="Spec của bản vẽ: lấy units, validation.required_layers, forbidden_entity_types, "
                                   "profile geometry-only")
    ap.add_argument("--don-vi", choices=sorted(set(INSUNITS.values())), help="Đơn vị mong đợi")
    ap.add_argument("--layer-bat-buoc", default="", help="Danh sách layer phải có entity, cách nhau dấu phẩy")
    ap.add_argument("--chi-hinh-hoc", action="store_true", help="Cấm chữ, kích thước, leader, dung sai, bảng")
    a = ap.parse_args(argv)
    rep = Report("stv.inspect_dwg", inputs=[a.dwg])
    with ComSession(version=a.version, attach=a.attach) as s:
        doc = s.open(a.dwg, read_only=True)
        info = collect(doc)
        if not a.attach:
            s.close_doc(doc)
    is_template = Path(a.dwg).suffix.lower() == ".dwt"
    rep.check("co_entity", sum(info["entities_by_type"].values()) > 0 or is_template, "ModelSpace rỗng")
    check_frame(info, rep)
    compare(info, config.line_group(a.kho_giay, a.nhom_net), rep)
    units, req, forb, geo = a.don_vi, [x.strip() for x in a.layer_bat_buoc.split(",") if x.strip()], [], a.chi_hinh_hoc
    if a.spec:
        from lib import spec as specmod
        sp = specmod.load(a.spec)
        units = units or sp["metadata"].get("units")
        req += sp["validation"].get("required_layers", [])
        forb = sp["validation"].get("forbidden_entity_types", [])
        geo = geo or sp["metadata"].get("profile") == "geometry-only"
        rep.profile = sp["metadata"].get("profile")
        rep.add_input(a.spec)
    check_requirements(info, rep, units, req, geo, forb)
    rep.metrics = info
    if a.report:
        rep.write(a.report)
    print(rep.summary())
    print("Entity:", info["entities_by_type"])
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
