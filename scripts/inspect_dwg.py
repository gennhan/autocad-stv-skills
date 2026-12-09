# -*- coding: utf-8 -*-
"""Kiểm cấu trúc DWG (chỉ đọc) qua AutoCAD COM, phiên riêng; đối chiếu với thiết lập TCVN (data/tcvn_cad.json).

  py -3.14 scripts/inspect_dwg.py --dwg outputs/mau.dwg --report outputs/mau_inspect.json [--kho-giay A3]
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import config, tcvn_setup  # noqa: E402
from lib.acad_link import ComSession, com_retry  # noqa: E402
from lib.report import Report  # noqa: E402

INSUNITS = {0: "unitless", 1: "in", 2: "ft", 4: "mm", 5: "cm", 6: "m"}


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
    ms = doc.ModelSpace
    for i in range(com_retry(lambda: ms.Count)):
        e = com_retry(lambda i=i: ms.Item(i))
        t = e.ObjectName
        by_type[t] += 1
        by_layer[e.Layer] += 1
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
    return {"layers": layers, "text_styles": styles, "dim_styles": dimstyles, "entities_by_type": dict(by_type),
            "entities_by_layer": dict(by_layer), "dimensions": dims, "sysvars": sysvars}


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


def main(argv=None):
    ap = argparse.ArgumentParser(description="Kiểm cấu trúc DWG (chỉ đọc).")
    ap.add_argument("--dwg", required=True)
    ap.add_argument("--report")
    ap.add_argument("--kho-giay")
    ap.add_argument("--nhom-net", choices=["0.5", "0.7"])
    ap.add_argument("--version")
    ap.add_argument("--attach", action="store_true")
    a = ap.parse_args(argv)
    rep = Report("stv.inspect_dwg", inputs=[a.dwg])
    with ComSession(version=a.version, attach=a.attach) as s:
        doc = s.open(a.dwg, read_only=True)
        info = collect(doc)
        if not a.attach:
            s.close_doc(doc)
    is_template = Path(a.dwg).suffix.lower() == ".dwt"
    rep.check("co_entity", sum(info["entities_by_type"].values()) > 0 or is_template, "ModelSpace rỗng")
    compare(info, config.line_group(a.kho_giay, a.nhom_net), rep)
    rep.metrics = info
    if a.report:
        rep.write(a.report)
    print(rep.summary())
    print("Entity:", info["entities_by_type"])
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
