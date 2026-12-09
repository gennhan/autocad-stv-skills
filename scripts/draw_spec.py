# -*- coding: utf-8 -*-
"""Vẽ spec stv.dwg/1.0 thành DXF/DWG chuẩn TCVN.

Backend:
- dxf (mặc định): ezdxf ghi DXF, không cần AutoCAD. Đích .dwg thì mở phiên AutoCAD riêng để chuyển DXF → DWG.
- com: vẽ trực tiếp trong AutoCAD qua COM (phiên riêng; --attach để gắn phiên đang mở).

Ví dụ:
  py -3.14 scripts/draw_spec.py --spec samples/mau_toi_thieu.json --out outputs/mau.dxf
  py -3.14 scripts/draw_spec.py --spec samples/mau_toi_thieu.json --out outputs/mau.dwg --backend com
  py -3.14 scripts/draw_spec.py --spec samples/mau_toi_thieu.json --dry-run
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


def dim_text(e, measured):
    """Chữ kích thước giữ trị số đo '<>' khi chữ trong spec trùng trị số đo (tiền tố như 'Ø', '2×Ø' giữ lại:
    'Ø<>'); khác thì override nguyên văn và báo."""
    txt = e.get("text")
    if not txt:
        return "<>", None
    tol = float(e.get("text_tolerance", 0.01))
    m = re.fullmatch(r"\s*(\S*?)\s*(-?\d+(?:[.,]\d+)?)\s*", str(txt))
    if m and abs(float(m.group(2).replace(",", ".")) - measured) <= tol:
        prefix = m.group(1)
        return ("<>" if prefix in ("", AUTO_PREFIX.get(e["type"])) else prefix + "<>"), None
    return str(txt), f"chữ '{txt}' khác trị số đo {measured:.4g} → override"


def _dist_to_line(p, a, b):
    ax, ay = a[:2]
    bx, by = b[:2]
    L = math.hypot(bx - ax, by - ay)
    return ((bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)) / L


def _measure(e):
    t = e["type"]
    if t == "linear_dimension":
        ang = math.radians(float(e.get("angle", 0)))
        dx, dy = e["p2"][0] - e["p1"][0], e["p2"][1] - e["p1"][1]
        return abs(dx * math.cos(ang) + dy * math.sin(ang))
    if t == "aligned_dimension":
        return math.dist(e["p1"][:2], e["p2"][:2])
    r = math.dist(e["center"][:2], e["chord"][:2])
    return r if t == "radial_dimension" else 2 * r


# ---------------------------------------------------------------- writer ezdxf

class DxfWriter:
    def __init__(self, units, group, extra_layers):
        import ezdxf
        self.doc = ezdxf.new("R2018", setup=False)
        self.values = tcvn_setup.setup_dxf(self.doc, group, extra_layers)
        self.doc.header["$INSUNITS"] = specmod.UNITS.get(units, 4)
        self.msp = self.doc.modelspace()
        t = config.tcvn_cad()
        self.text_style = t["text_style"]["ten"]
        self.dim_style = t["dim_style"]["ten"]
        self.text_h = t["text_style"]["kho_chu_mac_dinh"]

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
                             "rotation": float(e.get("rotation", 0))}
        self.msp.add_text(str(e["text"]), dxfattribs=a).set_placement(e["point"][:2])

    def mtext(self, e):
        a = self._attr(e) | {"style": e.get("text_style", self.text_style),
                             "char_height": float(e.get("height", self.text_h)), "width": float(e["width"]),
                             "insert": e["point"][:2], "rotation": float(e.get("rotation", 0))}
        self.msp.add_mtext(str(e["text"]), dxfattribs=a)

    def dimension(self, e):
        t = e["type"]
        text, note = dim_text(e, _measure(e))
        a = self._attr(e)
        if t == "linear_dimension":
            d = self.msp.add_linear_dim(base=e["dimline"][:2], p1=e["p1"][:2], p2=e["p2"][:2], text=text,
                                        angle=float(e.get("angle", 0)), dimstyle=self.dim_style, dxfattribs=a)
        elif t == "aligned_dimension":
            dist = _dist_to_line(e["dimline"], e["p1"], e["p2"])
            d = self.msp.add_aligned_dim(p1=e["p1"][:2], p2=e["p2"][:2], distance=dist, text=text,
                                         dimstyle=self.dim_style, dxfattribs=a)
        elif t == "radial_dimension":
            d = self.msp.add_radius_dim(center=e["center"][:2], mpoint=e["chord"][:2], text=text,
                                        dimstyle=self.dim_style, dxfattribs=a)
        else:
            d = self.msp.add_diameter_dim(center=e["center"][:2], mpoint=e["chord"][:2], text=text,
                                          dimstyle=self.dim_style, dxfattribs=a)
        d.render()
        return note

    def save(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.doc.saveas(path)
        return Path(path)


def center_mark_lines(e):
    """Hai đường tâm cắt nhau; size = tổng chiều dài mỗi đường (mặc định 2·r + 2·3 mm nếu có radius)."""
    cx, cy = e["center"][:2]
    size = float(e.get("size") or (2 * float(e.get("radius", 5)) + 6))
    h = size / 2
    return [((cx - h, cy), (cx + h, cy)), ((cx, cy - h), (cx, cy + h))]


# ---------------------------------------------------------------- writer AutoCAD COM

class ComWriter:
    def __init__(self, session, units, group, extra_layers):
        from lib import acad_link
        self.al = acad_link
        self.session = session
        self.doc = session.new_document()
        self.values, self.warnings = tcvn_setup.setup_com(self.doc, group, extra_layers)
        acad_link.com_retry(lambda: self.doc.SetVariable("INSUNITS", specmod.UNITS.get(units, 4)))
        self.ms = self.doc.ModelSpace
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
        text, note = dim_text(e, _measure(e))
        if t == "linear_dimension":
            obj = self._call(lambda: self.ms.AddDimRotated(P(e["p1"]), P(e["p2"]), P(e["dimline"]),
                                                           math.radians(float(e.get("angle", 0)))))
        elif t == "aligned_dimension":
            obj = self._call(lambda: self.ms.AddDimAligned(P(e["p1"]), P(e["p2"]), P(e["dimline"])))
        elif t == "radial_dimension":
            obj = self._call(lambda: self.ms.AddDimRadial(P(e["center"]), P(e["chord"]),
                                                          float(e.get("leader", 0))))
        else:
            cx, cy = e["center"][:2]
            far = (2 * cx - e["chord"][0], 2 * cy - e["chord"][1])
            obj = self._call(lambda: self.ms.AddDimDiametric(P(e["chord"]), P(far), float(e.get("leader", 0))))
        if text != "<>":
            obj.TextOverride = text
        self._props(obj, e)
        return note

    def save(self, path):
        return self.session.save_as(self.doc, path)


# ---------------------------------------------------------------- điều phối

def render(spec, writer, rep):
    omit = set(spec.get("validation", {}).get("forbidden_entity_types", []))
    if spec["metadata"].get("profile") == "geometry-only":
        omit |= specmod.ANNOTATION_TYPES
    made, skipped = Counter(), Counter()
    for i, e in enumerate(spec["entities"]):
        t = e["type"]
        tag = e.get("id") or f"#{i}"
        if t in omit:
            skipped[t] += 1
            continue
        if t.endswith("_dimension"):
            note = writer.dimension(e)
            if note:
                rep.warn(f"chu_kich_thuoc:{tag}", note)
        else:
            getattr(writer, t)(e)
        made[t] += 1
    rep.metrics.update({"da_ve": dict(made), "bo_qua": dict(skipped), "tong_da_ve": sum(made.values())})


def run(spec_path, out=None, backend="dxf", group=None, dry_run=False, attach=False, version=None, report_path=None):
    spec = specmod.load(spec_path)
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
    out = Path(out)
    units = meta.get("units", "mm")
    extra = spec.get("layers", [])
    kn = config.tcvn_cad()["dim_style"]["_kn"] + [config.tcvn_cad()["ltscale"]["_kn"]]
    rep.assumptions.extend(kn)
    if backend == "dxf":
        w = DxfWriter(units, grp, extra)
        render(spec, w, rep)
        if out.suffix.lower() == ".dwg":
            dxf = w.save(out.with_suffix(".dxf"))
            from lib.acad_link import ComSession
            with ComSession(version=version, attach=attach) as s:
                s.convert(dxf, out)
            rep.metrics["dxf_trung_gian"] = str(dxf)
        else:
            w.save(out)
    elif backend == "com":
        from lib.acad_link import ComSession
        with ComSession(version=version, attach=attach) as s:
            w = ComWriter(s, units, grp, extra)
            for msg in w.warnings:
                rep.warn("thiet_lap_tcvn", msg)
            render(spec, w, rep)
            w.save(out)
    else:
        raise SystemExit(f"backend chưa hỗ trợ: {backend} (MCP sẽ thêm khi có danh sách tool nodal-acad)")
    rep.check("file_ra", out.is_file() and out.stat().st_size > 0, f"{out}")
    rep.metrics["file_ra"] = str(out)
    if report_path:
        rep.write(report_path)
    return rep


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
    a = ap.parse_args(argv)
    rep = run(a.spec, a.out, a.backend, a.nhom_net, a.dry_run, a.attach, a.version, a.report)
    print(rep.summary())
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
