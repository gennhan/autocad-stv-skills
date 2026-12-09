# -*- coding: utf-8 -*-
"""DWG/DXF → spec stv.dwg/1.0 (W5): trích dữ liệu chính xác của model space để dựng lại bằng draw_spec hoặc AutoLISP.

Thay cho bước DXFOUT/DATAEXTRACTION làm tay của repo tham khảo. Entity chưa ánh xạ được không bị bỏ im lặng: ghi vào
danh sách 'review' (cần duyệt) kèm loại, layer, handle. Block thường được phân rã thành entity con; khung/khung tên
và ký hiệu nhám mẫu STV được nhận lại thành metadata.khung / roughness."""
import math
from collections import Counter
from pathlib import Path

from . import config, khung, ky_hieu, tcvn3
from .dwg_profile import INSUNITS

DIM_TYPE = {0: "linear_dimension", 1: "aligned_dimension", 3: "diameter_dimension", 4: "radial_dimension",
            5: "angular_dimension"}
ALIGN = {(0, 0): "trai", (0, 2): "trai_giua", (1, 2): "giua", (2, 2): "phai_giua", (4, 0): "giua"}
NHAM = {v: k for k, v in ky_hieu.NHAM_BLOCKS.items()}
MAX_DEPTH = 4


def _r(v, n=6):
    return round(float(v), n)


def _pt(p):
    return [_r(p[0]), _r(p[1])]


class Extractor:
    def __init__(self, doc, explode=False, blocks=None):
        self.doc = doc
        self.explode = explode               # True: phân rã block (bản 1.1.0-loA); False: giữ blocks + insert
        self.blocks = {} if blocks is None else blocks
        self.entities = []
        self.review = []
        self.notes = Counter()
        self.layers = {}
        self.tcvn_layers = set(config.tcvn_cad()["layers"])
        self.ltypes = {n for n in config.tcvn_cad()["linetypes"] if not n.startswith("_")} | {"Continuous"}
        self.frames = []
        self.leaders = []
        self.n = Counter()
        self.text_styles = {s.dxf.name: s.dxf.get("font", "") for s in doc.styles}

    # ------------------------------------------------ chung
    def _id(self, kind):
        self.n[kind] += 1
        return f"{kind}{self.n[kind]}"

    def _base(self, e, kind, block=None):
        layer = e.dxf.get("layer", "0")
        if layer not in self.tcvn_layers and layer != "0":
            self._keep_layer(layer)
        d = {"id": self._id(kind), "type": kind, "layer": layer, "evidence_level": "known"}
        c = e.dxf.get("color", 256)
        if c not in (0, 256):
            d["color"] = int(c)
        lt = e.dxf.get("linetype", "BYLAYER")
        if str(lt).upper() not in ("BYLAYER", "BYBLOCK"):
            if lt in self.ltypes:
                d["linetype"] = lt
            else:
                self.notes[f"bỏ linetype riêng '{lt}' (không có trong bảng TCVN)"] += 1
        src = [e.dxf.get("handle", "")]
        if block:
            src.append(f"block:{block}")
        d["source_refs"] = [s for s in src if s]
        return d

    def _keep_layer(self, name):
        if name in self.layers or name not in self.doc.layers:
            return
        l = self.doc.layers.get(name)
        lt = l.dxf.get("linetype", "Continuous")
        lw = l.dxf.get("lineweight", -3)
        if lt not in self.ltypes:
            self.notes[f"layer '{name}': linetype '{lt}' đổi thành Continuous"] += 1
            lt = "Continuous"
        self.layers[name] = {"name": name, "color": abs(int(l.dxf.get("color", 7))), "linetype": lt,
                             "net": "dam" if lw >= 50 else "manh", "in": bool(l.dxf.get("plot", 1))}

    def add(self, d):
        self.entities.append(d)

    def skip(self, e, why, block=None):
        self.review.append({"loai": e.dxftype(), "layer": e.dxf.get("layer", "0"), "handle": e.dxf.get("handle", ""),
                            "block": block, "ly_do": why})

    # ------------------------------------------------ từng loại
    def entity(self, e, block=None, depth=0):
        t = e.dxftype()
        fn = getattr(self, "e_" + t.lower(), None)
        if fn is None:
            self.skip(e, "loại chưa ánh xạ sang spec", block)
            return
        try:
            fn(e, block, depth)
        except Exception as exc:       # dữ liệu lỗi một entity không làm hỏng cả bản vẽ
            self.skip(e, f"lỗi khi đọc: {exc}", block)

    def e_line(self, e, block, depth):
        self.add(self._base(e, "line", block) | {"start": _pt(e.dxf.start), "end": _pt(e.dxf.end)})

    def e_circle(self, e, block, depth):
        self.add(self._base(e, "circle", block) | {"center": _pt(e.dxf.center), "radius": _r(e.dxf.radius)})

    def e_arc(self, e, block, depth):
        self.add(self._base(e, "arc", block) | {"center": _pt(e.dxf.center), "radius": _r(e.dxf.radius),
                                                "start_angle": _r(e.dxf.start_angle), "end_angle": _r(e.dxf.end_angle)})

    def e_lwpolyline(self, e, block, depth):
        pts = list(e.get_points("xyb"))
        if any(abs(p[2]) > 1e-12 for p in pts):
            # có cung (bulge): phân rã thành line/arc để giữ đúng hình
            self.notes["polyline có cung → phân rã thành line/arc"] += 1
            for v in e.virtual_entities():
                self.entity(v, block, depth)
            return
        self.add(self._base(e, "polyline", block) | {"points": [_pt(p) for p in pts], "closed": bool(e.closed)})

    def e_polyline(self, e, block, depth):
        if e.is_2d_polyline:
            self.notes["POLYLINE 2D → phân rã"] += 1
            for v in e.virtual_entities():
                self.entity(v, block, depth)
        else:
            self.skip(e, "polyline 3D/lưới", block)

    def e_ellipse(self, e, block, depth):
        self.add(self._base(e, "ellipse", block) | {
            "center": _pt(e.dxf.center), "major_axis": _pt(e.dxf.major_axis), "ratio": _r(e.dxf.ratio),
            "start_angle": _r(math.degrees(e.dxf.start_param)), "end_angle": _r(math.degrees(e.dxf.end_param))})

    def e_spline(self, e, block, depth):
        if e.fit_point_count() >= 2:
            d = {"points": [_pt(p) for p in e.fit_points], "fit": True}
        else:
            d = {"points": [_pt(p) for p in e.control_points], "fit": False}
            if e.dxf.degree != 3:
                self.notes[f"spline bậc {e.dxf.degree} vẽ lại bậc 3"] += 1
        self.add(self._base(e, "spline", block) | d | {"closed": bool(e.closed)})

    def _font(self, style):
        return self.text_styles.get(style, "")

    def e_text(self, e, block, depth, kind="text"):
        style = e.dxf.get("style", "Standard")
        s = tcvn3.decode(e.dxf.text, self._font(style)) if tcvn3.is_tcvn3_font(self._font(style)) else e.dxf.text
        h, v = e.dxf.get("halign", 0), e.dxf.get("valign", 0)
        al = ALIGN.get((h, v))
        pt = e.dxf.insert if (h, v) == (0, 0) or al is None else e.dxf.get("align_point", e.dxf.insert)
        if al is None:
            self.notes[f"căn chữ (halign {h}, valign {v}) đổi thành trái"] += 1
            al, pt = "trai", e.dxf.insert
        d = self._base(e, "text", block) | {"text": s, "point": _pt(pt), "height": _r(e.dxf.height, 4)}
        if e.dxf.get("rotation", 0):
            d["rotation"] = _r(e.dxf.rotation, 4)
        if abs(e.dxf.get("width", 1.0) - 1.0) > 1e-6:
            d["width_factor"] = _r(e.dxf.width, 4)
        if al != "trai":
            d["align"] = al
        if style.upper() not in ("STANDARD", config.tcvn_cad()["text_style"]["ten"].upper()):
            self.notes[f"kiểu chữ '{style}' → TCVN"] += 1
        self.add(d)

    def e_attrib(self, e, block, depth):
        if e.dxf.get("flags", 0) & 1:        # thuộc tính ẩn
            return
        self.e_text(e, block, depth)

    def e_mtext(self, e, block, depth):
        w = float(e.dxf.get("width", 0) or 0)
        if w <= 0:
            w = max(len(e.plain_text()) * e.dxf.char_height * 0.8, e.dxf.char_height)
            self.notes["mtext không có bề rộng → ước theo số ký tự"] += 1
        d = self._base(e, "mtext", block) | {"text": e.text, "point": _pt(e.dxf.insert), "width": _r(w, 4),
                                             "height": _r(e.dxf.char_height, 4)}
        if e.dxf.get("rotation", 0):
            d["rotation"] = _r(e.dxf.rotation, 4)
        self.add(d)

    def e_dimension(self, e, block, depth):
        k = e.dimtype
        if k not in DIM_TYPE:
            self.skip(e, f"kích thước kiểu {k} (ordinate/angular 2 đường) chưa dựng lại được", block)
            return
        kind = DIM_TYPE[k]
        d = self._base(e, kind, block)
        dx = e.dxf
        if kind == "linear_dimension":
            d |= {"p1": _pt(dx.defpoint2), "p2": _pt(dx.defpoint3), "dimline": _pt(dx.defpoint),
                  "angle": _r(dx.get("angle", 0), 6)}
        elif kind == "aligned_dimension":
            d |= {"p1": _pt(dx.defpoint2), "p2": _pt(dx.defpoint3), "dimline": _pt(dx.defpoint)}
        elif kind == "diameter_dimension":
            c = ((dx.defpoint[0] + dx.defpoint4[0]) / 2, (dx.defpoint[1] + dx.defpoint4[1]) / 2)
            d |= {"center": _pt(c), "chord": _pt(dx.defpoint)}
        elif kind == "radial_dimension":
            d |= {"center": _pt(dx.defpoint), "chord": _pt(dx.defpoint4)}
        else:
            d |= {"center": _pt(dx.defpoint5), "p1": _pt(dx.defpoint2), "p2": _pt(dx.defpoint3),
                  "dimline": _pt(dx.defpoint)}
        ov = e.override()             # biến kích thước riêng của entity, không có thì theo dimstyle
        get = ov.get
        lfac = get("dimlfac")
        if lfac and abs(float(lfac) - 1.0) > 1e-9:
            d["measure_factor"] = _r(lfac, 9)
        if get("dimtol"):
            d["tolerance"] = {"upper": _r(get("dimtp", 0), 6), "lower": -_r(get("dimtm", 0), 6)}
        txt = dx.get("text", "")
        if txt and txt not in ("<>",):
            if "<>" in txt:
                m = e.get_measurement()
                m = float(m) if k == 5 else float(m) * float(lfac or 1.0)       # góc: ezdxf trả độ
                rnd = get("dimrnd")
                if rnd:
                    m = round(m / float(rnd)) * float(rnd)
                dec = get("dimadec" if k == 5 else "dimdec", 4)
                auto = {"diameter_dimension": "Ø", "radial_dimension": "R"}.get(kind, "")
                d["text"] = txt.replace("<>", auto + _num(m, int(dec if dec is not None else 4)))
            else:
                d["text"] = txt
                self.notes["kích thước ghi đè chữ giữ nguyên văn"] += 1
        if dx.get("dimtype", 0) & 128:
            d["text_point"] = _pt(dx.text_midpoint)
        self.add(d)

    def e_hatch(self, e, block, depth):
        from ezdxf import path as ezpath
        loops = []
        for p in ezpath.from_hatch(e):
            pts = [_pt(v) for v in p.flattening(0.01)]
            if len(pts) >= 4 and pts[0] == pts[-1]:
                pts = pts[:-1]
            if len(pts) >= 3:
                loops.append(pts)
        if not loops:
            self.skip(e, "hatch không có biên đọc được", block)
            return
        d = self._base(e, "hatch", block) | {"boundary": loops}
        if e.dxf.solid_fill:
            d["pattern"] = "SOLID"
        else:
            d |= {"pattern": e.dxf.pattern_name, "pattern_scale": _r(e.dxf.get("pattern_scale", 1), 6),
                  "pattern_angle": _r(e.dxf.get("pattern_angle", 0), 4)}
        if any(p.has_curves for p in ezpath.from_hatch(e)):
            self.notes["biên hatch có cung → xấp xỉ đa giác (sai ≤ 0,01)"] += 1
        self.add(d)

    def e_multileader(self, e, block, depth):
        ctx = e.context
        text = ""
        if ctx.mtext is not None:
            from ezdxf.tools.text import plain_mtext
            text = plain_mtext(ctx.mtext.default_content)
        pts = []
        for ld in ctx.leaders:
            for ln in ld.lines:
                pts = [_pt(v) for v in ln.vertices]
                break
            if ld.has_last_leader_line or pts:
                pts.append(_pt(ld.last_leader_point))
            break
        if len(pts) < 2:
            self.skip(e, "mleader không có đường dẫn", block)
            return
        d = self._base(e, "mleader", block) | {"text": text or " ", "points": pts,
                                               "height": _r(ctx.char_height, 4)}
        if e.dxf.get("text_left_attachment_type", 0) == 8 or e.dxf.get("text_right_attachment_type", 0) == 8:
            d["gach"] = True
        name = ""
        h = e.dxf.get("arrow_head_handle")
        if h and h in self.doc.entitydb:
            name = self.doc.entitydb[h].dxf.get("name", "").upper()
        if "DOT" in name:
            d["dau"] = "cham"
        elif name in ("_NONE", "NONE"):
            d["dau"] = "khong"
        self.add(d)

    def e_tolerance(self, e, block, depth):
        frames = ky_hieu.parse_gdt(e.dxf.get("content", ""))
        if not frames:
            self.skip(e, f"khung dung sai có ký hiệu không nhận ra: {e.dxf.get('content', '')!r}", block)
            return
        self.add(self._base(e, "gdt", block) | {"point": _pt(e.dxf.insert), "frames": frames})

    def e_leader(self, e, block, depth):
        pts = [_pt(v) for v in e.vertices]
        if len(pts) < 2:
            self.skip(e, "leader không đủ điểm", block)
            return
        self.leaders.append((e, block, pts))     # ghép với khung dung sai ở finish_leaders()

    def finish_leaders(self, reach=8.0):
        """LEADER có điểm cuối sát điểm chèn khung dung sai → leader của gdt; còn lại → polyline (mất mũi tên)."""
        gdts = [x for x in self.entities if x["type"] == "gdt" and "leader" not in x]
        for e, block, pts in self.leaders:
            best = min(gdts, key=lambda g: math.dist(g["point"], pts[-1]), default=None)
            if best is not None and math.dist(best["point"], pts[-1]) <= reach:
                best["leader"] = pts
                gdts.remove(best)
                continue
            self.notes["LEADER → polyline (mất mũi tên; nên vẽ lại bằng mleader)"] += 1
            self.add(self._base(e, "polyline", block) | {"points": pts, "evidence_level": "inferred",
                                                         "notes": "từ LEADER"})
            self.skip(e, "leader chuyển thành polyline, mất mũi tên", block)

    def e_point(self, e, block, depth):
        self.skip(e, "điểm (POINT) không có trong spec", block)

    def e_insert(self, e, block, depth):
        name = e.dxf.name
        up = name.upper()
        if up.startswith("STV_KHUNG_A") and up[-2:] in khung.data()["kho_giay"] and block is None:
            W, _, _ = khung.paper(up[-2:])
            k = float(e.dxf.xscale)
            self.frames.append({"kho": up[-2:], "goc": [_r(e.dxf.insert[0] - W * k), _r(e.dxf.insert[1])], "k": k})
            return
        tb_names = {khung.block_names("A4", m)[1].upper(): m for m in khung.data()["khung_ten"]}
        if up in tb_names and block is None:
            self.frames.append({"mau": tb_names[up], "diem": _pt(e.dxf.insert),
                                "thuoc_tinh": {a.dxf.tag: a.dxf.text for a in e.attribs}})
            return
        if name in NHAM and block is None:
            d = self._base(e, "roughness", block) | {"point": _pt(e.dxf.insert), "kieu": NHAM[name]}
            val = next((a.dxf.text for a in e.attribs if a.dxf.tag == "RA"), "")
            if val:
                d["value"] = val
            if e.dxf.get("rotation", 0):
                d["rotation"] = _r(e.dxf.rotation, 4)
            self.add(d)
            return
        if name == ky_hieu.NHAM_NGOAC and block is None:
            for x in reversed(self.entities):
                if x["type"] == "roughness" and math.dist(x["point"], _pt(e.dxf.insert)) < 1e-6:
                    x["chung"] = True
                    return
            self.skip(e, "ngoặc nhám chung không có ký hiệu chính đi kèm", block)
            return
        if depth >= MAX_DEPTH:
            self.skip(e, f"block lồng quá {MAX_DEPTH} cấp", block)
            return
        if not self.explode and not name.startswith("*") and self._define_block(name, depth):
            d = self._base(e, "insert", block) | {"name": name, "point": _pt(e.dxf.insert)}
            sx, sy = _r(e.dxf.get("xscale", 1), 9), _r(e.dxf.get("yscale", 1), 9)
            if sx != 1 or sy != 1:
                d["scale"] = sx if sx == sy else [sx, sy]
            if e.dxf.get("rotation", 0):
                d["rotation"] = _r(e.dxf.rotation, 6)
            att = {a.dxf.tag: a.dxf.text for a in e.attribs}
            if att:
                d["attribs"] = att
            self.add(d)
            return
        self.notes[f"block '{name}' phân rã (mất cấu trúc block)"] += 1
        try:
            subs = list(e.virtual_entities())
        except Exception as exc:
            self.skip(e, f"không phân rã được block: {exc}", block)
            return
        for v in subs:
            self.entity(v, name, depth + 1)
        for a in e.attribs:
            self.entity(a, name, depth + 1)

    def _define_block(self, name, depth):
        """Định nghĩa block (đệ quy) vào spec.blocks. False nếu là xref hoặc không đọc được."""
        if name in self.blocks:
            return True
        if name not in self.doc.blocks:
            return False
        blk = self.doc.blocks.get(name)
        if blk.block.is_xref or blk.block.is_xref_overlay:
            return False
        self.blocks[name] = None                       # chặn vòng lặp khi block tự tham chiếu
        sub = Extractor(self.doc, False, self.blocks)
        sub.layers, sub.n = self.layers, self.n
        attdefs = []
        for e in blk:
            if e.dxftype() == "ATTDEF":
                attdefs.append({"tag": e.dxf.tag, "point": _pt(e.dxf.insert), "height": _r(e.dxf.height, 4),
                                "default": e.dxf.get("text", ""), "prompt": e.dxf.get("prompt", "")})
                continue
            sub.entity(e, name, depth + 1)
        sub.finish_leaders()
        for k, v in sub.notes.items():
            self.notes[k] += v
        self.review += sub.review
        bp = blk.block.dxf.get("base_point", (0, 0, 0))
        self.blocks[name] = {"base": _pt(bp), "entities": sub.entities, "attdefs": attdefs}
        return True

    # ------------------------------------------------ khung
    def khung_meta(self):
        """Ghép block khung + khung tên → metadata.khung (danh sách) theo vị trí."""
        frames = [f for f in self.frames if "kho" in f]
        tbs = [f for f in self.frames if "mau" in f]
        out = []
        for f in frames:
            W, H, le = khung.paper(f["kho"])
            k = f["k"]
            pt = (f["goc"][0] + (W - le["phai"]) * k, f["goc"][1] + le["duoi"] * k)
            tb = next((t for t in tbs if math.dist(t["diem"], pt) < 1e-3 * max(k, 1)), None)
            item = {"kho": f["kho"], "goc": f["goc"], "mac_dinh": False}
            if tb:
                item["mau"] = tb["mau"]
                item["thuoc_tinh"] = tb["thuoc_tinh"]
                tbs.remove(tb)
            out.append(item)
        for t in tbs:
            self.review.append({"loai": "INSERT", "layer": "", "handle": "", "block": None,
                                "ly_do": f"khung tên {t['mau']} không nằm trong khung STV nào – bỏ qua"})
        ks = sorted({f["k"] for f in frames})
        return out, ks


def _num(v, dec=4):
    """Số như AutoCAD hiển thị: làm tròn DIMDEC chữ số, bỏ số 0 thừa, dấu phẩy thập phân (TCVN)."""
    s = f"{round(v, dec):.{dec}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(".", ",")


def extract(doc, src=None, explode=False):
    """(spec, thống kê). Chỉ model space; layout giấy ghi vào review. explode: phân rã block thay vì giữ."""
    ex = Extractor(doc, explode)
    for e in doc.modelspace():
        ex.entity(e)
    ex.finish_leaders()
    for lay in doc.layouts:
        if lay.name != "Model":
            n = len(lay)
            vp = sum(1 for x in lay if x.dxftype() == "VIEWPORT")
            if n - vp > 0:
                ex.review.append({"loai": "LAYOUT", "layer": "", "handle": "", "block": None,
                                  "ly_do": f"layout '{lay.name}' có {n - vp} entity (spec chỉ có model space; "
                                           "dùng dwg_copy để giữ layout)"})
    frames, ks = ex.khung_meta()
    units = INSUNITS.get(doc.header.get("$INSUNITS", 0), "unitless")
    meta = {"title": Path(src).stem if src else "ban_ve", "units": units, "profile": "general",
            "nguon": f"dwg_to_spec từ {Path(src).name if src else '?'}"}
    if frames:
        meta["khung"] = frames if len(frames) > 1 else frames[0]
        meta["kho_giay"] = frames[0]["kho"]
        if len(ks) == 1 and abs(ks[0] - 1.0) > 1e-9:
            meta["drawing_scale"] = ks[0]
    spec = {"schema": "stv.dwg/1.0", "metadata": meta,
            "source": {"path": str(src) if src else None, "kieu": "dwg", "dxfversion": doc.dxfversion},
            "layers": list(ex.layers.values()), "entities": ex.entities,
            "validation": {}}
    if ex.blocks:
        spec["blocks"] = {k: v for k, v in ex.blocks.items() if v is not None}
    stats = {"so_block": len(ex.blocks), "so_entity": len(ex.entities), "theo_loai": dict(Counter(x["type"] for x in ex.entities)),
             "can_duyet": ex.review, "ghi_chu": dict(ex.notes), "so_khung": len(frames)}
    return spec, stats
