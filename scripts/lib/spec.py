# -*- coding: utf-8 -*-
"""Spec stv.dwg/1.0: đọc, gán giá trị mặc định, kiểm trước khi vẽ (references/R1_spec-stv-dwg.md).

Mọi luồng (PDF, ảnh, thiết kế) đều sinh spec này rồi vẽ bằng draw_spec.py."""
import copy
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
                    "diameter_dimension", "angular_dimension", "mleader", "balloon", "roughness", "gdt",
                    "parts_list"}
TEXT_ALIGN = ("trai", "trai_giua", "giua", "phai_giua")
ROUGHNESS_KINDS = ("co_ban", "cat_got", "khong_cat")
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
    "hatch": ("boundary",),
    "spline": ("points",),
    "ellipse": ("center", "major_axis", "ratio"),
    "mleader": ("text", "points"),
    "balloon": ("number", "points"),
    "roughness": ("point",),
    "gdt": ("point", "frames"),
    "parts_list": ("rows",),
    "table": ("origin", "col_widths", "row_heights"),
    "insert": ("name", "point"),
    "solid3d": ("op", "bien_dang"),
}
SOLID_OPS = ("dun", "xoay")
BOOL_OPS = ("cong", "tru", "giao")
# spec image-redraw v2 (repo tham khảo): layer tiếng Anh → layer TCVN; layer khác giữ tên, tự khai báo
V2_LAYERS = {"OBJECT": "Net dam", "HIDDEN": "Net khuat", "CENTER": "Duong tam", "DIM": "Kich thuoc", "TEXT": "Chu",
             "BORDER": "Khung ten", "TABLE": "Net manh", "CONSTRUCTION": "Phu tro", "ASSUMPTION": "Gia dinh"}
POINT_FIELDS = ("start", "end", "center", "point", "p1", "p2", "dimline", "chord", "text_point", "major_axis")
POSITIVE_FIELDS = ("radius", "height", "width", "size", "width_factor")


def load(path, overrides=None):
    """overrides: {tham số: giá trị} thay cho khối params (draw_spec --param L=200)."""
    with open(path, "r", encoding="utf-8") as f:
        spec = json.load(f)
    return normalize(spec, overrides)


def normalize(spec, overrides=None, resolve=True):
    """Gán mặc định. Nhận cả spec image-redraw v2 (schema_version 2.0, repo tham khảo): gắn schema, đổi entity
    `leader` → `mleader`, layer OBJECT/DIM/CENTER/TEXT… → layer TCVN, khai báo layer lạ, bỏ linetype không có."""
    if "schema" not in spec and str(spec.get("schema_version", "")).startswith("2"):
        spec["schema"] = SCHEMA
        spec.setdefault("_chuyen_doi", "từ image-redraw spec v2")
        _from_v2(spec)
    spec.setdefault("metadata", {})
    for key in ("views", "calibration", "constraints", "layers", "entities"):
        spec.setdefault(key, [])
    spec.setdefault("validation", {})
    for e in spec["entities"]:
        if e.get("type") == "leader":          # leader v2 = đường dẫn + chữ → MULTILEADER có mũi tên
            e["type"] = "mleader"
            e.setdefault("text", "")
            e.setdefault("dau", "mui_ten")
            if "text_height" in e:
                e.setdefault("height", e.pop("text_height"))
    if resolve:
        _resolve(spec, overrides)
    return spec


def _resolve(spec, overrides=None):
    """Thay biểu thức "=…" bằng số theo khối params (lib/bieu_thuc.py). Lỗi ghi vào spec['_loi_bieu_thuc']."""
    from . import bieu_thuc as bt
    if spec.get("_params_resolved") is not None and not overrides:
        return
    errors = []
    try:
        params = bt.resolve_params(spec.get("params"), overrides)
    except (bt.BieuThucLoi, TypeError, ValueError) as exc:
        params = {}
        errors.append(f"params: {exc}")
    for key in ("entities", "constraints", "blocks", "metadata"):
        if key in spec:
            spec[key], errors = bt.substitute(spec[key], params, key, errors)
    spec["_params_resolved"] = params
    spec["_loi_bieu_thuc"] = errors


def _from_v2(spec):
    notes = []
    tcvn = config.tcvn_cad()
    known_lt = {n for n in tcvn["linetypes"] if not n.startswith("_")} | {"Continuous", "CONTINUOUS", "BYLAYER"}
    declared = {}
    for l in spec.get("layers", []):
        name = V2_LAYERS.get(str(l.get("name", "")).upper())
        if name is None:
            lt = l.get("linetype", "Continuous")
            declared[l["name"]] = {"name": l["name"], "color": abs(int(l.get("color", 7))),
                                   "linetype": lt if lt in known_lt else "Continuous", "net": "manh"}
    renamed = {}
    for e in spec.get("entities", []):
        lay = e.get("layer")
        if lay and lay.upper() in V2_LAYERS:
            renamed[lay] = V2_LAYERS[lay.upper()]
            e["layer"] = V2_LAYERS[lay.upper()]
        elif lay and lay not in tcvn["layers"] and lay not in declared:
            declared[lay] = {"name": lay, "color": 7, "linetype": "Continuous", "net": "manh"}
        if "linetype" in e and e["linetype"] not in known_lt:
            notes.append(f"{e.get('id')}: bỏ linetype {e.pop('linetype')!r}")
        if e.get("type") == "table":
            e.setdefault("text_height", 3.0)
    spec["layers"] = list(declared.values())
    val = spec.setdefault("validation", {})
    if val.get("required_layers"):
        val["required_layers"] = [V2_LAYERS.get(str(n).upper(), n) for n in val["required_layers"]]
    meta = spec.setdefault("metadata", {})
    ts = meta.pop("text_style", None)       # kiểu chữ theo TCVN (Arial nghiêng); font khác: draw_spec --font
    if renamed:
        notes.insert(0, "layer v2 → TCVN: " + ", ".join(f"{a} → {b}" for a, b in sorted(renamed.items())))
    if ts:
        notes.append(f"bỏ metadata.text_style {ts!r}: chữ dùng kiểu TCVN (Arial nghiêng); giữ font cũ thì vẽ với --font")
    if declared:
        notes.append("layer không thuộc bảng v2, giữ tên và tự khai báo: " + ", ".join(sorted(declared)))
    spec["_ghi_chu_v2"] = notes


def khung_list(meta):
    """metadata.khung chuẩn hóa thành danh sách (nhiều tờ trên một model: bảng kê nhiều trang)."""
    kh = meta.get("khung")
    if not kh:
        return []
    items = kh if isinstance(kh, list) else [kh]
    return [_khung_one(meta, x) for x in items]


def khung_of(meta):
    """Khung đầu tiên (hoặc None)."""
    lst = khung_list(meta)
    return lst[0] if lst else None


def _khung_one(meta, kh):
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
    if t == "trong_bao":
        box = c["bao"]
        if isinstance(box, str):
            box = entity_bbox(by_id[box])
        ids = [i for i in by_id if i != c["bao"]] if c.get("entities", "*") == "*" else c["entities"]
        out = []
        for i in ids:
            b = entity_bbox(by_id[i])
            if b and (b[0] < box[0] - tol or b[1] < box[1] - tol or b[2] > box[2] + tol or b[3] > box[3] + tol):
                out.append(i)
        return not out, float(len(out)), f"ra ngoài bao {list(box)}: {out}" if out else "trong bao"
    if t == "khong_chong":
        ids = c["entities"]
        polys = {i: entity_polygon(by_id[i]) for i in ids}
        bad = [i for i, pg in polys.items() if pg is None]
        if bad:
            raise ValueError(f"không phải hình kín: {bad}")
        hit = [(a, b) for k, a in enumerate(ids) for b in ids[k + 1:] if _overlap(polys[a], polys[b], tol)]
        return not hit, float(len(hit)), f"chồng nhau: {hit}" if hit else "không chồng"
    raise ValueError(f"loại ràng buộc chưa hỗ trợ: {t}")


def _arc_pts(cx, cy, r, a0, a1, n=72):
    if a1 <= a0:
        a1 += 360
    k = max(int(n * (a1 - a0) / 360), 2)
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / k)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / k))) for i in range(k + 1)]


def entity_points(e):
    """Điểm đặc trưng (để tính bao) của entity hình học; None nếu không áp dụng."""
    t = e.get("type")
    if t == "line":
        return [tuple(e["start"][:2]), tuple(e["end"][:2])]
    if t in ("polyline", "spline"):
        return [tuple(p[:2]) for p in e["points"]]
    if t == "rectangle":
        return [tuple(p) for p in rect_corners(e)]
    if t == "circle":
        return _arc_pts(e["center"][0], e["center"][1], float(e["radius"]), 0, 360)
    if t == "arc":
        return _arc_pts(e["center"][0], e["center"][1], float(e["radius"]), float(e["start_angle"]),
                        float(e["end_angle"]))
    if t == "hatch":
        return [tuple(p[:2]) for loop in e["boundary"] for p in loop]
    if "point" in e:
        return [tuple(e["point"][:2])]
    return None


def entity_bbox(e):
    pts = entity_points(e)
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


def entity_polygon(e):
    t = e.get("type")
    if t == "circle":
        return _arc_pts(e["center"][0], e["center"][1], float(e["radius"]), 0, 360)[:-1]
    if t == "rectangle":
        return [tuple(p) for p in rect_corners(e)]
    if t == "polyline" and e.get("closed"):
        return [tuple(p[:2]) for p in e["points"]]
    return None


def _inside(pt, poly):
    x, y = pt
    c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _overlap(p, q, tol):
    """Hai đa giác chồng nhau thật sự (cạnh cắt nhau hoặc một đỉnh nằm hẳn trong hình kia); chạm biên không tính."""
    for a1, a2 in zip(p, p[1:] + p[:1]):
        for b1, b2 in zip(q, q[1:] + q[:1]):
            d1, d2 = _cross(b1, b2, a1), _cross(b1, b2, a2)
            d3, d4 = _cross(a1, a2, b1), _cross(a1, a2, b2)
            eps = tol * max(math.dist(a1, a2), math.dist(b1, b2), 1e-9)
            if ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and \
                    ((d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps)):
                return True
    cq = (sum(x for x, _ in q) / len(q), sum(y for _, y in q) / len(q))
    cp = (sum(x for x, _ in p) / len(p), sum(y for _, y in p) / len(p))
    return _inside(cq, p) or _inside(cp, q)


LOW_CONFIDENCE = 0.6
MARK_LAYER = "Gia dinh"                                # layer TCVN cho nét suy đoán chờ duyệt (không in)
_NO_MARK = {"insert", "table", "parts_list", "solid3d"}


def _needs_review(e):
    c = e.get("confidence")
    low = c is not None and finite(c) and float(c) < LOW_CONFIDENCE
    return low, e.get("evidence_level") in ("inferred", "unreadable")


def review_list(spec):
    """Id entity cần người xem: confidence < 0,6 (tin_cay_thap) và evidence inferred/unreadable (suy_doan)."""
    out = {"tin_cay_thap": [], "suy_doan": []}
    for i, e in enumerate(spec.get("entities", [])):
        low, inf = _needs_review(e)
        tag = e.get("id") or f"#{i}"
        if low:
            out["tin_cay_thap"].append(tag)
        if inf:
            out["suy_doan"].append(tag)
    return out


def marked_copies(spec):
    """Bản sao các entity cần xem (tin cậy thấp hoặc suy đoán) trên layer Gia dinh: đè lên bản gốc bằng màu layer
    (đỏ, không in) để thấy ngay trong AutoCAD. Bản gốc giữ nguyên layer. Bỏ block, bảng, khối 3D."""
    out = []
    for i, e in enumerate(spec.get("entities", [])):
        if e.get("type") in _NO_MARK or not any(_needs_review(e)):
            continue
        c = copy.deepcopy(e)
        c["id"] = f"{e.get('id') or '#' + str(i)}~gd"
        c["layer"] = MARK_LAYER
        for k in ("color", "linetype", "lineweight"):
            c.pop(k, None)
        out.append(c)
    return out


def validate(spec, profile=None, spec_path=None):
    """Kiểm spec trước khi mở AutoCAD. Trả Report."""
    meta = spec.get("metadata", {})
    profile = profile or meta.get("profile") or "general"
    rep = Report("stv.validate_spec", profile, [spec_path] if spec_path else [])
    rep.check("schema", spec.get("schema") == SCHEMA, f"schema = {spec.get('schema')!r}, cần {SCHEMA}")
    if spec.get("_chuyen_doi"):
        notes = spec.get("_ghi_chu_v2") or []
        rep.assumptions.append(f"Spec {spec['_chuyen_doi']}" + (": " + "; ".join(notes) if notes else ""))
        rep.metrics["chuyen_doi_v2"] = notes
    rep.check("profile", profile in PROFILES, f"profile = {profile!r}")
    units = meta.get("units", "unitless")
    rep.check("units", units in UNITS, f"units = {units!r}")
    if profile in ("strict-dimensioned", "thiet-ke"):
        rep.check("units_vat_ly", units != "unitless", "profile cần đơn vị vật lý", "chan")
    if "drawing_scale" in meta:
        rep.check("drawing_scale", finite(meta["drawing_scale"]) and float(meta["drawing_scale"]) > 0,
                  f"drawing_scale = {meta['drawing_scale']!r} (hệ số mm thật / mm giấy, > 0)")
    for n, kh in enumerate(khung_list(meta)):
        from . import khung as khmod
        rep.check(f"khung{n}:kho", str(kh.get("kho", "")).upper() in khmod.data()["kho_giay"],
                  f"khổ {kh.get('kho')!r} (A0–A4)")
        rep.check(f"khung{n}:mau", kh.get("mau") in khmod.data()["khung_ten"],
                  f"mẫu khung tên {kh.get('mau')!r} (TK, BK)")
        g = kh.get("goc", [0, 0])
        rep.check(f"khung{n}:goc", is_point(g), f"goc = {g!r}")
    if any(e.get("type") == "parts_list" and e.get("vi_tri", "tren_khung_ten") == "tren_khung_ten"
           for e in spec.get("entities", [])):
        rep.check("bang_ke:khung", bool(khung_list(meta)), "parts_list đặt trên khung tên cần metadata.khung")

    for msg in spec.get("_loi_bieu_thuc", []):
        rep.check("bieu_thuc", False, msg)
    blocks = spec.get("blocks") or spec.get("_blocks_ref") or {}
    for bname, b in (spec.get("blocks") or {}).items():
        sub = validate({"schema": SCHEMA, "metadata": {"units": meta.get("units", "mm"), "profile": "general"},
                        "entities": b.get("entities", []), "layers": spec.get("layers", []), "_blocks_ref": blocks,
                        "_params_resolved": {}}, "general")
        for c in sub.checks:
            if not c["ok"] and c["name"] not in ("co_entity",):
                rep.check(f"block:{bname}:{c['name']}", False, c["detail"], c["level"])
        for a in b.get("attdefs", []):
            rep.check(f"block:{bname}:attdef", bool(a.get("tag")) and is_point(a.get("point", [0, 0])),
                      f"attdef cần tag và point: {a}")
    if spec.get("_params_resolved"):
        rep.metrics["params"] = spec["_params_resolved"]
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
        if t in ("polyline", "spline", "mleader", "balloon"):
            pts = e["points"]
            if not (isinstance(pts, list) and len(pts) >= 2 and all(is_point(p) for p in pts)):
                bad.append("points")
        if t == "hatch":
            loops = e["boundary"]
            if not (isinstance(loops, list) and loops and all(isinstance(l, list) and len(l) >= 3 and
                                                              all(is_point(p) for p in l) for l in loops)):
                bad.append("boundary (danh sách vòng, mỗi vòng ≥ 3 điểm)")
        if t == "text" and e.get("align", "trai") not in TEXT_ALIGN:
            bad.append(f"align ∈ {TEXT_ALIGN}")
        if t == "roughness" and e.get("kieu", "cat_got") not in ROUGHNESS_KINDS:
            bad.append(f"kieu ∈ {ROUGHNESS_KINDS}")
        if t == "ellipse" and not (finite(e["ratio"]) and 0 < float(e["ratio"]) <= 1):
            bad.append("ratio ∈ (0, 1]")
        if t == "gdt":
            from . import ky_hieu
            try:
                ky_hieu.gdt_content(e["frames"])
            except (ValueError, KeyError, TypeError) as exc:
                bad.append(f"frames: {exc}")
        if t == "parts_list" and not (isinstance(e["rows"], list) and all(isinstance(r, dict) for r in e["rows"])):
            bad.append("rows (danh sách dict)")
        if t == "insert" and e["name"] not in blocks:
            rep.check(f"block:{tag}", False, f"block {e['name']!r} không có trong spec.blocks", "canh_bao")
        if t == "solid3d":
            if e["op"] not in SOLID_OPS:
                bad.append(f"op ∈ {SOLID_OPS}")
            bd = e["bien_dang"]
            if not (isinstance(bd, dict) and ("ref" in bd or "points" in bd or ("center" in bd and "radius" in bd))):
                bad.append("bien_dang = {ref} | {points} | {center, radius}")
            if e["op"] == "dun" and not (finite(e.get("chieu_cao")) and float(e.get("chieu_cao")) != 0):
                bad.append("chieu_cao ≠ 0")
            if e["op"] == "xoay" and not (isinstance(e.get("truc"), list) and len(e["truc"]) == 2
                                          and all(is_point(p) for p in e["truc"])):
                bad.append("truc = [[x, y], [x, y]]")
            bo = e.get("boolean")
            if bo and not (bo.get("phep") in BOOL_OPS and bo.get("voi")):
                bad.append(f"boolean = {{phep ∈ {BOOL_OPS}, voi: id}}")
        if t == "table":
            ws, hs = e["col_widths"], e["row_heights"]
            if not (isinstance(ws, list) and ws and all(finite(v) and float(v) > 0 for v in ws)):
                bad.append("col_widths (số dương)")
            if not (isinstance(hs, list) and hs and all(finite(v) and float(v) > 0 for v in hs)):
                bad.append("row_heights (số dương)")
            if not is_point(e["origin"]):
                bad.append("origin")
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

    review = review_list(spec)
    if review["tin_cay_thap"]:
        rep.check("tin_cay_thap", False, f"{len(review['tin_cay_thap'])} entity confidence < {LOW_CONFIDENCE}: "
                  f"{review['tin_cay_thap'][:20]} – xem lại (draw_spec --danh-dau-suy-doan để thấy trong AutoCAD)",
                  "canh_bao")
    if review["suy_doan"]:
        rep.check("can_xem_suy_doan", False, f"{len(review['suy_doan'])} entity evidence inferred/unreadable: "
                  f"{review['suy_doan'][:20]}", "thong_tin")
    rep.metrics["can_xem"] = review

    for c in spec.get("calibration", []):
        tag = c.get("id", "?")
        sp, cp = c.get("source_points", []), c.get("cad_points", [])
        if c.get("method") in ("vector-pdf", "sheet-scale", "visual-only") and not sp and not cp:
            # tỷ lệ tờ/khung tên hoặc đồ nét unitless (1 đơn vị = 1 px): một hệ số, không cần cặp điểm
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

    for vid in spec.get("validation", {}).get("required_view_ids", []):
        rep.check(f"view_bat_buoc:{vid}", vid in {v.get("id") for v in spec.get("views", [])},
                  f"thiếu view bắt buộc {vid!r}")
    required = spec.get("validation", {}).get("required_layers", [])
    used = {layer_of(e) for e in entities}
    for name in required:
        rep.check(f"layer_bat_buoc:{name}", name in used, "không có entity nào trên layer này")

    rep.metrics.update({"so_entity": len(entities), "theo_loai": dict(counts),    # giữ chuyen_doi_v2, params, can_xem
                        "theo_bang_chung": dict(Counter(e.get("evidence_level", "khong_ghi") for e in entities))})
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
