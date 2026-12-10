# -*- coding: utf-8 -*-
"""Vẽ spec stv.dwg/1.0 thành DXF/DWG chuẩn TCVN.

Backend:
- dxf (mặc định): ezdxf ghi DXF, không cần AutoCAD. Đích .dwg thì mở phiên AutoCAD riêng để chuyển DXF → DWG.
- com: vẽ trực tiếp trong AutoCAD qua COM (phiên riêng; --attach để gắn phiên đang mở).

Ví dụ:
  py -3.14 scripts/draw_spec.py --spec samples/mau_toi_thieu.json --out outputs/mau.dxf
  py -3.14 scripts/draw_spec.py --spec samples/mau_toi_thieu.json --out outputs/mau.dwg --backend com
  py -3.14 scripts/draw_spec.py --spec samples/mau_toi_thieu.json --dry-run
  py -3.14 scripts/draw_spec.py --spec s.json --out ra.dxf --chi-hinh-hoc         # bỏ chữ, kích thước, ghi chú
  py -3.14 scripts/draw_spec.py --spec s.json --out ra.dwg --backend com --template mau.dwt --khong-gian paper
  py -3.14 scripts/draw_spec.py --spec s.json --out ra.dxf --font simhei.ttf      # chữ không phải Latin (CJK…)
Đích đã có thì ghi sang tên mới có hậu tố thời gian, trừ khi --ghi-de.
"""
import argparse
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import config, spec as specmod, tcvn_setup  # noqa: E402
from lib.report import Report  # noqa: E402


AUTO_PREFIX = {"diameter_dimension": "Ø", "radial_dimension": "R"}
ARROW_BLOCK = "_TCVN30"
BALLOON_H = 5.0      # [KN] số vị trí cao hơn chữ số kích thước 1–2 khổ (C09 §5): 5 khi chữ kích thước 3,5
ALIGN_DXF = {"trai_giua": "MIDDLE_LEFT", "giua": "MIDDLE_CENTER", "phai_giua": "MIDDLE_RIGHT"}
ALIGN_COM = {"trai_giua": 9, "giua": 10, "phai_giua": 11}     # acAlignmentMiddleLeft / MiddleCenter / MiddleRight


def hatch_scale(k):
    """[KN] ANSI31 có bước 3,175 mm ở tỷ lệ 1; gạch mặt cắt cách nhau ≈ 2–3 mm trên giấy → tỷ lệ mẫu = 0,8 × k."""
    return round(0.8 * float(k), 4)


def dim_text(e, measured):
    """Chữ kích thước giữ trị số đo '<>' khi số trong chữ trùng trị số đo; tiền tố/hậu tố giữ lại ('Ø<>',
    '2×Ø<>', 'M<>x1,5', '(<>)'). Cấp chính xác (fit) nối sau '<>'. Số khác hình thì override nguyên văn và báo."""
    txt = e.get("text")
    fit = e.get("fit", "")
    if not txt:
        return ("<>" + fit) if fit else "<>", None
    tol = float(e.get("text_tolerance", 0.01))
    s = str(txt)
    if fit and s.replace(" ", "").endswith(fit):
        s = s.replace(" ", "")[:-len(fit)]
    # số đầu tiên trùng trị số đo là số chính; phần trước/sau giữ nguyên (2×Ø10, M10x1,5)
    m = next((m for m in re.finditer(r"\d+(?:[.,]\d+)?", s)
              if abs(float(m.group().replace(",", ".")) - measured) <= tol), None)
    if m:
        prefix, suffix = s[:m.start()].strip(), s[m.end():].strip()
        if e["type"] == "angular_dimension":
            suffix = suffix.lstrip("°º")
        auto = AUTO_PREFIX.get(e["type"])
        if auto and prefix.endswith(auto):           # '<>' của Ø/R đã tự có tiền tố: '4 lỗ Ø11' → '4 lỗ <>'
            prefix = prefix[:-len(auto)].rstrip()
            if prefix and not prefix.endswith(("×", "x", "X")):
                prefix += " "
        return prefix + "<>" + suffix + fit, None
    return str(txt), f"chữ '{txt}' khác trị số đo {measured:.4g} → override"


def _dist_to_line(p, a, b):
    ax, ay = a[:2]
    bx, by = b[:2]
    L = math.hypot(bx - ax, by - ay)
    return ((bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)) / L


def angle_ccw(c, a, b):
    """Góc (độ) quay ngược chiều kim đồng hồ từ tia c→a tới tia c→b, trong [0, 360)."""
    a0 = math.atan2(a[1] - c[1], a[0] - c[0])
    a1 = math.atan2(b[1] - c[1], b[0] - c[0])
    return math.degrees(a1 - a0) % 360


def _measure(e):
    """Trị số AutoCAD sẽ ghi: độ dài model × measure_factor (DIMLFAC); góc theo độ."""
    t = e["type"]
    if t == "angular_dimension":
        return angle_ccw(e["center"], e["p1"], e["p2"])
    f = float(e.get("measure_factor", 1.0))
    if t == "linear_dimension":
        ang = math.radians(float(e.get("angle", 0)))
        dx, dy = e["p2"][0] - e["p1"][0], e["p2"][1] - e["p1"][1]
        return abs(dx * math.cos(ang) + dy * math.sin(ang)) * f
    if t == "aligned_dimension":
        return math.dist(e["p1"][:2], e["p2"][:2]) * f
    r = math.dist(e["center"][:2], e["chord"][:2])
    return (r if t == "radial_dimension" else 2 * r) * f


def display_value(e):
    """Trị số AutoCAD hiển thị: đo × DIMLFAC, làm tròn theo round_to (DIMRND) / decimals (DIMDEC)."""
    v = _measure(e)
    r = e.get("round_to")
    if r:
        v = round(v / float(r)) * float(r)
    if "decimals" in e:
        v = round(v, int(e["decimals"]))
    return v


SUPPRESS_VARS = {"ext1": ("dimse1", "ExtLine1Suppress"), "ext2": ("dimse2", "ExtLine2Suppress"),
                 "dim1": ("dimsd1", "DimLine1Suppress"), "dim2": ("dimsd2", "DimLine2Suppress")}


def dim_overrides(e):
    """Biến kích thước riêng của entity (tên DXF): DIMLFAC, ẩn đường gióng/đường kích thước, dung sai."""
    o = {}
    if "measure_factor" in e:
        o["dimlfac"] = float(e["measure_factor"])
    for k in e.get("suppress", []):
        o[SUPPRESS_VARS[k][0]] = 1
    tl = e.get("tolerance")
    if tl:
        up, lo = float(tl.get("upper", 0)), float(tl.get("lower", 0))
        o.update({"dimtol": 1, "dimtp": up, "dimtm": -lo, "dimtfac": 0.7, "dimtdec": 3, "dimtzin": 8})
    if e.get("round_to"):
        o["dimrnd"] = float(e["round_to"])
    if "decimals" in e:
        # số chữ số thập phân đúng như số ghi ('8,50' giữ số 0 cuối) → không bỏ số 0
        if e["type"] == "angular_dimension":
            o.update({"dimadec": int(e["decimals"]), "dimazin": 0})
        else:
            o.update({"dimdec": int(e["decimals"]), "dimzin": 0})
    return o


# ---------------------------------------------------------------- writer ezdxf

class DxfWriter:
    def __init__(self, units, group, extra_layers, scale=1.0, template=None, space="model", font=None):
        import ezdxf
        if template:
            if Path(template).suffix.lower() != ".dxf":
                raise SystemExit("Backend dxf chỉ nhận template .dxf; template .dwt/.dwg dùng --backend com")
            self.doc = ezdxf.readfile(template)        # thiết lập/khối/layer của template giữ nguyên, thêm TCVN còn thiếu
        else:
            self.doc = ezdxf.new("R2018", setup=False)
        self.values = tcvn_setup.setup_dxf(self.doc, group, extra_layers, scale)
        self.scale = float(scale)
        self.doc.header["$INSUNITS"] = specmod.UNITS.get(units, 4)
        self.msp = self.doc.modelspace() if space == "model" else self.doc.paperspace()
        t = config.tcvn_cad()
        self.text_style = t["text_style"]["ten"]
        self.dim_style = t["dim_style"]["ten"]
        self.text_h = t["text_style"]["kho_chu_mac_dinh"]
        if font:
            st = self.doc.styles.get(self.text_style)
            st.dxf.font = font if font.lower().endswith((".ttf", ".ttc", ".otf", ".shx")) else font + ".ttf"
            st.discard_extended_font_data()

    def _attr(self, e):
        a = {"layer": specmod.layer_of(e)}
        if "color" in e:
            a["color"] = int(e["color"])
        if "linetype" in e:
            a["linetype"] = e["linetype"]
        return a

    def line(self, e):
        self.msp.add_line(e["start"][:2], e["end"][:2], dxfattribs=self._attr(e))

    def polyline(self, e):
        self.msp.add_lwpolyline([p[:2] for p in e["points"]], close=bool(e.get("closed")), dxfattribs=self._attr(e))

    def rectangle(self, e):
        self.msp.add_lwpolyline(specmod.rect_corners(e), close=True, dxfattribs=self._attr(e))

    def circle(self, e):
        self.msp.add_circle(e["center"][:2], float(e["radius"]), dxfattribs=self._attr(e))

    def arc(self, e):
        self.msp.add_arc(e["center"][:2], float(e["radius"]), float(e["start_angle"]), float(e["end_angle"]),
                         dxfattribs=self._attr(e))

    def center_mark(self, e):
        for a, b in center_mark_lines(e):
            self.msp.add_line(a, b, dxfattribs=self._attr(e))

    def text(self, e):
        a = self._attr(e) | {"style": e.get("text_style", self.text_style), "height": float(e.get("height", self.text_h)),
                             "rotation": float(e.get("rotation", 0)), "width": float(e.get("width_factor", 1.0))}
        t = self.msp.add_text(str(e["text"]), dxfattribs=a)
        al = e.get("align", "trai")
        if al in ALIGN_DXF:
            from ezdxf.enums import TextEntityAlignment
            t.set_placement(e["point"][:2], align=getattr(TextEntityAlignment, ALIGN_DXF[al]))
        else:
            t.set_placement(e["point"][:2])

    def mtext(self, e):
        a = self._attr(e) | {"style": e.get("text_style", self.text_style),
                             "char_height": float(e.get("height", self.text_h)), "width": float(e["width"]),
                             "insert": e["point"][:2], "rotation": float(e.get("rotation", 0))}
        self.msp.add_mtext(str(e["text"]), dxfattribs=a)

    def dimension(self, e):
        t = e["type"]
        text, note = dim_text(e, display_value(e))
        a = self._attr(e)
        kw = {"text": text, "dimstyle": self.dim_style, "override": dim_overrides(e), "dxfattribs": a}
        loc = e["text_point"][:2] if "text_point" in e else None
        if t == "linear_dimension":
            d = self.msp.add_linear_dim(base=e["dimline"][:2], p1=e["p1"][:2], p2=e["p2"][:2], location=loc,
                                        angle=float(e.get("angle", 0)), **kw)
        elif t == "aligned_dimension":
            dist = _dist_to_line(e["dimline"], e["p1"], e["p2"])
            d = self.msp.add_aligned_dim(p1=e["p1"][:2], p2=e["p2"][:2], distance=dist, **kw)
            # ezdxf ghi kích thước song song thành kích thước xoay (dimtype 0); AutoCAD AddDimAligned là dimtype 1
            d.dimension.dxf.dimtype = (d.dimension.dxf.dimtype & ~7) | 1
        elif t == "radial_dimension":
            d = self.msp.add_radius_dim(center=e["center"][:2], mpoint=e["chord"][:2], **kw)
        elif t == "diameter_dimension":
            d = self.msp.add_diameter_dim(center=e["center"][:2], mpoint=e["chord"][:2], **kw)
        else:
            d = self.msp.add_angular_dim_3p(base=e["dimline"][:2], center=e["center"][:2], p1=e["p1"][:2],
                                            p2=e["p2"][:2], location=loc, **kw)
        if loc is not None and t in ("radial_dimension", "diameter_dimension"):
            d.user_location_override(loc)
        d.render()
        return note

    # ------------------------------------------------ entity GĐ3 (ezdxf)
    def hatch(self, e):
        h = self.msp.add_hatch(dxfattribs=self._attr(e))
        for loop in e["boundary"]:
            h.paths.add_polyline_path([p[:2] for p in loop], is_closed=True)
        pat = str(e.get("pattern", "ANSI31")).upper()
        if pat == "SOLID":
            h.set_solid_fill()
        else:
            h.set_pattern_fill(pat, scale=float(e.get("pattern_scale", hatch_scale(self.scale))),
                               angle=float(e.get("pattern_angle", 0)))

    def spline(self, e):
        pts = [p[:2] for p in e["points"]]
        if e.get("fit", True):
            s = self.msp.add_spline(fit_points=pts, dxfattribs=self._attr(e))
        else:
            s = self.msp.add_open_spline(pts, dxfattribs=self._attr(e))
        if e.get("closed"):
            s.closed = True

    def ellipse(self, e):
        self.msp.add_ellipse(e["center"][:2], major_axis=e["major_axis"][:2], ratio=float(e["ratio"]),
                             start_param=math.radians(float(e.get("start_angle", 0))),
                             end_param=math.radians(float(e.get("end_angle", 360))), dxfattribs=self._attr(e))

    def _mleader(self, e, content, arrow, size, underline):
        """Có gạch chân: kiểu nối 8 (gạch chân toàn bộ chữ) → chữ nằm trên giá ngang (số vị trí TCVN)."""
        from ezdxf.math import Vec2
        from ezdxf.render import mleader
        pts = [Vec2(p[:2]) for p in e["points"]]
        last = pts[-1]
        ml = self.msp.add_multileader_mtext("Standard", dxfattribs=self._attr(e))
        ml.set_content(content, char_height=size, style=self.text_style)
        ml.set_arrow_properties(name=arrow, size=self.values["dimasz"] * self.scale)
        gap = self.values["dimgap"] * self.scale
        ml.set_connection_properties(landing_gap=gap, dogleg_length=max(float(e.get("gia", 0.0)) * self.scale, 1e-6))
        conn = mleader.HorizontalConnection.bottom_of_top_line_underline_all if underline else             mleader.HorizontalConnection.middle_of_text
        ml.set_connection_types(left=conn, right=conn)
        # như AutoCAD (AddMLeader): mép trái chữ tại điểm cuối; giá đi từ trái sang thì chữ nằm sau giá,
        # đi từ phải sang thì chữ nằm trên chính giá
        top = last.y + (size + gap if underline else size / 2)
        ml.add_leader_line(mleader.ConnectionSide.left, pts[:-1] + [last])
        ml.build(insert=Vec2(last.x, top))

    def mleader(self, e):
        arrow = {"mui_ten": ARROW_BLOCK, "cham": "DOTSMALL", "khong": "NONE"}[e.get("dau", "mui_ten")]
        self._mleader(e, str(e["text"]), arrow, float(e.get("height", self.text_h)) * self.scale, bool(e.get("gach")))

    def balloon(self, e):
        arrow = {"cham": "DOTSMALL", "mui_ten": ARROW_BLOCK}[e.get("dau", "cham")]
        self._mleader(e, str(e["number"]), arrow, float(e.get("height", BALLOON_H)) * self.scale, True)

    def roughness(self, e):
        from lib import ky_hieu
        k = self.text_h * self.scale
        name = ky_hieu.ensure_nham_dxf(self.doc, e.get("kieu", "cat_got"), self.text_style, specmod.layer_of(e))
        ref = self.msp.add_blockref(name, e["point"][:2], dxfattribs=self._attr(e) | {
            "xscale": k, "yscale": k, "rotation": float(e.get("rotation", 0))})
        ref.add_auto_attribs({"RA": str(e.get("value", ""))})
        if e.get("chung"):
            # nhám chung góc trên phải: "6,3 (√)" – block ngoặc cùng gốc, cùng tỷ lệ với ký hiệu chính
            ngoac = ky_hieu.ensure_nham_ngoac_dxf(self.doc, specmod.layer_of(e))
            self.msp.add_blockref(ngoac, e["point"][:2], dxfattribs=self._attr(e) | {
                "xscale": k, "yscale": k, "rotation": float(e.get("rotation", 0))})

    def gdt(self, e):
        from lib import ky_hieu
        self.msp.new_entity("TOLERANCE", dxfattribs=self._attr(e) | {
            "content": ky_hieu.gdt_content(e["frames"]), "insert": tuple(e["point"][:2]) + (0.0,),
            "dimstyle": self.dim_style})
        if e.get("leader"):
            self.msp.add_leader([tuple(p[:2]) for p in e["leader"]], dimstyle=self.dim_style, dxfattribs=self._attr(e))

    def khung(self, kh, scale, values):
        from lib import khung
        return khung.insert_dxf(self.msp, kh["kho"], kh["mau"], tuple(kh["goc"][:2]), scale, values, self.text_style,
                                kh.get("mac_dinh", True))

    # ------------------------------------------------ block tùy ý (GĐ7)
    def _ensure_block(self, name):
        if name in self.doc.blocks:
            return
        b = self.blocks.get(name)
        if b is None:
            raise ValueError(f"block {name!r} không có trong spec.blocks")
        blk = self.doc.blocks.new(name, base_point=tuple(b.get("base", [0, 0])[:2]))
        old, self.msp = self.msp, blk
        try:
            for e in b.get("entities", []):
                draw_entity(self, e, self.rep, self.meta, self.scale)
            for a in b.get("attdefs", []):
                d = blk.add_attdef(a["tag"], tuple(a.get("point", [0, 0])[:2]),
                                   dxfattribs={"height": float(a.get("height", self.text_h)), "style": self.text_style,
                                               "layer": a.get("layer", "Chu"), "prompt": a.get("prompt", a["tag"])})
                d.dxf.text = str(a.get("default", ""))
        finally:
            self.msp = old

    def insert(self, e):
        self._ensure_block(e["name"])
        sx, sy = _scale_xy(e)
        ref = self.msp.add_blockref(e["name"], e["point"][:2], dxfattribs=self._attr(e) | {
            "xscale": sx, "yscale": sy, "rotation": float(e.get("rotation", 0))})
        if self.doc.blocks.get(e["name"]).query("ATTDEF"):
            ref.add_auto_attribs({k: str(v) for k, v in (e.get("attribs") or {}).items()})

    def solid3d(self, e):
        self.rep.warn(f"solid3d:{e.get('id', '?')}", "backend dxf (ezdxf) không tạo được khối ACIS: bỏ qua – vẽ lại bằng "
                      "--backend com hoặc spec_to_lisp.py")
        return "bo_qua"

    def save(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.doc.saveas(path)
        return Path(path)


def _scale_xy(e):
    s = e.get("scale", 1.0)
    if isinstance(s, (list, tuple)):
        return float(s[0]), float(s[1] if len(s) > 1 else s[0])
    return float(s), float(s)


def center_mark_lines(e):
    """Hai đường tâm cắt nhau; size = tổng chiều dài mỗi đường (mặc định 2·r + 2·3 mm nếu có radius)."""
    cx, cy = e["center"][:2]
    size = float(e.get("size") or (2 * float(e.get("radius", 5)) + 6))
    h = size / 2
    return [((cx - h, cy), (cx + h, cy)), ((cx, cy - h), (cx, cy + h))]


# ---------------------------------------------------------------- writer AutoCAD COM

class ComWriter:
    def __init__(self, session, units, group, extra_layers, scale=1.0, template=None, space="model", font=None):
        from lib import acad_link
        self.al = acad_link
        self.session = session
        self.doc = session.new_document(str(Path(template).resolve()) if template else "")
        self.values, self.warnings = tcvn_setup.setup_com(self.doc, group, extra_layers, scale)
        self.scale = float(scale)
        self.dim_style = config.tcvn_cad()["dim_style"]["ten"]
        acad_link.set_var(self.doc, "INSUNITS", specmod.UNITS.get(units, 4))
        self.ms = self.doc.ModelSpace if space == "model" else self.doc.PaperSpace
        if font:
            st = self.doc.TextStyles.Item(config.tcvn_cad()["text_style"]["ten"])
            if font.lower().endswith((".ttf", ".ttc", ".otf", ".shx")):
                st.fontFile = font
            else:
                st.SetFont(font, False, False, 0, 34)
        t = config.tcvn_cad()
        self.text_style = t["text_style"]["ten"]
        self.text_h = t["text_style"]["kho_chu_mac_dinh"]

    def _props(self, obj, e):
        obj.Layer = specmod.layer_of(e)
        if "color" in e:
            obj.color = int(e["color"])
        if "linetype" in e:
            obj.Linetype = e["linetype"]
        return obj

    def _call(self, fn):
        return self.al.com_retry(fn)

    def line(self, e):
        P = self.al.point
        self._props(self._call(lambda: self.ms.AddLine(P(e["start"]), P(e["end"]))), e)

    def _lwpoly(self, pts, closed, e):
        flat = [c for p in pts for c in p[:2]]
        obj = self._call(lambda: self.ms.AddLightWeightPolyline(self.al.doubles(flat)))
        obj.Closed = closed
        self._props(obj, e)

    def polyline(self, e):
        self._lwpoly(e["points"], bool(e.get("closed")), e)

    def rectangle(self, e):
        self._lwpoly(specmod.rect_corners(e), True, e)

    def circle(self, e):
        self._props(self._call(lambda: self.ms.AddCircle(self.al.point(e["center"]), float(e["radius"]))), e)

    def arc(self, e):
        self._props(self._call(lambda: self.ms.AddArc(self.al.point(e["center"]), float(e["radius"]),
                                                      math.radians(float(e["start_angle"])),
                                                      math.radians(float(e["end_angle"])))), e)

    def center_mark(self, e):
        P = self.al.point
        for a, b in center_mark_lines(e):
            self._props(self._call(lambda a=a, b=b: self.ms.AddLine(P(a), P(b))), e)

    def text(self, e):
        obj = self._call(lambda: self.ms.AddText(str(e["text"]), self.al.point(e["point"]),
                                                 float(e.get("height", self.text_h))))
        obj.StyleName = e.get("text_style", self.text_style)
        if "rotation" in e:
            obj.Rotation = math.radians(float(e["rotation"]))
        if "width_factor" in e:
            obj.ScaleFactor = float(e["width_factor"])
        al = e.get("align", "trai")
        if al in ALIGN_COM:
            obj.Alignment = ALIGN_COM[al]
            obj.TextAlignmentPoint = self.al.point(e["point"])
        self._props(obj, e)

    def mtext(self, e):
        obj = self._call(lambda: self.ms.AddMText(self.al.point(e["point"]), float(e["width"]), str(e["text"])))
        obj.StyleName = e.get("text_style", self.text_style)
        obj.Height = float(e.get("height", self.text_h))
        if "rotation" in e:
            obj.Rotation = math.radians(float(e["rotation"]))
        self._props(obj, e)

    def dimension(self, e):
        P = self.al.point
        t = e["type"]
        text, note = dim_text(e, display_value(e))
        if t == "linear_dimension":
            obj = self._call(lambda: self.ms.AddDimRotated(P(e["p1"]), P(e["p2"]), P(e["dimline"]),
                                                           math.radians(float(e.get("angle", 0)))))
        elif t == "aligned_dimension":
            obj = self._call(lambda: self.ms.AddDimAligned(P(e["p1"]), P(e["p2"]), P(e["dimline"])))
        elif t == "radial_dimension":
            obj = self._call(lambda: self.ms.AddDimRadial(P(e["center"]), P(e["chord"]),
                                                          float(e.get("leader", 0))))
        elif t == "diameter_dimension":
            cx, cy = e["center"][:2]
            far = (2 * cx - e["chord"][0], 2 * cy - e["chord"][1])
            # AutoCAD đặt chữ phía điểm thứ nhất; ezdxf (add_diameter_dim mpoint=chord) đặt chữ phía đối diện chord.
            # Quy ước spec theo ezdxf (W1, W5, mẫu đều viết theo nó) → truyền điểm đối diện trước (kịch bản tối ưu
            # 10/12/2026: tam_de_td01 qua AutoCAD có chữ "4 lỗ Ø11" ra ngoài khung, bản DXF thì không)
            obj = self._call(lambda: self.ms.AddDimDiametric(P(far), P(e["chord"]), float(e.get("leader", 0))))
        else:
            obj = self._call(lambda: self.ms.AddDimAngular(P(e["center"]), P(e["p1"]), P(e["p2"]),
                                                           P(e["dimline"])))
        if text != "<>":
            obj.TextOverride = text
        if "measure_factor" in e and t != "angular_dimension":
            obj.LinearScaleFactor = float(e["measure_factor"])
        for k in e.get("suppress", []):
            setattr(obj, SUPPRESS_VARS[k][1], True)
        tl = e.get("tolerance")
        if tl:
            up, lo = float(tl.get("upper", 0)), float(tl.get("lower", 0))
            obj.ToleranceDisplay = 1 if abs(up + lo) < 1e-12 else 2     # acTolSymmetrical | acTolDeviation
            obj.ToleranceUpperLimit = up
            obj.ToleranceLowerLimit = -lo
            obj.ToleranceHeightScale = 0.7
            obj.TolerancePrecision = 3                  # như backend dxf (dimtdec 3, dimtzin 8): -0,021 và 0,
            obj.ToleranceSuppressTrailingZeros = True   # không phải -0,0210 và 0,0000
        if e.get("round_to"):
            obj.RoundDistance = float(e["round_to"])
        if "decimals" in e:
            if t == "angular_dimension":
                obj.TextPrecision = int(e["decimals"])
            else:
                obj.PrimaryUnitsPrecision = int(e["decimals"])
            obj.SuppressTrailingZeros = False
        if "text_point" in e:
            obj.TextPosition = P(e["text_point"])
        self._props(obj, e)
        return note

    # ------------------------------------------------ entity GĐ3 (COM)
    def hatch(self, e):
        P = self.al
        pat = str(e.get("pattern", "ANSI31")).upper()
        h = self._call(lambda: self.ms.AddHatch(1 if pat == "SOLID" else 0, pat, False))
        for i, loop in enumerate(e["boundary"]):
            flat = [c for p in loop for c in p[:2]]
            pl = self._call(lambda: self.ms.AddLightWeightPolyline(P.doubles(flat)))
            pl.Closed = True
            objs = P.object_array([pl])
            (h.AppendOuterLoop if i == 0 else h.AppendInnerLoop)(objs)
            pl.Delete()
        if pat != "SOLID":
            h.PatternScale = float(e.get("pattern_scale", hatch_scale(self.scale)))
            h.PatternAngle = math.radians(float(e.get("pattern_angle", 0)))
        h.Evaluate()
        self._props(h, e)

    def spline(self, e):
        P = self.al
        pts = [c for p in e["points"] for c in (list(p[:2]) + [0.0])]
        zero = P.point((0, 0))
        s = self._call(lambda: self.ms.AddSpline(P.doubles(pts), zero, zero))
        self._props(s, e)

    def ellipse(self, e):
        P = self.al
        el = self._call(lambda: self.ms.AddEllipse(P.point(e["center"]), P.point(e["major_axis"]), float(e["ratio"])))
        if "start_angle" in e or "end_angle" in e:
            el.StartAngle = math.radians(float(e.get("start_angle", 0)))
            el.EndAngle = math.radians(float(e.get("end_angle", 360)))
        self._props(el, e)

    def _mleader(self, e, content, arrow_type, size, underline):
        P = self.al
        pts = [c for p in e["points"] for c in (list(p[:2]) + [0.0])]
        res = self._call(lambda: self.ms.AddMLeader(P.doubles(pts), 0))
        ml = res[0] if isinstance(res, tuple) else res
        ml.TextString = content
        ml.TextStyleName = self.text_style
        ml.TextHeight = size
        ml.ArrowheadSize = self.values["dimasz"] * self.scale
        if arrow_type == "block":
            ml.ArrowheadBlock = ARROW_BLOCK
        else:
            ml.ArrowheadType = arrow_type
        ml.LandingGap = self.values["dimgap"] * self.scale
        ml.DoglegLength = float(e.get("gia", 0.0)) * self.scale
        if underline:
            for prop in ("TextLeftAttachmentType", "TextRightAttachmentType"):
                setattr(ml, prop, 8)            # gạch chân toàn bộ chữ = giá (5 không tác dụng với chữ 1 dòng)
            ml.LandingGap = 0.0                 # [tồn tại] AutoCAD vẫn vẽ gạch chân cách giá ≈ 1 mm (vạch đôi)
        self._props(ml, e)

    def mleader(self, e):
        arrow = {"mui_ten": "block", "cham": 11, "khong": 19}[e.get("dau", "mui_ten")]    # acArrowDotSmall / None
        self._mleader(e, str(e["text"]), arrow, float(e.get("height", self.text_h)) * self.scale, bool(e.get("gach")))

    def balloon(self, e):
        arrow = {"cham": 11, "mui_ten": "block"}[e.get("dau", "cham")]
        self._mleader(e, str(e["number"]), arrow, float(e.get("height", BALLOON_H)) * self.scale, True)

    def _nham_ref(self, name, pt, k, rot, value, e):
        r = self._call(lambda: self.ms.InsertBlock(self.al.point(pt), name, k, k, k, math.radians(rot)))
        for att in r.GetAttributes():
            att.TextString = value
        self._props(r, e)

    def roughness(self, e):
        from lib import ky_hieu
        k = self.text_h * self.scale
        name = ky_hieu.ensure_nham_com(self.doc, e.get("kieu", "cat_got"), self.text_style, specmod.layer_of(e))
        self._nham_ref(name, e["point"], k, float(e.get("rotation", 0)), str(e.get("value", "")), e)
        if e.get("chung"):
            ngoac = ky_hieu.ensure_nham_ngoac_com(self.doc, specmod.layer_of(e))
            self._nham_ref(ngoac, e["point"], k, float(e.get("rotation", 0)), "", e)

    def gdt(self, e):
        from lib import ky_hieu
        P = self.al
        tol = self._call(lambda: self.ms.AddTolerance(ky_hieu.gdt_content(e["frames"]), P.point(e["point"]),
                                                      P.point((1, 0))))
        tol.StyleName = self.dim_style
        self._props(tol, e)
        if e.get("leader"):
            pts = [c for p in e["leader"] for c in (list(p[:2]) + [0.0])]
            ld = self._call(lambda: self.ms.AddLeader(P.doubles(pts), None, 2))      # acLineWithArrow
            ld.StyleName = self.dim_style
            self._props(ld, e)

    def khung(self, kh, scale, values):
        from lib import khung
        return khung.insert_com(self.doc, kh["kho"], kh["mau"], tuple(kh["goc"][:2]), scale, values, self.text_style,
                                kh.get("mac_dinh", True))

    # ------------------------------------------------ block tùy ý, khối 3D (GĐ7)
    def _ensure_block(self, name):
        try:
            self.doc.Blocks.Item(name)
            return
        except Exception:
            pass
        b = self.blocks.get(name)
        if b is None:
            raise ValueError(f"block {name!r} không có trong spec.blocks")
        blk = self._call(lambda: self.doc.Blocks.Add(self.al.point(b.get("base", [0, 0])), name))
        old, self.ms = self.ms, blk
        try:
            for e in b.get("entities", []):
                draw_entity(self, e, self.rep, self.meta, self.scale)
            for a in b.get("attdefs", []):
                d = blk.AddAttribute(float(a.get("height", self.text_h)), 0, a.get("prompt", a["tag"]),
                                     self.al.point(a.get("point", [0, 0])), a["tag"], str(a.get("default", "")))
                d.StyleName = self.text_style
                d.Layer = a.get("layer", "Chu")
        finally:
            self.ms = old

    def insert(self, e):
        self._ensure_block(e["name"])
        sx, sy = _scale_xy(e)
        ref = self._call(lambda: self.ms.InsertBlock(self.al.point(e["point"]), e["name"], sx, sy, 1.0,
                                                     math.radians(float(e.get("rotation", 0)))))
        vals = {k: str(v) for k, v in (e.get("attribs") or {}).items()}
        if ref.HasAttributes:
            for att in ref.GetAttributes():
                if att.TagString in vals:
                    att.TextString = vals[att.TagString]
        self._props(ref, e)

    def _profile(self, e):
        """Biên dạng kín của solid3d → (đối tượng tạm, region)."""
        bd = e["bien_dang"]
        if "ref" in bd:
            src = self.by_id.get(bd["ref"])
            if src is None:
                raise ValueError(f"solid3d {e.get('id')}: không có entity {bd['ref']!r}")
            bd = src
        if bd.get("type") == "circle" or ("center" in bd and "radius" in bd):
            obj = self._call(lambda: self.ms.AddCircle(self.al.point(bd["center"]), float(bd["radius"])))
        else:
            pts = specmod.rect_corners(bd) if bd.get("type") == "rectangle" else bd["points"]
            flat = [c for p in pts for c in p[:2]]
            obj = self._call(lambda: self.ms.AddLightWeightPolyline(self.al.doubles(flat)))
            obj.Closed = True
        regs = self._call(lambda: self.ms.AddRegion(self.al.object_array([obj])))
        return obj, regs[0]

    def solid3d(self, e):
        obj, reg = self._profile(e)
        try:
            if e["op"] == "dun":
                sol = self._call(lambda: self.ms.AddExtrudedSolid(reg, float(e["chieu_cao"]),
                                                                  math.radians(float(e.get("goc_vat", 0)))))
            else:
                (x0, y0), (x1, y1) = (p[:2] for p in e["truc"])
                sol = self._call(lambda: self.ms.AddRevolvedSolid(reg, self.al.point((x0, y0)),
                                                                  self.al.point((x1 - x0, y1 - y0)),
                                                                  math.radians(float(e.get("goc", 360)))))
        finally:
            for o in (reg, obj):
                try:
                    o.Delete()
                except Exception:
                    pass
        z = float(e.get("z", 0))
        if z:
            sol.Move(self.al.point((0, 0, 0)), self.al.point((0, 0, z)))
        self._props(sol, e)
        self.solids[e.get("id", f"#{len(self.solids)}")] = sol
        bo = e.get("boolean")
        if bo:
            target = self.solids.get(bo["voi"])
            if target is None:
                raise ValueError(f"solid3d {e.get('id')}: chưa có khối {bo['voi']!r} (phải đứng trước)")
            target.Boolean({"cong": 0, "giao": 1, "tru": 2}[bo["phep"]], sol)     # acUnion, acIntersection, acSubtraction
            self.solids.pop(e.get("id"), None)

    def save(self, path):
        return self.session.save_as(self.doc, path)


# ---------------------------------------------------------------- điều phối

def draw_entity(writer, e, rep, meta, scale, omit=frozenset(), tag=None):
    """Vẽ một entity (dùng chung cho model space và định nghĩa block). Trả True nếu đã vẽ."""
    t = e["type"]
    tag = tag or e.get("id") or "?"
    if t in omit:
        return False
    if t == "parts_list":
        for sub in expand_parts_list(e, meta, scale):
            getattr(writer, sub["type"])(sub)
        return True
    if t == "table":
        for sub in expand_table(e, text="text" not in omit):
            getattr(writer, sub["type"])(sub)
        return True
    if t.endswith("_dimension"):
        note = writer.dimension(e)
        if note:
            rep.warn(f"chu_kich_thuoc:{tag}", note)
        return True
    return getattr(writer, t)(e) != "bo_qua"


def render(spec, writer, rep):
    omit = set(spec.get("validation", {}).get("forbidden_entity_types", []))
    if spec["metadata"].get("profile") == "geometry-only":
        omit |= specmod.ANNOTATION_TYPES
    made, skipped = Counter(), Counter()
    meta = spec["metadata"]
    scale = float(meta.get("drawing_scale", 1.0))
    writer.blocks, writer.rep, writer.meta = spec.get("blocks") or {}, rep, meta
    writer.by_id = {e["id"]: e for e in spec["entities"] if e.get("id")}
    writer.solids = {}
    for i, e in enumerate(spec["entities"]):
        t = e["type"]
        if draw_entity(writer, e, rep, meta, scale, omit, e.get("id") or f"#{i}"):
            made[t] += 1
        else:
            skipped[t] += 1
    rep.metrics.update({"da_ve": dict(made), "bo_qua": dict(skipped), "tong_da_ve": sum(made.values())})
    if writer.solids:
        vols = {}
        for k, sol in writer.solids.items():
            try:
                vols[k] = round(sol.Volume, 4)
            except Exception:
                vols[k] = None
        rep.metrics["the_tich_khoi"] = vols
        for e in spec["entities"]:
            want = e.get("the_tich_mong_doi") if e["type"] == "solid3d" else None
            if want is not None and e.get("id") in vols and vols[e["id"]] is not None:
                dev = abs(vols[e["id"]] - float(want))
                rep.check(f"the_tich:{e['id']}", dev <= max(1e-6 * float(want), 1e-3),
                          f"thể tích {vols[e['id']]:.4f}, mong đợi {float(want):.4f} (lệch {dev:.4g})")
    frames = []
    for kh in specmod.khung_list(meta):
        from lib import khung
        vals = khung.values_from_title(meta.get("title_block"), kh["mau"])
        vals.update({k: str(v) for k, v in (kh.get("thuoc_tinh") or {}).items()})
        info = writer.khung(kh, scale, vals)
        info["thuoc_tinh"] = vals
        frames.append(info)
    if frames:
        rep.metrics["khung"] = frames[0] if len(frames) == 1 else frames


def expand_table(e, text=True):
    """table (spec v2): origin = góc dưới-trái, cột trái → phải, hàng trên → dưới; cells[hàng][cột].
    Nét kẻ trên layer của bảng (mặc định Net manh), chữ trên layer Chu, căn trái giữa ô."""
    x0, y0 = e["origin"][:2]
    ws = [float(v) for v in e["col_widths"]]
    hs = [float(v) for v in e["row_heights"]]
    W, H = sum(ws), sum(hs)
    lay = e.get("layer", "Net manh")
    out = []
    xs = [x0 + sum(ws[:i]) for i in range(len(ws) + 1)]
    ys = [y0 + H - sum(hs[:i]) for i in range(len(hs) + 1)]
    for x in xs:
        out.append({"type": "line", "layer": lay, "start": [x, y0], "end": [x, y0 + H]})
    for y in ys:
        out.append({"type": "line", "layer": lay, "start": [x0, y], "end": [x0 + W, y]})
    if text and e.get("draw_cell_text", True):
        h = float(e.get("text_height", 3.5))
        pad = float(e.get("text_padding", 2.0))
        for r, row in enumerate(e.get("cells", [])[:len(hs)]):
            yc = ys[r] - hs[r] / 2
            for c, val in enumerate(row[:len(ws)]):
                if val in (None, ""):
                    continue
                out.append({"type": "text", "layer": e.get("text_layer", "Chu"), "text": str(val),
                            "point": [xs[c] + pad, yc], "height": h, "align": "trai_giua"})
    return out


def expand_parts_list(e, meta, scale):
    """parts_list → line/text. vi_tri 'tren_khung_ten' (mặc định): sát trên khung tên của khung đầu tiên."""
    from lib import bang_ke, khung
    kh = specmod.khung_of(meta)
    if e.get("vi_tri", "tren_khung_ten") == "tren_khung_ten" and kh is not None:
        info = khung.frame_info(kh["kho"], kh["mau"], tuple(kh["goc"][:2]), scale)
    else:
        x, y = e.get("point", [0.0, 0.0])[:2]          # góc dưới-phải của bảng
        info = {"khung_ten": [x, y, x, y]}
    ents, _ = bang_ke.tren_ban_ve(e["rows"], info, scale)
    return ents


def run(spec_path, out=None, backend="dxf", group=None, dry_run=False, attach=False, version=None, report_path=None,
        session=None, preview=False, geometry_only=False, omit=(), space="model", template=None, font=None,
        params=None, mark_review=False):
    """session: ComSession đang mở để tái dùng (không có thì tự mở phiên riêng khi cần AutoCAD).
    preview: ghi thêm ảnh xem trước <out>.xem_truoc.png (khổ theo khung).
    geometry_only / omit: bỏ chữ-kích thước-ghi chú / bỏ các loại entity chỉ định (ghi vào báo cáo).
    space: 'model' | 'paper'. template: .dxf (backend dxf) hoặc .dwt/.dwg (backend com). font: thay font kiểu TCVN.
    mark_review: chép entity tin cậy thấp/suy đoán sang layer Gia dinh (đỏ, không in) để duyệt trong AutoCAD."""
    spec = specmod.load(spec_path, params)
    dropped = Counter()
    if geometry_only or omit:
        kill = set(omit) | (specmod.ANNOTATION_TYPES if geometry_only else set())
        keep = []
        for e in spec["entities"]:
            if e.get("type") in kill:
                dropped[e["type"]] += 1
                continue
            if geometry_only and e.get("type") == "table":
                e["draw_cell_text"] = False
            keep.append(e)
        spec["entities"] = keep
    rep = specmod.validate(spec, spec_path=spec_path)
    rep.tool = "stv.draw_spec"
    meta = spec["metadata"]
    grp = config.line_group(meta.get("kho_giay"), group or meta.get("nhom_net"))
    rep.metrics["nhom_net"] = grp
    rep.metrics["thiet_lap"] = tcvn_setup.style_values(grp)
    if rep.status in ("fail", "blocked") or dry_run:
        if dry_run and rep.status not in ("fail", "blocked"):
            rep.next_actions.append("Spec hợp lệ; chạy lại không có --dry-run để vẽ.")
        if report_path:
            rep.write(report_path)
        return rep
    if not out:
        raise SystemExit("Cần --out khi không dùng --dry-run")
    if mark_review:
        marks = specmod.marked_copies(spec)
        spec["entities"] = spec["entities"] + marks
        rep.check("danh_dau_suy_doan", True, f"{len(marks)} entity tin cậy thấp/suy đoán được chép sang layer "
                  f"{specmod.MARK_LAYER} (đỏ, không in) – xóa layer này sau khi duyệt", "thong_tin")
    out = Path(out)
    units = meta.get("units", "mm")
    extra = spec.get("layers", [])
    kn = config.tcvn_cad()["dim_style"]["_kn"] + [config.tcvn_cad()["ltscale"]["_kn"]]
    rep.assumptions.extend(kn)
    scale = float(meta.get("drawing_scale", 1.0))
    rep.metrics["drawing_scale"] = scale
    if geometry_only or omit:
        rep.check("bo_entity", False, f"chỉ hình học: {geometry_only}; bỏ theo yêu cầu: {dict(dropped)}", "thong_tin")
        rep.metrics["bo_theo_yeu_cau"] = dict(dropped)
    if space != "model":
        rep.check("khong_gian", True, "vẽ vào paper space (layout đầu tiên)", "thong_tin")
    if font:
        rep.warn("font_rieng", f"kiểu chữ TCVN dùng font '{font}' thay Arial nghiêng (theo yêu cầu, ví dụ chữ CJK)")
    if backend == "dxf":
        w = DxfWriter(units, grp, extra, scale, template, space, font)
        render(spec, w, rep)
        if out.suffix.lower() == ".dwg":
            dxf = w.save(out.with_suffix(".dxf"))
            with _session(session, version, attach) as s:
                s.convert(dxf, out)
            rep.metrics["dxf_trung_gian"] = str(dxf)
        else:
            w.save(out)
        _frame_fit(w.doc, rep)
        if preview:
            _preview(w.doc, out, rep)
    elif backend == "com":
        with _session(session, version, attach) as s:
            w = ComWriter(s, units, grp, extra, scale, template, space, font)
            for msg in w.warnings:
                rep.warn("thiet_lap_tcvn", msg)
            render(spec, w, rep)
            w.save(out)
            s.close_doc(w.doc)
            if preview or spec["metadata"].get("khung"):
                from lib import dwg_doc
                doc = dwg_doc.load(out, s)[0]
                _frame_fit(doc, rep)
                if preview:
                    _preview(doc, out, rep)
    else:
        raise SystemExit(f"backend chưa hỗ trợ: {backend} (MCP sẽ thêm khi có danh sách tool nodal-acad)")
    rep.check("file_ra", out.is_file() and out.stat().st_size > 0, f"{out}")
    rep.metrics["file_ra"] = str(out)
    if report_path:
        rep.write(report_path)
    return rep


def _frame_fit(doc, rep):
    from lib import tcvn_audit
    try:
        fit = tcvn_audit.check_frame_fit(doc, rep)
    except Exception as exc:
        rep.check("trong_khung", False, f"không kiểm được hình trong khung: {exc}", "canh_bao")
        return
    if fit and fit["ngoai"]:
        rep.next_actions.append("Hình ra ngoài khung: tăng metadata.drawing_scale (vd drawing_scale '=k' rồi "
                                "--param k=2 → 1:2) hoặc chọn khổ lớn hơn, rồi vẽ lại.")


def _preview(doc, out, rep):
    from lib import preview as pv
    try:
        info = pv.render(doc, png=Path(out).with_name(Path(out).stem + ".xem_truoc.png"))
        rep.metrics["xem_truoc"] = info["png"]
    except Exception as exc:          # ảnh xem trước không được làm hỏng kết quả vẽ
        rep.check("xem_truoc", False, f"không tạo được ảnh xem trước: {exc}", "thong_tin")


def _session(session, version, attach):
    """Phiên được truyền vào thì dùng lại (không đóng); không có thì mở phiên riêng và tự đóng."""
    from contextlib import nullcontext
    if session is not None:
        return nullcontext(session)
    from lib.acad_link import ComSession
    return ComSession(version=version, attach=attach)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Vẽ spec stv.dwg/1.0 thành DXF/DWG chuẩn TCVN.")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", help="File .dxf hoặc .dwg")
    ap.add_argument("--backend", choices=["dxf", "com"], default="dxf")
    ap.add_argument("--nhom-net", choices=["0.5", "0.7"], help="Mặc định theo metadata.kho_giay")
    ap.add_argument("--version", help="Phiên bản AutoCAD trong config (vd 2027, 2020)")
    ap.add_argument("--attach", action="store_true", help="Gắn vào phiên AutoCAD đang mở thay vì mở phiên riêng")
    ap.add_argument("--dry-run", action="store_true", help="Chỉ kiểm spec và in thiết lập, không vẽ")
    ap.add_argument("--report")
    ap.add_argument("--khong-xem-truoc", action="store_true", help="Không ghi ảnh <out>.xem_truoc.png")
    ap.add_argument("--chi-hinh-hoc", action="store_true", help="Chỉ hình học: bỏ chữ, kích thước, ghi chú, ký hiệu")
    ap.add_argument("--bo", default="", help="Bỏ các loại entity, cách nhau dấu phẩy (vd hatch,center_mark)")
    ap.add_argument("--khong-gian", choices=["model", "paper"], default="model")
    ap.add_argument("--template", help=".dxf (backend dxf) hoặc .dwt/.dwg (backend com)")
    ap.add_argument("--font", help="Font thay Arial nghiêng cho kiểu chữ TCVN (file .ttf hoặc tên typeface)")
    ap.add_argument("--ghi-de", action="store_true", help="Cho ghi đè file đích đã có")
    ap.add_argument("--danh-dau-suy-doan", action="store_true",
                    help="Chép entity confidence < 0,6 hoặc evidence inferred/unreadable sang layer Gia dinh (không in)")
    ap.add_argument("--param", action="append", default=[], metavar="TEN=GIA_TRI",
                    help="Đổi tham số trong khối params (lặp lại được), vd --param L=200")
    a = ap.parse_args(argv)
    params = {}
    for kv in a.param:
        k, _, v = kv.partition("=")
        if not k or not v:
            raise SystemExit(f"--param cần dạng TEN=GIA_TRI: {kv!r}")
        params[k.strip()] = v.strip() if v.strip().startswith("=") else float(v.replace(",", "."))
    if a.out and not a.dry_run and Path(a.out).exists() and not a.ghi_de:
        import time
        o = Path(a.out)
        a.out = str(o.with_name(f"{o.stem}_{time.strftime('%Y%m%d_%H%M%S')}{o.suffix}"))
        print(f"Đích đã có – ghi sang {a.out} (dùng --ghi-de để ghi đè)")
    rep = run(a.spec, a.out, a.backend, a.nhom_net, a.dry_run, a.attach, a.version, a.report,
              preview=not a.khong_xem_truoc, geometry_only=a.chi_hinh_hoc,
              omit=[t.strip() for t in a.bo.split(",") if t.strip()], space=a.khong_gian, template=a.template,
              font=a.font, params=params or None, mark_review=a.danh_dau_suy_doan)
    if a.out and not a.dry_run and rep.status not in ("fail", "blocked"):
        from lib.report import manifest
        o = Path(a.out)
        manifest(o.with_name(o.stem + ".manifest.json"), [rep],
                 {"spec": a.spec, "ban_ve": a.out, "dxf_trung_gian": rep.metrics.get("dxf_trung_gian"),
                  "xem_truoc": rep.metrics.get("xem_truoc"), "bao_cao": a.report},
                 units=specmod.load(a.spec)["metadata"].get("units"))
    print(rep.summary())
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
