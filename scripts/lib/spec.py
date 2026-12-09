# -*- coding: utf-8 -*-
"""Spec stv.dwg/1.0: đọc, gán giá trị mặc định, kiểm trước khi vẽ (references/R1_spec-stv-dwg.md).

Mọi luồng (PDF, ảnh, thiết kế) đều sinh spec này rồi vẽ bằng draw_spec.py."""
import json
import math
from collections import Counter
from pathlib import Path

from . import config
from .report import Report

SCHEMA = "stv.dwg/1.0"
UNITS = {"unitless": 0, "in": 1, "ft": 2, "mm": 4, "cm": 5, "m": 6}
PROFILES = ("thiet-ke", "strict-dimensioned", "general", "hybrid", "visual-trace", "geometry-only")
EVIDENCE = ("known", "scaled", "inferred", "unreadable")
CAL_METHODS = ("dimension-anchor", "affine", "homography", "sheet-scale", "vector-pdf", "visual-only")
ANNOTATION_TYPES = {"text", "mtext", "linear_dimension", "aligned_dimension", "radial_dimension",
                    "diameter_dimension", "angular_dimension"}
DIM_SUPPRESS = ("ext1", "ext2", "dim1", "dim2")

# Trường bắt buộc theo loại entity (tọa độ CAD, góc theo độ)
ENTITY_FIELDS = {
    "line": ("start", "end"),
    "polyline": ("points",),
    "rectangle": (),            # p1+p2 hoặc x+y+width+height, kiểm riêng
    "circle": ("center", "radius"),
    "arc": ("center", "radius", "start_angle", "end_angle"),
    "center_mark": ("center",),
    "text": ("text", "point"),
    "mtext": ("text", "point", "width"),
    "linear_dimension": ("p1", "p2", "dimline"),
    "aligned_dimension": ("p1", "p2", "dimline"),
    "radial_dimension": ("center", "chord"),
    "diameter_dimension": ("center", "chord"),
    "angular_dimension": ("center", "p1", "p2", "dimline"),
}
POINT_FIELDS = ("start", "end", "center", "point", "p1", "p2", "dimline", "chord", "text_point")
POSITIVE_FIELDS = ("radius", "height", "width", "size", "width_factor")


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        spec = json.load(f)
    return normalize(spec)


def normalize(spec):
    """Nhận cả spec image-redraw v2 cũ (schema_version 2.0): chỉ gắn schema, giữ nguyên nội dung."""
    if "schema" not in spec and str(spec.get("schema_version", "")).startswith("2"):
        spec["schema"] = SCHEMA
        spec.setdefault("_chuyen_doi", "từ image-redraw spec v2")
    spec.setdefault("metadata", {})
    for key in ("views", "calibration", "constraints", "layers", "entities"):
        spec.setdefault(key, [])
    spec.setdefault("validation", {})
    return spec


def khung_of(meta):
    """metadata.khung chuẩn hóa: True → khung theo kho_giay; dict giữ khóa kho, mau, goc, thuoc_tinh. None = không có."""
    kh = meta.get("khung")
    if not kh:
        return None
    if kh is True:
        kh = {}
    out = dict(kh)
    out.setdefault("kho", meta.get("kho_giay") or config.site()["ban_ve"]["kho_giay_mac_dinh"])
    out["kho"] = str(out["kho"]).upper()
    if not out.get("mau"):
        from . import khung as khmod
        out["mau"] = khmod.default_mau(out["kho"])
    out.setdefault("goc", [0.0, 0.0])
    return out


def layer_of(entity):
    """Layer của entity: khai báo trong spec, không có thì theo loại (data/tcvn_cad.json)."""
    if entity.get("layer"):
        return entity["layer"]
    return config.tcvn_cad()["layer_mac_dinh_theo_loai"].get(entity.get("type"), "Net dam")


def finite(v):
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def is_point(p):
    return isinstance(p, (list, tuple)) and len(p) in (2, 3) and all(finite(c) for c in p)


def rect_corners(e):
    if "p1" in e and "p2" in e:
        (x1, y1), (x2, y2) = e["p1"][:2], e["p2"][:2]
    else:
        x1, y1 = float(e["x"]), float(e["y"])
        x2, y2 = x1 + float(e["width"]), y1 + float(e["height"])
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


def entity_attr(e, attr):
    """Trị số hình học dùng trong ràng buộc: radius, diameter, length, width, height, dx, dy, x, y."""
    t = e.get("type")
    if attr in ("radius", "diameter") and t in ("circle", "arc"):
        r = float(e["radius"])
        return r if attr == "radius" else 2 * r
    if t == "line":
        (x1, y1), (x2, y2) = e["start"][:2], e["end"][:2]
        return {"length": math.hypot(x2 - x1, y2 - y1), "dx": abs(x2 - x1), "dy": abs(y2 - y1)}[attr]
    if t == "rectangle":
        c = rect_corners(e)
        w, h = abs(c[1][0] - c[0][0]), abs(c[2][1] - c[1][1])
        return {"width": w, "height": h, "dx": w, "dy": h}[attr]
    if attr in ("x", "y") and "center" in e:
        return float(e["center"][0 if attr == "x" else 1])
    raise KeyError(f"{e.get('id')}: không có thuộc tính '{attr}' cho loại {t}")


def _term(v, by_id):
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and "." in v:
        eid, attr = v.rsplit(".", 1)
        if eid not in by_id:
            raise KeyError(f"không có entity '{eid}'")
        return entity_attr(by_id[eid], attr)
    raise ValueError(f"số hạng không hợp lệ: {v!r}")


def _direction(e):
    (x1, y1), (x2, y2) = e["start"][:2], e["end"][:2]
    L = math.hypot(x2 - x1, y2 - y1)
    if L == 0:
        raise ValueError(f"{e.get('id')}: đoạn thẳng dài 0")
    return (x2 - x1) / L, (y2 - y1) / L


def eval_constraint(c, by_id):
    """Trả (đạt, chênh lệch, mô tả)."""
    t = c.get("type")
    tol = float(c.get("absolute_tolerance", c.get("tolerance", 0.01)))
    if t in ("sum", "difference", "equality"):
        terms = [_term(v, by_id) for v in c["terms"]]
        expected = _term(c["expected"], by_id)
        if t == "sum":
            got = sum(terms)
        elif t == "difference":
            got = terms[0] - sum(terms[1:])
        else:
            dev = max(abs(v - expected) for v in terms)
            return dev <= tol, dev, f"max|terms − {expected:g}| = {dev:.4g}"
        dev = abs(got - expected)
        return dev <= tol, dev, f"{t} = {got:.6g}, kỳ vọng {expected:.6g}"
    if t in ("parallel", "perpendicular"):
        a, b = (by_id[i] for i in c["entities"])
        ua, ub = _direction(a), _direction(b)
        cross = abs(ua[0] * ub[1] - ua[1] * ub[0])
        dot = abs(ua[0] * ub[0] + ua[1] * ub[1])
        ang_tol = float(c.get("angle_tolerance_deg", 0.05))
        dev = math.degrees(math.asin(min(1.0, cross if t == "parallel" else dot)))
        return dev <= ang_tol, dev, f"lệch góc {dev:.4g}°"
    if t == "concentric":
        a, b = (by_id[i] for i in c["entities"])
        dev = math.dist(a["center"][:2], b["center"][:2])
        return dev <= tol, dev, f"lệch tâm {dev:.4g}"
    if t == "equal_radius":
        rs = [float(by_id[i]["radius"]) for i in c["entities"]]
        dev = max(rs) - min(rs)
        return dev <= tol, dev, f"chênh bán kính {dev:.4g}"
    raise ValueError(f"loại ràng buộc chưa hỗ trợ: {t}")


def validate(spec, profile=None, spec_path=None):
    """Kiểm spec trước khi mở AutoCAD. Trả Report."""
    meta = spec.get("metadata", {})
    profile = profile or meta.get("profile") or "general"
    rep = Report("stv.validate_spec", profile, [spec_path] if spec_path else [])
    rep.check("schema", spec.get("schema") == SCHEMA, f"schema = {spec.get('schema')!r}, cần {SCHEMA}")
    rep.check("profile", profile in PROFILES, f"profile = {profile!r}")
    units = meta.get("units", "unitless")
    rep.check("units", units in UNITS, f"units = {units!r}")
    if profile in ("strict-dimensioned", "thiet-ke"):
        rep.check("units_vat_ly", units != "unitless", "profile cần đơn vị vật lý", "chan")
    if "drawing_scale" in meta:
        rep.check("drawing_scale", finite(meta["drawing_scale"]) and float(meta["drawing_scale"]) > 0,
                  f"drawing_scale = {meta['drawing_scale']!r} (hệ số mm thật / mm giấy, > 0)")
    kh = khung_of(meta)
    if kh is not None:
        from . import khung as khmod
        rep.check("khung:kho", str(kh.get("kho", "")).upper() in khmod.data()["kho_giay"],
                  f"khổ {kh.get('kho')!r} (A0–A4)")
        rep.check("khung:mau", kh.get("mau") in khmod.data()["khung_ten"], f"mẫu khung tên {kh.get('mau')!r} (TK, BK)")
        g = kh.get("goc", [0, 0])
        rep.check("khung:goc", is_point(g), f"goc = {g!r}")

    entities = spec.get("entities", [])
    rep.check("co_entity", bool(entities), "spec không có entity nào")
    ids = [e.get("id") for e in entities if e.get("id")]
    dup = [i for i, n in Counter(ids).items() if n > 1]
    rep.check("id_duy_nhat", not dup, f"id trùng: {dup}")
    view_ids = {v.get("id") for v in spec.get("views", [])}
    known_layers = set(config.tcvn_cad()["layers"]) | {l.get("name") for l in spec.get("layers", [])} | {"0"}
    omit = set(spec.get("validation", {}).get("forbidden_entity_types", []))
    if profile == "geometry-only":
        omit |= ANNOTATION_TYPES

    counts = Counter()
    for i, e in enumerate(entities):
        tag = e.get("id") or f"#{i}"
        t = e.get("type")
        counts[t] += 1
        if t not in ENTITY_FIELDS:
            rep.check(f"loai:{tag}", False, f"loại entity chưa hỗ trợ: {t!r}")
            continue
        missing = [f for f in ENTITY_FIELDS[t] if f not in e]
        if t == "rectangle" and not ({"p1", "p2"} <= e.keys() or {"x", "y", "width", "height"} <= e.keys()):
            missing.append("p1+p2 | x+y+width+height")
        if missing:
            rep.check(f"truong:{tag}", False, f"{t} thiếu {missing}")
            continue
        bad = [f for f in POINT_FIELDS if f in e and not is_point(e[f])]
        if t == "polyline":
            pts = e["points"]
            if not (isinstance(pts, list) and len(pts) >= 2 and all(is_point(p) for p in pts)):
                bad.append("points")
        if bad:
            rep.check(f"toa_do:{tag}", False, f"tọa độ không hợp lệ: {bad}")
        nonpos = [f for f in POSITIVE_FIELDS if f in e and (not finite(e[f]) or float(e[f]) <= 0)]
        if t == "rectangle" and "width" in e:
            nonpos = [f for f in nonpos if f not in ("width", "height")]
            if float(e["width"]) == 0 or float(e["height"]) == 0:
                nonpos.append("width/height = 0")
        if nonpos:
            rep.check(f"duong:{tag}", False, f"trị số phải dương: {nonpos}")
        if t.endswith("_dimension"):
            if "measure_factor" in e and not (finite(e["measure_factor"]) and float(e["measure_factor"]) > 0):
                rep.check(f"measure_factor:{tag}", False, "measure_factor phải > 0")
            sup = e.get("suppress", [])
            if not (isinstance(sup, list) and set(sup) <= set(DIM_SUPPRESS)):
                rep.check(f"suppress:{tag}", False, f"suppress chỉ gồm {DIM_SUPPRESS}")
            tl = e.get("tolerance")
            if tl is not None and not (isinstance(tl, dict) and all(finite(tl.get(k, 0)) for k in ("upper", "lower"))):
                rep.check(f"tolerance:{tag}", False, "tolerance = {upper, lower} (số)")
        ev = e.get("evidence_level")
        if ev is not None and ev not in EVIDENCE:
            rep.check(f"bang_chung:{tag}", False, f"evidence_level = {ev!r}")
        if "confidence" in e and not (finite(e["confidence"]) and 0 <= float(e["confidence"]) <= 1):
            rep.check(f"tin_cay:{tag}", False, "confidence phải trong [0, 1]")
        if e.get("view_id") and view_ids and e["view_id"] not in view_ids:
            rep.check(f"view:{tag}", False, f"view_id {e['view_id']!r} không có trong views")
        layer = layer_of(e)
        if layer not in known_layers:
            rep.warn(f"layer:{tag}", f"layer {layer!r} không có trong bảng TCVN hay spec.layers; sẽ tạo mới mặc định")
        if t in omit:
            rep.check(f"cam:{tag}", False, f"loại {t} bị cấm ở profile {profile}")
        if ev == "unreadable" and t.endswith("dimension") and not e.get("text"):
            rep.check(f"khong_doc_duoc:{tag}", False, "kích thước unreadable dùng như trị số đã giải", "can_duyet")
        if ev == "inferred" and profile == "strict-dimensioned":
            rep.check(f"suy_doan:{tag}", False, "giá trị suy đoán trong profile strict-dimensioned", "can_duyet")

    for c in spec.get("calibration", []):
        tag = c.get("id", "?")
        sp, cp = c.get("source_points", []), c.get("cad_points", [])
        if c.get("method") in ("vector-pdf", "sheet-scale") and not sp and not cp:
            # tỷ lệ tờ/khung tên: một hệ số, không cần cặp điểm
            rep.check(f"hieu_chuan:{tag}", finite(c.get("value")) and float(c["value"]) > 0,
                      f"value = {c.get('value')!r} (hệ số tỷ lệ > 0)")
        else:
            rep.check(f"hieu_chuan:{tag}", len(sp) == len(cp) and len(sp) >= 2,
                      f"{len(sp)} điểm nguồn / {len(cp)} điểm CAD (cần bằng nhau, ≥ 2)")
        if c.get("method") not in CAL_METHODS:
            rep.check(f"hieu_chuan_pp:{tag}", False, f"method = {c.get('method')!r}")
    if profile == "strict-dimensioned":
        anchored = {c.get("view_id") for c in spec.get("calibration", [])
                    if c.get("evidence_level") in ("known", "scaled")}
        for vid in view_ids or {None}:
            rep.check(f"neo_view:{vid}", vid in anchored or (not view_ids and anchored),
                      "view thiếu mốc hiệu chuẩn known/scaled", "chan")

    by_id = {e["id"]: e for e in entities if e.get("id")}
    for c in spec.get("constraints", []):
        tag = c.get("id", "?")
        try:
            ok, dev, msg = eval_constraint(c, by_id)
            rep.check(f"rang_buoc:{tag}", ok, msg)
        except (KeyError, ValueError, TypeError) as exc:
            rep.check(f"rang_buoc:{tag}", False, f"không đánh giá được: {exc}")

    required = spec.get("validation", {}).get("required_layers", [])
    used = {layer_of(e) for e in entities}
    for name in required:
        rep.check(f"layer_bat_buoc:{name}", name in used, "không có entity nào trên layer này")

    rep.metrics = {"so_entity": len(entities), "theo_loai": dict(counts),
                   "theo_bang_chung": dict(Counter(e.get("evidence_level", "khong_ghi") for e in entities))}
    return rep


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Kiểm spec stv.dwg/1.0 trước khi vẽ.")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--profile", choices=PROFILES)
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    spec = load(a.spec)
    rep = validate(spec, a.profile, a.spec)
    if a.report:
        rep.write(a.report)
    print(rep.summary())
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
