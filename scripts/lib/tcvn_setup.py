# -*- coding: utf-8 -*-
"""Tạo layer, linetype, text style, mũi tên 30° và dimstyle TCVN trong một bản vẽ (data/tcvn_cad.json).

Hai nơi áp dụng: tài liệu ezdxf (ghi DXF không cần AutoCAD) và tài liệu AutoCAD qua COM."""
import math
from pathlib import Path

from . import config


def style_values(group):
    """Trị số đã tính cho nhóm nét: bề dày, lineweight, kích thước dimstyle, LTSCALE."""
    t = config.tcvn_cad()
    g = t["nhom_net"][group]
    ds = t["dim_style"]
    return {
        "group": group,
        "dam": g["dam"],
        "manh": g["manh"],
        "lw": {"dam": g["lineweight_dam"], "manh": g["lineweight_manh"]},
        "dimtxt": ds["kho_chu"],
        "dimasz": round(ds["dimasz_he_so_net_dam"] * g["dam"], 3),
        "dimexe": round(ds["dimexe_he_so_net_dam"] * g["dam"], 3),
        "dimexo": ds["dimexo"],
        "dimgap": ds["dimgap"],
        "dimdec": ds["dimdec"],
        "dimzin": ds["dimzin"],
        "dimdsep": ds["dimdsep"],
        "dimcen": float(ds.get("dimcen", 0)),         # biến số thực: gửi COM kiểu double, không VT_I2
        "ltscale": g[t["ltscale"]["theo"]],
    }


def text_font():
    """{font_file, typeface} của kiểu chữ TCVN: font đầu tiên trong font_uu_tien có trên máy (Windows Fonts, font
    người dùng); không thấy font nào thì lấy font_file mặc định."""
    import os
    ts = config.tcvn_cad()["text_style"]
    dirs = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"]
    for f in ts.get("font_uu_tien", []):
        if any((d / f["font_file"]).is_file() for d in dirs):
            return {"nghieng": bool(ts.get("nghieng"))} | dict(f)
    return {"font_file": ts["font_file"], "typeface": ts["typeface"], "nghieng": bool(ts.get("nghieng"))}


def apply_font_dxf(style):
    """Kiểu chữ TCVN (ezdxf): file font + dữ liệu font mở rộng (họ font, nghiêng) để AutoCAD nhận đúng Arial Italic."""
    f = text_font()
    style.dxf.font = f["font_file"]
    style.dxf.bigfont = ""
    style.set_extended_font_data(family=f["typeface"], italic=f["nghieng"], bold=False)


def arrow_points():
    """Mũi tên kín, góc ở đỉnh 30°, dài 1 đơn vị, đỉnh tại gốc, thân theo −X (quy ước block mũi tên AutoCAD)."""
    half = math.tan(math.radians(config.tcvn_cad()["dim_style"]["goc_mui_ten_do"] / 2))
    return [(0.0, 0.0), (-1.0, half), (-1.0, -half)]


def layer_rows(group, extra_layers=()):
    """[(tên, màu, linetype, lineweight, in_được)] gồm bảng TCVN và layer thêm trong spec."""
    t = config.tcvn_cad()
    lw = t["nhom_net"][group]
    rows = []
    for name, d in t["layers"].items():
        if name.startswith("_"):
            continue
        rows.append((name, d["color"], d["linetype"], lw["lineweight_" + d["net"]], d.get("in", True)))
    for d in extra_layers:
        net = d.get("net", "manh")
        rows.append((d["name"], d.get("color", 7), d.get("linetype", "Continuous"),
                     lw["lineweight_" + net] if net in ("dam", "manh") else d.get("lineweight", -3),
                     d.get("in", True)))
    return rows


# ---------------------------------------------------------------- ezdxf

def setup_dxf(doc, group, extra_layers=(), scale=1.0, force=False):
    """force=True: kiểu chữ và dimstyle tên TCVN đã có sẵn (bản vẽ cũ) cũng được đặt lại theo TCVN."""
    t = config.tcvn_cad()
    v = style_values(group)
    for name, d in t["linetypes"].items():
        if name.startswith("_") or name in doc.linetypes:
            continue
        pat = d["mau"]
        doc.linetypes.add(name, pattern=[sum(abs(x) for x in pat)] + pat, description=d["mo_ta"])
    for name, color, ltype, lweight, plot in layer_rows(group, extra_layers):
        if name in doc.layers:
            continue
        doc.layers.add(name, color=color, linetype=ltype, lineweight=lweight).dxf.plot = 1 if plot else 0
    ts = t["text_style"]
    if ts["ten"] not in doc.styles:
        apply_font_dxf(doc.styles.add(ts["ten"], font=text_font()["font_file"]))
    elif force:
        st = doc.styles.get(ts["ten"])
        apply_font_dxf(st)
        st.dxf.height = 0.0
    ds = t["dim_style"]
    if ds["mui_ten_block"] not in doc.blocks:
        blk = doc.blocks.new(ds["mui_ten_block"])
        p = arrow_points()
        blk.add_solid([p[0], p[1], p[2], p[2]], dxfattribs={"color": 0, "layer": "0"})
    dimvars = {"dimtxt": v["dimtxt"], "dimasz": v["dimasz"], "dimexe": v["dimexe"], "dimexo": v["dimexo"],
               "dimgap": v["dimgap"], "dimtad": 1, "dimtih": 0, "dimtoh": 0, "dimdec": v["dimdec"],
               "dimzin": v["dimzin"], "dimdsep": ord(v["dimdsep"]), "dimcen": v["dimcen"], "dimlunit": 2, "dimscale": float(scale),
               "dimclrd": 0, "dimclre": 0, "dimclrt": 0}
    if ds["ten"] not in doc.dimstyles:
        dim = doc.dimstyles.new(ds["ten"], dxfattribs=dimvars | {"dimtxsty": ts["ten"]})
        dim.set_arrows(blk=ds["mui_ten_block"])
    elif force:
        dim = doc.dimstyles.get(ds["ten"])
        for kk, val in (dimvars | {"dimtxsty": ts["ten"]}).items():
            dim.dxf.set(kk, val)
        dim.set_arrows(blk=ds["mui_ten_block"])
    # Biến kích thước hiện hành nằm ở header, không tự lấy theo $DIMSTYLE: ghi khớp để kích thước vẽ thêm
    # trong AutoCAD không bị "override" so với style TCVN.
    for k, val in dimvars.items():
        doc.header["$" + k.upper()] = val
    doc.header["$DIMTXSTY"] = ts["ten"]
    doc.header["$DIMBLK"] = ds["mui_ten_block"]
    doc.header["$INSUNITS"] = 4
    doc.header["$MEASUREMENT"] = 1
    doc.header["$LUNITS"] = 2
    doc.header["$LTSCALE"] = v["ltscale"] * float(scale)
    doc.header["$PSLTSCALE"] = 1
    doc.header["$DIMSTYLE"] = ds["ten"]
    doc.header["$TEXTSTYLE"] = ts["ten"]
    doc.header["$LWDISPLAY"] = 1
    return v


# ---------------------------------------------------------------- AutoCAD COM

def setup_com(doc, group, extra_layers=(), scale=1.0):
    """Áp thiết lập vào tài liệu AutoCAD qua COM. Trả trị số đã dùng và danh sách cảnh báo."""
    from .acad_link import com_retry, point, set_var
    t = config.tcvn_cad()
    v = style_values(group)
    warnings = []
    for name in [n for n in t["linetypes"] if not n.startswith("_")]:
        try:
            com_retry(lambda n=name: doc.Linetypes.Item(n))
        except Exception:
            try:
                com_retry(lambda n=name: doc.Linetypes.Load(n, t["linetype_file"]))
            except Exception as exc:
                warnings.append(f"không nạp được linetype {name}: {exc}")
    for name, color, ltype, lweight, plot in layer_rows(group, extra_layers):
        lay = com_retry(lambda n=name: doc.Layers.Add(n))
        lay.color = color
        try:
            lay.Linetype = ltype
        except Exception as exc:
            warnings.append(f"layer {name}: không gán được linetype {ltype}: {exc}")
        lay.Lineweight = lweight
        lay.Plottable = plot
    ts = t["text_style"]
    st = com_retry(lambda: doc.TextStyles.Add(ts["ten"]))
    f = text_font()
    st.SetFont(f["typeface"], False, f["nghieng"], 0, 34)       # (typeface, đậm, nghiêng, charset, pitch)
    ds = t["dim_style"]
    try:
        com_retry(lambda: doc.Blocks.Item(ds["mui_ten_block"]))
    except Exception:
        blk = com_retry(lambda: doc.Blocks.Add(point((0, 0)), ds["mui_ten_block"]))
        p = arrow_points()
        solid = blk.AddSolid(point(p[0]), point(p[1]), point(p[2]), point(p[2]))
        solid.Layer = "0"
        solid.color = 0
    sysvars = {"DIMTXT": v["dimtxt"], "DIMASZ": v["dimasz"], "DIMEXE": v["dimexe"], "DIMEXO": v["dimexo"],
               "DIMGAP": v["dimgap"], "DIMTAD": 1, "DIMTIH": 0, "DIMTOH": 0, "DIMDEC": v["dimdec"],
               "DIMZIN": v["dimzin"], "DIMDSEP": v["dimdsep"], "DIMCEN": v["dimcen"], "DIMTXSTY": ts["ten"], "DIMLUNIT": 2,
               "DIMSCALE": float(scale), "DIMBLK": ds["mui_ten_block"]}
    for k, val in sysvars.items():
        set_var(doc, k, val)
    dim = com_retry(lambda: doc.DimStyles.Add(ds["ten"]))
    com_retry(lambda: dim.CopyFrom(doc))
    doc.ActiveDimStyle = dim
    doc.ActiveTextStyle = st
    for k, val in {"INSUNITS": 4, "MEASUREMENT": 1, "LTSCALE": v["ltscale"] * float(scale), "PSLTSCALE": 1,
                   "LWDISPLAY": 1}.items():
        set_var(doc, k, val)
    return v, warnings
