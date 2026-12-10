# -*- coding: utf-8 -*-
"""Chồng hình vector DXF đã vẽ ↔ trang PDF gốc (hai chiều) và kiểm DIMENSION.

- Độ phủ (PDF → DXF): điểm lấy mẫu trên mọi nét PDF (trừ nét đã thay bằng DIMENSION) phải nằm trong `tol` (mm
  giấy) của hình DXF. Bắt nét bị mất.
- Độ đúng (DXF → PDF): điểm lấy mẫu trên hình DXF (trừ DIMENSION, chữ) phải nằm trong `tol` của nét PDF; nét đứt
  của PDF được nối liền theo chuỗi gạch. Bắt cung/đường tròn khớp sai, nét thừa.
- DIMENSION: trị số AutoCAD sẽ ghi (đo × DIMLFAC) so với số ghi trên PDF.
Tọa độ DXF đổi về tờ: x_to = X / k0, y_to = H − Y / k0."""
import math
import re

import numpy as np
import shapely
from shapely import STRtree

from . import classify as C

RUN_CLASSES = (C.KHUAT, C.TAM, C.HAI_CHAM)


def _arc_pts(cx, cy, r, a0, a1, step):
    a0, a1 = math.radians(a0), math.radians(a1)
    if a1 <= a0:
        a1 += 2 * math.pi
    n = max(8, int(math.ceil(r * (a1 - a0) / step)))
    t = np.linspace(a0, a1, n + 1)
    return np.column_stack([cx + r * np.cos(t), cy + r * np.sin(t)])


def dxf_geometry(dxf_path, k0, H, step=0.05):
    """Đọc DXF → (danh sách LineString hệ tờ theo layer, danh sách DIMENSION, số TEXT)."""
    import ezdxf
    doc = ezdxf.readfile(str(dxf_path))
    msp = doc.modelspace()

    def T(P):
        P = np.asarray(P, float)[:, :2]
        return np.column_stack([P[:, 0] / k0, H - P[:, 1] / k0])

    geoms, dims, n_text = [], [], 0
    for e in msp:
        t = e.dxftype()
        try:
            if t == "LINE":
                P = T([e.dxf.start, e.dxf.end])
            elif t == "ARC":
                c = e.dxf.center
                P = T(_arc_pts(c[0], c[1], e.dxf.radius, e.dxf.start_angle, e.dxf.end_angle, step * k0))
            elif t == "CIRCLE":
                c = e.dxf.center
                P = T(_arc_pts(c[0], c[1], e.dxf.radius, 0, 360, step * k0))
            elif t == "LWPOLYLINE":
                pts = [p[:2] for p in e.get_points("xy")]
                if e.closed:
                    pts.append(pts[0])
                P = T(pts)
            elif t == "DIMENSION":
                dims.append(e)
                continue
            elif t in ("TEXT", "MTEXT"):
                n_text += 1
                continue
            else:
                continue
        except Exception:
            continue
        if len(P) >= 2:
            geoms.append((e.dxf.layer, shapely.LineString(P)))
    return geoms, dims, n_text


def _sample(ls, step):
    L = ls.length
    if L <= 0:
        return np.asarray(ls.coords)[:1]
    n = max(1, int(math.ceil(L / step)))
    return shapely.get_coordinates(shapely.line_interpolate_point(ls, np.linspace(0, L, n + 1)))


def _samples(lines, step):
    pts = [_sample(ls, step) for ls in lines]
    return np.vstack(pts) if pts else np.zeros((0, 2))


def _pdf_lines(S, skip_ids, continuous_runs):
    """Nét PDF thành LineString (hệ tờ). continuous_runs: thay gạch của nét đứt bằng đoạn liền theo chuỗi."""
    lines, run_seen = [], set()
    for p in S.prims:
        if id(p) in skip_ids or len(p.pts) < 2:
            continue
        info = p.info if isinstance(p.info, dict) and "prims" in p.info else None
        if continuous_runs and info is not None and p.cls in RUN_CLASSES:
            if id(info) in run_seen:
                continue
            run_seen.add(id(info))
            if info["kind"] == "line":
                w = info["w"]
                nrm = np.array([-w[1], w[0]])
                a = nrm * info["rho"] + w * info["t0"]
                b = nrm * info["rho"] + w * info["t1"]
                lines.append(shapely.LineString([a, b]))
            elif info["kind"] == "circle":
                c, r = info["c"], info["r"]
                lines.append(shapely.LineString(_arc_pts(c[0], c[1], r, 0, 360, 0.05)))
            else:
                c, r = info["c"], info["r"]
                lines.append(shapely.LineString(_arc_pts(c[0], c[1], r, math.degrees(info["a0"]),
                                                         math.degrees(info["a1"]), 0.05)))
            continue
        P = p.pts
        if p.closed and not np.allclose(P[0], P[-1]):
            P = np.vstack([P, P[:1]])
        lines.append(shapely.LineString(P))
    return lines


BIG_SAMPLE = 100_000         # trên số điểm mẫu này: tỷ lệ chính xác bằng dwithin, trung vị/p95 ước trên mẫu
BIG_SUBSAMPLE = 20_000


def _segments(targets):
    """Tách polyline thành đoạn 2 điểm: hộp bao gọn nên STRtree lọc tốt; khoảng cách tới polyline = min tới các đoạn,
    kết quả giữ nguyên. Polyline dài (đường viền chữ đã thành nét, hatch) làm query_nearest chậm 10 lần."""
    arrs, rest = [], []
    for g in targets:
        c = shapely.get_coordinates(g)
        if len(c) >= 2:
            arrs.append(np.stack([c[:-1], c[1:]], axis=1))
        else:
            rest.append(g)
    segs = list(shapely.linestrings(np.concatenate(arrs))) if arrs else []
    return np.array(segs + rest, dtype=object)


def _coverage(points, targets, tol):
    if len(points) == 0:
        return {"so_diem": 0}, np.zeros(0)
    if not targets:
        return {"so_diem": int(len(points)), "ty_le_trong_tol": 0.0}, np.full(len(points), np.inf)
    tree = STRtree(_segments(targets))
    pts = shapely.points(points)
    if len(points) <= BIG_SAMPLE:
        _, dist = tree.query_nearest(pts, return_distance=True, all_matches=False)
        d = np.asarray(dist)
        return {"so_diem": int(len(points)), "ty_le_trong_tol": round(float(np.mean(d <= tol)), 5),
                "trung_vi_mm": round(float(np.median(d)), 4), "p95_mm": round(float(np.percentile(d, 95)), 4),
                "max_mm": round(float(d.max()), 3)}, d
    # tờ lớn (A1/A0: ~500 000 điểm): tìm khoảng cách gần nhất cho từng điểm mất ~7 s mỗi chiều. Tỷ lệ trong tol tính
    # chính xác bằng truy vấn dwithin (nhanh ~4 lần); khoảng cách chính xác cho điểm ngoài tol (max, vùng lệch) và
    # cho một mẫu ngẫu nhiên cố định (trung vị, p95 – ước lượng, ghi rõ)
    hit = tree.query(pts, predicate="dwithin", distance=tol)
    d = np.zeros(len(points))
    out = np.ones(len(points), bool)
    out[hit[0]] = False
    if out.any():
        _, dd = tree.query_nearest(pts[out], return_distance=True, all_matches=False)
        d[out] = dd
    sub = np.random.default_rng(0).choice(len(points), BIG_SUBSAMPLE, replace=False)
    _, ds = tree.query_nearest(pts[sub], return_distance=True, all_matches=False)
    ds = np.asarray(ds)
    return {"so_diem": int(len(points)), "ty_le_trong_tol": round(float(np.mean(~out)), 5),
            "trung_vi_mm": round(float(np.median(ds)), 4), "p95_mm": round(float(np.percentile(ds, 95)), 4),
            "max_mm": round(float(max(d.max(), ds.max())), 3),
            "uoc_luong": f"trung vị, p95 trên mẫu {BIG_SUBSAMPLE} điểm; tỷ lệ trong tol và điểm ngoài tol chính xác"}, d


def _clusters(points, d, tol, n=10):
    """Vùng lệch lớn nhất (gom theo ô 5 mm) để người duyệt xem."""
    bad = points[d > tol]
    if len(bad) == 0:
        return []
    cells = {}
    for x, y in bad:
        k = (int(x // 5), int(y // 5))
        cells[k] = cells.get(k, 0) + 1
    top = sorted(cells.items(), key=lambda kv: -kv[1])[:n]
    return [{"o_mm": [k[0] * 5, k[1] * 5, k[0] * 5 + 5, k[1] * 5 + 5], "so_diem": v} for k, v in top]


def compare(S, spec, dxf_path, overlay_png=None, tol=None, step=0.2):
    k0 = float(spec["metadata"].get("drawing_scale", 1.0))
    H = S.H
    tol = tol or max(0.1, 3 * S.q)
    geoms, dims, n_text = dxf_geometry(dxf_path, k0, H)
    lines = [g for _, g in geoms]
    # nét PDF đã thay bằng DIMENSION: lấy lại danh sách từ spec builder qua S (đánh dấu khi build)
    skip = getattr(S, "_consumed_prims", set())
    pdf_raw = _pdf_lines(S, skip, continuous_runs=False)
    pdf_cont = _pdf_lines(S, skip, continuous_runs=True)
    p_pdf = _samples(pdf_raw, step)
    cov, d1 = _coverage(p_pdf, lines, tol)
    p_dxf = _samples(lines, step)
    acc, d2 = _coverage(p_dxf, pdf_cont, tol)
    # DIMENSION: thứ tự trong DXF = thứ tự trong spec (draw_spec vẽ tuần tự)
    spec_dims = [e for e in spec["entities"] if e["type"].endswith("_dimension")]
    dim_rows, overridden = [], []
    for d, e in zip(dims, spec_dims):
        txt = d.dxf.get("text", "")
        if txt and "<>" not in txt:
            overridden.append({"id": e.get("id"), "chu": txt})       # chữ ghi đè: đã báo ở bước vẽ
            continue
        try:
            ov = d.override()
            meas = float(d.get_measurement())
            if e["type"] == "angular_dimension":
                shown = round(meas, int(ov.get("dimadec", 0) or 0))
            else:
                meas *= float(ov.get("dimlfac", 1.0) or 1.0)
                rnd = float(ov.get("dimrnd", 0.0) or 0.0)
                shown = round(meas / rnd) * rnd if rnd > 0 else meas
                shown = round(shown, int(ov.get("dimdec", 2)))
        except Exception as exc:  # noqa: BLE001
            dim_rows.append({"id": e.get("id"), "chu": e.get("text"), "loi": str(exc)})
            continue
        nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", e.get("text") or "")]
        if not nums:
            continue
        # trị số AutoCAD hiển thị phải đúng bằng một số ghi trên PDF ('6xM8' → 8)
        if all(abs(shown - v) > 1e-6 for v in nums):
            dim_rows.append({"id": e.get("id"), "chu": e.get("text"), "autocad_ghi": shown, "do": round(meas, 4)})
    metrics = {"dung_sai_chong_hinh_mm_giay": round(tol, 3), "do_phu_pdf_sang_dxf": cov,
               "do_dung_dxf_sang_pdf": acc, "so_dimension_dxf": len(dims), "so_text_dxf": n_text,
               "dimension_ghi_khac_so_pdf": dim_rows, "dimension_ghi_de_chu": overridden,
               "vung_thieu_net": _clusters(p_pdf, d1, tol), "vung_net_thua": _clusters(p_dxf, d2, tol)}
    checks = []
    for name, m in (("do_phu", cov), ("do_dung", acc)):
        r = m.get("ty_le_trong_tol")
        if r is None:
            continue
        lvl = "canh_bao" if r >= 0.97 else "can_duyet"
        checks.append((name, r >= 0.99, f"{r * 100:.2f} % điểm trong {tol:.2f} mm (ngưỡng 99 %)", lvl))
    checks.append(("so_dimension", len(dims) == len(spec_dims), f"DXF {len(dims)} / spec {len(spec_dims)}", "loi"))
    n_auto = len(spec_dims) - len(overridden)
    checks.append(("dimension_ghi_dung", not dim_rows,
                   f"{n_auto - len(dim_rows)}/{n_auto} DIMENSION tự đo (<>) hiển thị đúng số trên PDF; "
                   f"{len(overridden)} ghi đè chữ", "can_duyet"))
    if overlay_png:
        render_overlay(S, geoms, dims, k0, overlay_png)
        metrics["anh_chong_hinh"] = str(overlay_png)
    return {"metrics": metrics, "checks": checks}


def render_overlay(S, geoms, dims, k0, out_png, dpi=150):
    """Ảnh: PDF gốc nhạt (xám) + nét DXF đỏ + DIMENSION xanh dương."""
    from PIL import Image, ImageDraw
    import pymupdf
    pix = S.page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    img = Image.eval(img, lambda v: 255 - int((255 - v) * 0.35)).convert("RGB")
    dr = ImageDraw.Draw(img)
    s = dpi / 25.4
    for _, ls in geoms:
        c = [(x * s, y * s) for x, y in ls.coords]
        dr.line(c, fill=(220, 0, 0), width=1)
    H = S.H
    for d in dims:
        try:
            for v in d.virtual_entities():
                if v.dxftype() == "LINE":
                    a, b = v.dxf.start, v.dxf.end
                    dr.line([(a[0] / k0 * s, (H - a[1] / k0) * s), (b[0] / k0 * s, (H - b[1] / k0) * s)],
                            fill=(0, 70, 220), width=1)
        except Exception:
            continue
    img.save(str(out_png))
    return out_png


# ---------------------------------------------------------------- kiểm DWG trong AutoCAD (COM, phiên riêng)

ENT_KIND = {"AcDbLine": "line", "AcDbArc": "arc", "AcDbCircle": "circle", "AcDbPolyline": "polyline",
            "AcDbText": "text", "AcDbMText": "text"}


def check_dwg(session, dwg_path, spec):
    """Mở DWG (ghi được, không lưu) trong phiên AutoCAD riêng: đếm entity theo loại so với spec và tính chữ số
    AutoCAD hiển thị cho từng DIMENSION (Measurement × LinearScaleFactor, RoundDistance, độ chính xác)."""
    from lib.acad_link import com_attr as _get, com_retry
    doc = session.open(dwg_path, read_only=False)
    try:
        ms = doc.ModelSpace
        counts, dims = {}, []
        for i in range(com_retry(lambda: ms.Count)):
            o = com_retry(lambda i=i: ms.Item(i))
            name = _get(o, "ObjectName")
            if "Dimension" in name:
                dims.append(o)
                kind = "dimension"
            else:
                kind = ENT_KIND.get(name, name)
            counts[kind] = counts.get(kind, 0) + 1
        want = {}
        for e in spec["entities"]:
            k = "dimension" if e["type"].endswith("_dimension") else e["type"]
            want[k] = want.get(k, 0) + 1
        if spec["metadata"].get("khung"):
            want["AcDbBlockReference"] = want.get("AcDbBlockReference", 0) + 2      # block khung + khung tên
        spec_dims = [e for e in spec["entities"] if e["type"].endswith("_dimension")]
        rows, overridden = [], 0
        for o, e in zip(dims, spec_dims):
            ov = _get(o, "TextOverride") or ""
            if ov and "<>" not in ov:
                overridden += 1
                continue
            com_retry(lambda: o.Update())       # kích thước từ DXF: chưa Update thì đọc Measurement báo lỗi
            m = float(_get(o, "Measurement"))
            if "Angular" in _get(o, "ObjectName"):
                shown = round(math.degrees(m), int(_get(o, "TextPrecision")))
            else:
                # Measurement của AutoCAD đã nhân DIMLFAC (LinearScaleFactor) – khác ezdxf get_measurement()
                r = float(_get(o, "RoundDistance"))
                shown = round(round(m / r) * r if r > 0 else m, int(_get(o, "PrimaryUnitsPrecision")))
            nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", e.get("text") or "")]
            if nums and all(abs(shown - v) > 1e-6 for v in nums):
                rows.append({"id": e.get("id"), "chu": e.get("text"), "autocad_ghi": shown})
        return {"so_entity_dwg": counts, "so_entity_spec": want, "dimension_ghi_khac_so_pdf": rows,
                "so_dimension_ghi_de": overridden, "so_dimension_tu_do": len(spec_dims) - overridden}
    finally:
        session.close_doc(doc, save=False)
