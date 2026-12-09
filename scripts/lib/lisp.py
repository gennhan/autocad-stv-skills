# -*- coding: utf-8 -*-
"""Sinh AutoLISP từ spec stv.dwg/1.0 (GĐ7, kế thừa yêu cầu "mã nguồn kiểm tra được" của repo tham khảo).

File .lsp gồm:
1. Khối tham số `(setq p:_l 160.0) ; L` – sửa rồi gõ lại lệnh STV_VE để vẽ kích thước mới.
2. `stv:setup`: layer/linetype/lineweight, kiểu chữ TCVN (Arial nghiêng), block mũi tên, dimstyle TCVN – như
   tcvn_setup.setup_com.
3. Block tĩnh (khung, khung tên, nhám, mũi tên) dựng bằng entmake từ chính định nghĩa ezdxf của skill.
4. Block của spec (spec.blocks) và mọi entity hình học: tọa độ là biểu thức LISP của tham số (giữ tính tham số).
5. Lệnh `C:STV_VE`.
Ký hiệu (nhám, khung tên, bảng kê, bảng) đặt theo vị trí tham số; chữ kích thước ghi đè (nếu có) là chuỗi tĩnh.
Chữ không phải ASCII ghi dạng \\U+XXXX để không phụ thuộc bảng mã khi AutoCAD đọc .lsp."""
import math

from . import bieu_thuc as bt
from . import config, khung, ky_hieu, tcvn_setup
from . import spec as specmod

ALIGN_COM = {"trai_giua": 9, "giua": 10, "phai_giua": 11}
SUPPRESS = {"ext1": "ExtLine1Suppress", "ext2": "ExtLine2Suppress", "dim1": "DimLine1Suppress",
            "dim2": "DimLine2Suppress"}


def s_(text):
    """Chuỗi LISP: \\ → \\\\, " → \\", ký tự ngoài ASCII → \\U+XXXX (mã điều khiển chữ của AutoCAD)."""
    out = []
    for ch in str(text):
        o = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif o > 126:
            out.append("\\\\U+%04X" % o if o <= 0xFFFF else "?")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def V(v):
    return bt.to_lisp(v)


def P(pt, z=None):
    zz = V(z) if z is not None else (V(pt[2]) if len(pt) > 2 else "0.0")
    return f"(list {V(pt[0])} {V(pt[1])} {zz})"


def RAD(v):
    return f"(* {V(v)} (/ pi 180.0))"


def _flat(pts):
    return "(list " + " ".join(f"{V(p[0])} {V(p[1])}" for p in pts) + ")"


def _flat3(pts):
    return "(list " + " ".join(f"{V(p[0])} {V(p[1])} 0.0" for p in pts) + ")"


class Gen:
    def __init__(self, raw, res, dxf_doc):
        self.raw, self.res, self.doc = raw, res, dxf_doc
        t = config.tcvn_cad()
        self.ts, self.ds = t["text_style"]["ten"], t["dim_style"]["ten"]
        self.text_h = t["text_style"]["kho_chu_mac_dinh"]
        self.scale = float(res["metadata"].get("drawing_scale", 1.0))
        self.values = None
        self.notes = []
        self.n = 0

    def var(self):
        self.n += 1
        return f"o{self.n}"

    # ------------------------------------------------ chung
    def put(self, obj, e, default_layer=None):
        lay = e.get("layer") or default_layer or specmod.layer_of(e)
        col = str(int(e["color"])) if "color" in e else "nil"
        lt = s_(e["linetype"]) if "linetype" in e else "nil"
        return f"(stv:put {obj} {s_(lay)} {col} {lt})"

    def emit(self, C, raw, res):
        """Mã LISP của một entity (raw: giữ biểu thức; res: đã tính số)."""
        t = res["type"]
        fn = getattr(self, "e_" + t, None)
        if fn is None and t.endswith("_dimension"):
            fn = self.e_dimension
        if fn is None:
            self.notes.append(f"{res.get('id', t)}: loại {t} chưa sinh được LISP – bỏ qua")
            return [f";; BỎ QUA {t} {res.get('id', '')}: chưa hỗ trợ trong AutoLISP"]
        return fn(C, raw, res)

    # ------------------------------------------------ hình học (tham số)
    def e_line(self, C, r, e):
        return [self.put(f"(vlax-invoke {C} 'AddLine {P(r['start'])} {P(r['end'])})", e)]

    def _lw(self, C, pts, closed, e):
        o = self.var()
        return [f"(setq {o} (vlax-invoke {C} 'AddLightWeightPolyline {_flat(pts)}))",
                f"(vla-put-closed {o} {':vlax-true' if closed else ':vlax-false'})", self.put(o, e)]

    def e_polyline(self, C, r, e):
        return self._lw(C, r["points"], bool(e.get("closed")), e)

    def _rect_pts(self, r):
        if "p1" in r and "p2" in r:
            (x1, y1), (x2, y2) = r["p1"][:2], r["p2"][:2]
        else:
            x1, y1 = r["x"], r["y"]
            x2 = f"=({_expr(r['x'])})+({_expr(r['width'])})"
            y2 = f"=({_expr(r['y'])})+({_expr(r['height'])})"
        return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]

    def e_rectangle(self, C, r, e):
        return self._lw(C, self._rect_pts(r), True, e)

    def e_circle(self, C, r, e):
        return [self.put(f"(vlax-invoke {C} 'AddCircle {P(r['center'])} {V(r['radius'])})", e)]

    def e_arc(self, C, r, e):
        return [self.put(f"(vlax-invoke {C} 'AddArc {P(r['center'])} {V(r['radius'])} {RAD(r['start_angle'])} "
                         f"{RAD(r['end_angle'])})", e)]

    def e_center_mark(self, C, r, e):
        cx, cy = V(r["center"][0]), V(r["center"][1])
        h = f"(/ {V(r['size'])} 2.0)" if r.get("size") else f"(+ {V(r.get('radius', 5))} 3.0)"
        return [self.put(f"(vlax-invoke {C} 'AddLine (list (- {cx} {h}) {cy} 0.0) (list (+ {cx} {h}) {cy} 0.0))", e),
                self.put(f"(vlax-invoke {C} 'AddLine (list {cx} (- {cy} {h}) 0.0) (list {cx} (+ {cy} {h}) 0.0))", e)]

    def e_text(self, C, r, e):
        o = self.var()
        out = [f"(setq {o} (vlax-invoke {C} 'AddText {s_(e['text'])} {P(r['point'])} {V(r.get('height', self.text_h))}))",
               f"(vla-put-stylename {o} {s_(e.get('text_style', self.ts))})"]
        if "rotation" in e:
            out.append(f"(vla-put-rotation {o} {RAD(r['rotation'])})")
        if "width_factor" in e:
            out.append(f"(vla-put-scalefactor {o} {V(r['width_factor'])})")
        al = e.get("align", "trai")
        if al in ALIGN_COM:
            out += [f"(vla-put-alignment {o} {ALIGN_COM[al]})",
                    f"(vlax-put {o} 'TextAlignmentPoint {P(r['point'])})"]
        return out + [self.put(o, e)]

    def e_mtext(self, C, r, e):
        o = self.var()
        out = [f"(setq {o} (vlax-invoke {C} 'AddMText {P(r['point'])} {V(r['width'])} {s_(e['text'])}))",
               f"(vla-put-stylename {o} {s_(e.get('text_style', self.ts))})",
               f"(vla-put-height {o} {V(r.get('height', self.text_h))})"]
        if "rotation" in e:
            out.append(f"(vla-put-rotation {o} {RAD(r['rotation'])})")
        return out + [self.put(o, e)]

    def e_dimension(self, C, r, e):
        import draw_spec as ds
        t = e["type"]
        text, note = ds.dim_text(e, ds.display_value(e))
        if note:
            self.notes.append(f"{e.get('id')}: {note}")
        o = self.var()
        if t == "linear_dimension":
            mk = f"(vlax-invoke {C} 'AddDimRotated {P(r['p1'])} {P(r['p2'])} {P(r['dimline'])} {RAD(r.get('angle', 0))})"
        elif t == "aligned_dimension":
            mk = f"(vlax-invoke {C} 'AddDimAligned {P(r['p1'])} {P(r['p2'])} {P(r['dimline'])})"
        elif t == "radial_dimension":
            mk = f"(vlax-invoke {C} 'AddDimRadial {P(r['center'])} {P(r['chord'])} {V(r.get('leader', 0))})"
        elif t == "diameter_dimension":
            cx, cy, hx, hy = (V(r["center"][0]), V(r["center"][1]), V(r["chord"][0]), V(r["chord"][1]))
            far = f"(list (- (* 2.0 {cx}) {hx}) (- (* 2.0 {cy}) {hy}) 0.0)"
            mk = f"(vlax-invoke {C} 'AddDimDiametric {P(r['chord'])} {far} {V(r.get('leader', 0))})"
        else:
            mk = f"(vlax-invoke {C} 'AddDimAngular {P(r['center'])} {P(r['p1'])} {P(r['p2'])} {P(r['dimline'])})"
        out = [f"(setq {o} {mk})"]
        if text != "<>":
            out.append(f"(vla-put-textoverride {o} {s_(text)})")
        if "measure_factor" in e and t != "angular_dimension":
            out.append(f"(vla-put-linearscalefactor {o} {V(r['measure_factor'])})")
        for k in e.get("suppress", []):
            out.append(f"(vlax-put {o} '{SUPPRESS[k]} :vlax-true)")
        tl = e.get("tolerance")
        if tl:
            up, lo = float(tl.get("upper", 0)), float(tl.get("lower", 0))
            out += [f"(vla-put-tolerancedisplay {o} {1 if abs(up + lo) < 1e-12 else 2})",
                    f"(vla-put-toleranceupperlimit {o} {bt._num(up)})", f"(vla-put-tolerancelowerlimit {o} {bt._num(-lo)})",
                    f"(vla-put-toleranceheightscale {o} 0.7)"]
        if e.get("round_to"):
            out.append(f"(vla-put-rounddistance {o} {V(r['round_to'])})")
        if "decimals" in e:
            prop = "TextPrecision" if t == "angular_dimension" else "PrimaryUnitsPrecision"
            out += [f"(vlax-put {o} '{prop} {int(e['decimals'])})", f"(vla-put-suppresstrailingzeros {o} :vlax-false)"]
        if "text_point" in e:
            out.append(f"(vlax-put {o} 'TextPosition {P(r['text_point'])})")
        return out + [self.put(o, e)]

    def e_hatch(self, C, r, e):
        pat = str(e.get("pattern", "ANSI31")).upper()
        h = self.var()
        out = [f"(setq {h} (vlax-invoke {C} 'AddHatch {1 if pat == 'SOLID' else 0} {s_(pat)} :vlax-false))"]
        for i, loop in enumerate(r["boundary"]):
            pl = self.var()
            out += [f"(setq {pl} (vlax-invoke {C} 'AddLightWeightPolyline {_flat(loop)}))",
                    f"(vla-put-closed {pl} :vlax-true)",
                    f"(vlax-invoke {h} '{'AppendOuterLoop' if i == 0 else 'AppendInnerLoop'} (list {pl}))",
                    f"(vla-delete {pl})"]
        if pat != "SOLID":
            import draw_spec as ds
            out += [f"(vla-put-patternscale {h} {V(r.get('pattern_scale', ds.hatch_scale(self.scale)))})",
                    f"(vla-put-patternangle {h} {RAD(r.get('pattern_angle', 0))})"]
        return out + [f"(vla-evaluate {h})", self.put(h, e)]

    def e_spline(self, C, r, e):
        return [self.put(f"(vlax-invoke {C} 'AddSpline {_flat3(r['points'])} (list 0.0 0.0 0.0) (list 0.0 0.0 0.0))",
                         e)]

    def e_ellipse(self, C, r, e):
        o = self.var()
        out = [f"(setq {o} (vlax-invoke {C} 'AddEllipse {P(r['center'])} {P(r['major_axis'])} {V(r['ratio'])}))"]
        if "start_angle" in e or "end_angle" in e:
            out += [f"(vla-put-startangle {o} {RAD(r.get('start_angle', 0))})",
                    f"(vla-put-endangle {o} {RAD(r.get('end_angle', 360))})"]
        return out + [self.put(o, e)]

    def _mleader(self, C, r, e, content, arrow, size, underline):
        o = self.var()
        v = self.values
        out = [f"(setq {o} (stv:mleader {C} {_flat3(r['points'])}))",
               f"(vla-put-textstring {o} {s_(content)})", f"(vla-put-textstylename {o} {s_(self.ts)})",
               f"(vla-put-textheight {o} {bt._num(size)})",
               f"(vla-put-arrowheadsize {o} {bt._num(v['dimasz'] * self.scale)})"]
        out.append(f"(vla-put-arrowheadblock {o} {s_(arrow)})" if isinstance(arrow, str)
                   else f"(vla-put-arrowheadtype {o} {arrow})")
        out += [f"(vla-put-landinggap {o} {bt._num(v['dimgap'] * self.scale)})",
                f"(vla-put-dogleglength {o} {bt._num(float(e.get('gia', 0.0)) * self.scale)})"]
        if underline:
            out += [f"(vlax-put {o} 'TextLeftAttachmentType 8)", f"(vlax-put {o} 'TextRightAttachmentType 8)",
                    f"(vla-put-landinggap {o} 0.0)"]
        return out + [self.put(o, e)]

    def e_mleader(self, C, r, e):
        arrow = {"mui_ten": config.tcvn_cad()["dim_style"]["mui_ten_block"], "cham": 11, "khong": 19}[e.get("dau", "mui_ten")]
        return self._mleader(C, r, e, str(e["text"]), arrow, float(e.get("height", self.text_h)) * self.scale,
                             bool(e.get("gach")))

    def e_balloon(self, C, r, e):
        import draw_spec as ds
        arrow = {"cham": 11, "mui_ten": config.tcvn_cad()["dim_style"]["mui_ten_block"]}[e.get("dau", "cham")]
        return self._mleader(C, r, e, str(e["number"]), arrow, float(e.get("height", ds.BALLOON_H)) * self.scale, True)

    def _insert(self, C, name, pt_lisp, sx, sy, rot_lisp, attribs, e, widths=None):
        o = self.var()
        out = [f"(setq {o} (vlax-invoke {C} 'InsertBlock {pt_lisp} {s_(name)} {sx} {sy} 1.0 {rot_lisp}))"]
        if attribs:
            pairs = " ".join(f"(cons {s_(k)} {s_(v)})" for k, v in attribs.items())
            out.append(f"(stv:attribs {o} (list {pairs}))")
        if widths:
            pairs = " ".join(f"(cons {s_(k)} {bt._num(w)})" for k, w in widths.items() if abs(w - 1.0) > 1e-9)
            if pairs:
                out.append(f"(stv:attwidths {o} (list {pairs}))")
        return out + [self.put(o, e)]

    def e_roughness(self, C, r, e):
        k = bt._num(self.text_h * self.scale)
        rot = RAD(r.get("rotation", 0))
        out = self._insert(C, ky_hieu.NHAM_BLOCKS[e.get("kieu", "cat_got")], P(r["point"]), k, k, rot,
                           {"RA": str(e.get("value", ""))}, e)
        if e.get("chung"):
            out += self._insert(C, ky_hieu.NHAM_NGOAC, P(r["point"]), k, k, rot, None, e)
        return out

    def e_gdt(self, C, r, e):
        o = self.var()
        out = [f"(setq {o} (vlax-invoke {C} 'AddTolerance {s_(ky_hieu.gdt_content(e['frames']))} {P(r['point'])} "
               f"(list 1.0 0.0 0.0)))", f"(vla-put-stylename {o} {s_(self.ds)})", self.put(o, e)]
        if e.get("leader"):
            ld = self.var()
            # AddLeader không nhận Nothing qua vlax-invoke: gắn chính khung dung sai làm chú thích của leader
            out += [f"(setq {ld} (vlax-invoke {C} 'AddLeader {_flat3(r['leader'])} {o} 2))",
                    f"(vla-put-stylename {ld} {s_(self.ds)})", self.put(ld, e)]
        return out

    def e_insert(self, C, r, e):
        s = r.get("scale", 1.0)
        sx, sy = (s[0], s[1] if len(s) > 1 else s[0]) if isinstance(s, list) else (s, s)
        return self._insert(C, e["name"], P(r["point"]), V(sx), V(sy), RAD(r.get("rotation", 0)),
                            {k: str(v) for k, v in (e.get("attribs") or {}).items()}, e)

    def e_table(self, C, r, e):
        import draw_spec as ds
        out = []
        for sub in ds.expand_table(e):
            out += self.emit(C, sub, sub)
        return out

    def e_parts_list(self, C, r, e):
        import draw_spec as ds
        out = []
        for sub in ds.expand_parts_list(e, self.res["metadata"], self.scale):
            out += self.emit(C, sub, sub)
        return out

    def e_solid3d(self, C, r, e):
        bd, bdr = e["bien_dang"], r["bien_dang"]
        if "ref" in bd:
            src = next((x for x in self.res["entities"] if x.get("id") == bd["ref"]), None)
            srcr = next((x for x in self.raw["entities"] if x.get("id") == bd["ref"]), None)
            if src is None:
                raise ValueError(f"solid3d {e.get('id')}: không có entity {bd['ref']!r}")
            bd, bdr = src, srcr
        prof, reg, sol = self.var(), self.var(), self.var()
        if bd.get("type") == "circle" or ("center" in bd and "radius" in bd):
            out = [f"(setq {prof} (vlax-invoke {C} 'AddCircle {P(bdr['center'])} {V(bdr['radius'])}))"]
        else:
            pts = self._rect_pts(bdr) if bd.get("type") == "rectangle" else bdr["points"]
            out = [f"(setq {prof} (vlax-invoke {C} 'AddLightWeightPolyline {_flat(pts)}))",
                   f"(vla-put-closed {prof} :vlax-true)"]
        out.append(f"(setq {reg} (car (vlax-invoke {C} 'AddRegion (list {prof}))))")
        if e["op"] == "dun":
            out.append(f"(setq {sol} (vlax-invoke {C} 'AddExtrudedSolid {reg} {V(r['chieu_cao'])} "
                       f"{RAD(r.get('goc_vat', 0))}))")
        else:
            (x0, y0), (x1, y1) = (p[:2] for p in r["truc"])
            axis = f"(list (- {V(x1)} {V(x0)}) (- {V(y1)} {V(y0)}) 0.0)"
            out.append(f"(setq {sol} (vlax-invoke {C} 'AddRevolvedSolid {reg} {P([x0, y0])} {axis} "
                       f"{RAD(r.get('goc', 360))}))")
        out += [f"(vla-delete {reg})", f"(vla-delete {prof})"]
        if e.get("z"):
            out.append(f"(vla-move {sol} (vlax-3d-point 0.0 0.0 0.0) (vlax-3d-point 0.0 0.0 {V(r['z'])}))")
        out.append(self.put(sol, e))
        bo = e.get("boolean")
        sid = e.get("id", sol)
        if bo:
            op = {"cong": 0, "giao": 1, "tru": 2}[bo["phep"]]
            out.append(f"(vla-boolean (cdr (assoc {s_(bo['voi'])} stv:khoi)) {op} {sol})")
        else:
            out.append(f"(setq stv:khoi (cons (cons {s_(sid)} {sol}) stv:khoi))")
        return out

    # ------------------------------------------------ khung
    def khung(self, C, kh_raw, kh):
        W, H, le = khung.paper(kh["kho"])
        k = self.scale
        fname, tbname = khung.block_names(kh["kho"], kh["mau"])
        gx, gy = kh_raw.get("goc", [0, 0])[:2]
        vals = khung.values_from_title(self.res["metadata"].get("title_block"), kh["mau"])
        vals.update({kk: str(v) for kk, v in (kh.get("thuoc_tinh") or {}).items()})
        vals = khung.insert_values(kh["mau"], vals, kh.get("mac_dinh", True))
        wf = khung.fit_widths(kh["mau"], vals)
        kk = bt._num(k)
        pf = f"(list (+ {V(gx)} {bt._num(W * k)}) {V(gy)} 0.0)"
        pt = f"(list (+ {V(gx)} {bt._num((W - le['phai']) * k)}) (+ {V(gy)} {bt._num(le['duoi'] * k)}) 0.0)"
        lay = {"layer": khung.LAYER_DAM}
        return (self._insert(C, fname, pf, kk, kk, "0.0", None, lay)
                + self._insert(C, tbname, pt, kk, kk, "0.0", vals, lay, wf))


def _expr(v):
    return v[1:] if bt.is_expr(v) else bt._num(float(v))


# ---------------------------------------------------------------- block tĩnh (entmake)

def _gc(code, val):
    if isinstance(val, str):
        return f"(cons {code} {s_(val)})"
    if not isinstance(val, (int, float)):            # điểm: tuple, list, Vec3
        return f"(list {code} " + " ".join(bt._num(float(c)) for c in val) + ")"
    if isinstance(val, int):
        return f"(cons {code} {val})"
    return f"(cons {code} {bt._num(float(val))})"


def entmake_entity(e):
    """Danh sách nhóm mã DXF (dạng AutoLISP) cho entity trong định nghĩa block. Góc theo radian như entget."""
    t = e.dxftype()
    d = e.dxf
    base = [_gc(0, t), _gc(8, d.get("layer", "0"))]
    if d.get("color", 256) != 256:
        base.append(_gc(62, int(d.color)))
    if t == "LINE":
        g = [_gc(10, d.start), _gc(11, d.end)]
    elif t == "CIRCLE":
        g = [_gc(10, d.center), _gc(40, d.radius)]
    elif t == "ARC":
        g = [_gc(10, d.center), _gc(40, d.radius), _gc(50, math.radians(d.start_angle)),
             _gc(51, math.radians(d.end_angle))]
    elif t == "SOLID":
        g = [_gc(10, d.vtx0), _gc(11, d.vtx1), _gc(12, d.vtx2), _gc(13, d.get("vtx3", d.vtx2))]
    elif t == "LWPOLYLINE":
        pts = list(e.get_points("xyb"))
        g = ['(cons 100 "AcDbEntity")', '(cons 100 "AcDbPolyline")', _gc(90, len(pts)), _gc(70, 1 if e.closed else 0)]
        for x, y, b in pts:
            g.append(_gc(10, (x, y)))
            if b:
                g.append(_gc(42, b))
        base = base[:1] + g[:2] + base[1:]
        g = g[2:]
    elif t in ("TEXT", "ATTDEF"):
        g = [_gc(10, d.insert), _gc(40, d.height), _gc(1, d.get("text", "")), _gc(7, d.get("style", "Standard")),
             _gc(50, math.radians(d.get("rotation", 0))), _gc(41, d.get("width", 1.0)), _gc(72, d.get("halign", 0)),
             _gc(11, d.get("align_point", d.insert))]
        if t == "ATTDEF":
            g += [_gc(3, d.get("prompt", "")), _gc(2, d.tag), _gc(70, d.get("flags", 0)), _gc(74, d.get("valign", 0))]
        else:
            g.append(_gc(73, d.get("valign", 0)))
    elif t == "MTEXT":
        g = ['(cons 100 "AcDbEntity")', '(cons 100 "AcDbMText")', _gc(10, d.insert), _gc(40, d.char_height),
             _gc(41, d.get("width", 0)), _gc(71, d.get("attachment_point", 1)), _gc(1, e.text),
             _gc(7, d.get("style", "Standard")), _gc(50, math.radians(d.get("rotation", 0)))]
        base = base[:1] + g[:2] + base[1:]
        g = g[2:]
    elif t == "INSERT":
        g = [_gc(2, d.name), _gc(10, d.insert), _gc(41, d.get("xscale", 1)), _gc(42, d.get("yscale", 1)),
             _gc(43, d.get("zscale", 1)), _gc(50, math.radians(d.get("rotation", 0)))]
    else:
        return None
    return "(entmake (list " + " ".join(base + g) + "))"


def static_blocks(doc, skip):
    """Định nghĩa block của bản ezdxf (khung, nhám, mũi tên…) → entmake, trừ block trong skip."""
    out, notes = [], []
    arrow = config.tcvn_cad()["dim_style"]["mui_ten_block"]
    for b in doc.blocks:
        n = b.name
        if b.is_any_layout or n.startswith("*") or n in skip or (n.startswith("_") and n != arrow):
            continue
        has_att = bool(b.query("ATTDEF"))
        bp = b.block.dxf.get("base_point", (0, 0, 0))
        body = [f'(if (not (tblsearch "BLOCK" {s_(n)})) (progn',
                f"  (entmake (list (cons 0 \"BLOCK\") (cons 2 {s_(n)}) (cons 70 {2 if has_att else 0}) "
                f"{_gc(10, (bp[0], bp[1], 0.0))}))"]
        for e in b:
            em = entmake_entity(e)
            if em is None:
                notes.append(f"block {n}: bỏ {e.dxftype()} (entmake chưa hỗ trợ)")
                continue
            body.append("  " + em)
        body.append('  (entmake (list (cons 0 "ENDBLK")))))')
        out += body
    return out, notes


# ---------------------------------------------------------------- lắp ráp

HELPERS = r'''(vl-load-com)
(defun stv:tan (x) (/ (sin x) (cos x)))
(defun stv:asin (x) (atan x (sqrt (- 1.0 (* x x)))))
(defun stv:acos (x) (atan (sqrt (- 1.0 (* x x))) x))
(defun stv:atan (x) (atan x))
(defun stv:put (o lay col lt)
  (vla-put-layer o lay)
  (if col (vla-put-color o col))
  (if lt (vla-put-linetype o lt))
  o)
(defun stv:attribs (ref pairs / a)
  (if (= (vla-get-hasattributes ref) :vlax-true)
    (foreach a (vlax-invoke ref 'GetAttributes)
      (if (assoc (vla-get-tagstring a) pairs) (vla-put-textstring a (cdr (assoc (vla-get-tagstring a) pairs)))))))
(defun stv:attwidths (ref pairs / a)
  (foreach a (vlax-invoke ref 'GetAttributes)
    (if (assoc (vla-get-tagstring a) pairs) (vla-put-scalefactor a (cdr (assoc (vla-get-tagstring a) pairs))))))
(defun stv:mleader (c pts / sa)
  ;; AddMLeader(PointsArray, LeaderIndex out)
  (setq sa (vlax-make-safearray vlax-vbDouble (cons 0 (1- (length pts)))))
  (vlax-safearray-fill sa pts)
  (vla-addmleader c (vlax-make-variant sa) 0))
(defun stv:layer (doc n c lt lw pl / l)
  (if (and (not (tblsearch "LTYPE" lt)) (/= (strcase lt) "CONTINUOUS"))
    (vl-catch-all-apply 'vla-load (list (vla-get-linetypes doc) lt "acadiso.lin")))
  (setq l (vla-add (vla-get-layers doc) n))
  (vla-put-color l c)
  (if (or (tblsearch "LTYPE" lt) (= (strcase lt) "CONTINUOUS")) (vla-put-linetype l lt))
  (vla-put-lineweight l lw)
  (vla-put-plottable l (if pl :vlax-true :vlax-false))
  l)
'''


def generate(raw, res, dxf_doc, source_name="spec"):
    """(mã LISP, ghi chú). raw: spec đã chuẩn hóa nhưng CHƯA thay biểu thức; res: đã thay (cùng thứ tự entity)."""
    g = Gen(raw, res, dxf_doc)
    meta = res["metadata"]
    grp = config.line_group(meta.get("kho_giay"), meta.get("nhom_net"))
    g.values = v = tcvn_setup.style_values(grp)
    t = config.tcvn_cad()
    params = res.get("_params_resolved") or {}
    raw_params = raw.get("params") or {}
    L = [f";;; {meta.get('title', source_name)}",
         f";;; Sinh bởi AutoCAD STV Skills (spec_to_lisp.py) từ {source_name}. Nạp: APPLOAD; vẽ: lệnh STV_VE.",
         ";;; Sửa tham số ở khối dưới rồi gõ lại STV_VE (bản vẽ mới) để vẽ kích thước khác.", ""]
    L.append(";;; ---- Tham số")
    for name, val in raw_params.items():
        L.append(f"(setq {bt.lisp_name(name)} {bt.to_lisp(val)}) ; {name} = {bt.fmt(params.get(name, 0))}")
    L += ["", HELPERS]
    # thiết lập TCVN
    S = ["(defun stv:setup (doc / st ds)"]
    for name, color, ltype, lw, plot in tcvn_setup.layer_rows(grp, res.get("layers", [])):
        S.append(f"  (stv:layer doc {s_(name)} {color} {s_(ltype)} {lw} {'T' if plot else 'nil'})")
    f = tcvn_setup.text_font()
    S += [f"  (setq st (vla-add (vla-get-textstyles doc) {s_(t['text_style']['ten'])}))",
          f"  (vla-setfont st {s_(f['typeface'])} :vlax-false {':vlax-true' if f['nghieng'] else ':vlax-false'} 0 34)"]
    blocks_static, notes = static_blocks(dxf_doc, set((res.get("blocks") or {}).keys()))
    g.notes += notes
    S += ["  (stv:static-blocks)"]
    ds = t["dim_style"]
    sysvars = {"DIMTXT": v["dimtxt"], "DIMASZ": v["dimasz"], "DIMEXE": v["dimexe"], "DIMEXO": v["dimexo"],
               "DIMGAP": v["dimgap"], "DIMTAD": 1, "DIMTIH": 0, "DIMTOH": 0, "DIMDEC": v["dimdec"],
               "DIMZIN": v["dimzin"], "DIMDSEP": v["dimdsep"], "DIMTXSTY": t["text_style"]["ten"], "DIMLUNIT": 2,
               "DIMSCALE": g.scale, "DIMBLK": ds["mui_ten_block"], "INSUNITS": specmod.UNITS.get(meta.get("units", "mm"), 4),
               "MEASUREMENT": 1, "LTSCALE": v["ltscale"] * g.scale, "PSLTSCALE": 1, "LWDISPLAY": 1}
    for k, val in sysvars.items():
        S.append(f"  (setvar {s_(k)} {s_(val) if isinstance(val, str) else (val if isinstance(val, int) else bt._num(val))})")
    S += [f"  (setq ds (vla-add (vla-get-dimstyles doc) {s_(ds['ten'])}))", "  (vla-copyfrom ds doc)",
          "  (vla-put-activedimstyle doc ds)", "  (vla-put-activetextstyle doc st)", "  (princ))"]
    L += ["(defun stv:static-blocks ()"] + ["  " + x for x in blocks_static] + ["  (princ))", ""] + S + [""]
    # block của spec (tham số)
    for bname, b in (raw.get("blocks") or {}).items():
        rb = res["blocks"][bname]
        L.append(f"(defun stv:block-{_sym(bname)} (doc / blk {' '.join(f'o{i}' for i in range(1, 1))})")
        L.append(f'  (if (not (tblsearch "BLOCK" {s_(bname)})) (progn')
        L.append(f"  (setq blk (vlax-invoke (vla-get-blocks doc) 'Add {P(b.get('base', [0, 0]))} {s_(bname)}))")
        for er, ee in zip(b.get("entities", []), rb.get("entities", [])):
            L += ["  " + x for x in g.emit("blk", er, ee)]
        for a in rb.get("attdefs", []):
            L.append(f"  (vlax-invoke blk 'AddAttribute {bt._num(float(a.get('height', g.text_h)))} 0 "
                     f"{s_(a.get('prompt', a['tag']) or a['tag'])} {P(a.get('point', [0, 0]))} {s_(a['tag'])} "
                     f"{s_(a.get('default', ''))})")
        L.append("  ))")
        L.append("  (princ))")
    # lệnh chính
    body = []
    for er, ee in zip(raw["entities"], res["entities"]):
        body += g.emit("ms", er, ee)
    for kh_raw, kh in zip(_khung_raw(raw["metadata"]), specmod.khung_list(meta)):
        body += g.khung("ms", kh_raw, kh)
    nvar = g.n
    L.append("")
    L.append(f"(defun C:STV_VE ( / doc ms {' '.join(f'o{i}' for i in range(1, nvar + 1))})")
    L += ["  (setq doc (vla-get-activedocument (vlax-get-acad-object)) ms (vla-get-modelspace doc) stv:khoi nil)",
          "  (stv:setup doc)"]
    L += [f"  (stv:block-{_sym(b)} doc)" for b in (raw.get("blocks") or {})]
    L += ["  " + x for x in body]
    L += ["  (vla-zoomextents (vlax-get-acad-object))", '  (princ "\\nSTV_VE: xong.")', "  (princ))", "",
          '(princ "\\nAutoCAD STV Skills: g\\U+00F5 STV_VE \\U+0111\\U+1EC3 v\\U+1EBD.")', "(princ)"]
    return "\n".join(L) + "\n", g.notes


def _sym(name):
    return "".join(c if c.isalnum() else "_" for c in name)


def _khung_raw(meta_raw):
    kh = meta_raw.get("khung")
    if not kh:
        return []
    return [x if isinstance(x, dict) else {} for x in (kh if isinstance(kh, list) else [kh])]
