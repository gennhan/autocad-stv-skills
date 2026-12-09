# -*- coding: utf-8 -*-
"""W1 chế độ thô: mọi path vector của một trang PDF → spec visual-trace theo mm tờ giấy (không phân tích hình chiếu,
tỷ lệ, kích thước). Dùng cho PDF không phải bản vẽ cơ khí (sơ đồ, mặt bằng, biểu đồ) hoặc khi lõi pdfparse không
tách được trang. Kế thừa ý tưởng pdf_vector_to_dxf của repo tham khảo (NOTICE.md) và sửa các điểm yếu đã ghi ở
Bao_cao_nghien_cuu §7: đơn vị mm (không phải point), xử lý trang xoay, 're' thành polyline kín, xử lý 'qu',
Bezier nhận cung/tròn qua geom.segment_polyline khi được, bề rộng nét → layer đậm/mảnh, chữ đọc được (TCVN3)."""
import math

from lib import chu, tcvn3

PT_MM = 25.4 / 72.0


def _to_mm(page):
    """Hàm (x, y) PDF → (x, y) mm, gốc dưới-trái của trang ĐÃ XOAY (như khi xem), y lên."""
    m = page.rotation_matrix
    H = page.rect.height        # rect đã tính xoay

    def f(p):
        q = p * m
        return [round(q.x * PT_MM, 4), round((H - q.y) * PT_MM, 4)]
    return f


def _bezier(p0, p1, p2, p3, n=12):
    out = []
    for i in range(1, n + 1):
        t = i / n
        a = (1 - t) ** 3
        b = 3 * (1 - t) ** 2 * t
        c = 3 * (1 - t) * t ** 2
        d = t ** 3
        out.append(((a * p0.x + b * p1.x + c * p2.x + d * p3.x), (a * p0.y + b * p1.y + c * p2.y + d * p3.y)))
    return out


def _is_white(c):
    return c is not None and all(v >= 0.97 for v in c)


def extract(page, fills=False, include_white=False, bezier_segments=12):
    """(entities, thống kê). Nét: 'l' đoạn, 'c' Bezier (xấp xỉ, nhận lại cung/tròn khi khớp), 're' chữ nhật kín,
    'qu' tứ giác kín. Path chỉ tô (không viền): bỏ, trừ khi fills=True (→ hatch SOLID)."""
    import pymupdf
    f = _to_mm(page)
    widths = []
    paths = page.get_drawings()
    for p in paths:
        if p.get("color") is not None and p.get("width"):
            widths.append(float(p["width"]))
    thick = _thick_threshold(widths)
    ents, n = [], {"path": len(paths), "bo_qua_to": 0, "bo_qua_trang": 0}
    for p in paths:
        stroke = p.get("color")
        fill = p.get("fill")
        if stroke is None and fill is not None:
            if not fills or (_is_white(fill) and not include_white):
                n["bo_qua_to"] += 1
                continue
        if stroke is not None and _is_white(stroke) and not include_white:
            n["bo_qua_trang"] += 1
            continue
        w = float(p.get("width") or 0)
        layer = "Net dam" if thick and w >= thick else "Net manh"
        dashed = bool(p.get("dashes")) and p["dashes"] not in ("[] 0", "")
        if dashed:
            layer = "Net khuat"
        chains, cur = [], []
        for it in p["items"]:
            op = it[0]
            if op == "l":
                a, b = it[1], it[2]
                if cur and math.dist(cur[-1], (a.x, a.y)) < 1e-6:
                    cur.append((b.x, b.y))
                else:
                    if len(cur) >= 2:
                        chains.append((cur, False))
                    cur = [(a.x, a.y), (b.x, b.y)]
            elif op == "c":
                a = it[1]
                if not (cur and math.dist(cur[-1], (a.x, a.y)) < 1e-6):
                    if len(cur) >= 2:
                        chains.append((cur, False))
                    cur = [(a.x, a.y)]
                cur += _bezier(it[1], it[2], it[3], it[4], bezier_segments)
            elif op == "re":
                r = it[1]
                if len(cur) >= 2:
                    chains.append((cur, False))
                cur = []
                chains.append(([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)], True))
            elif op == "qu":
                q = it[1]
                if len(cur) >= 2:
                    chains.append((cur, False))
                cur = []
                chains.append(([(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y)], True))
        if len(cur) >= 2:
            chains.append((cur, bool(p.get("closePath"))))
        for pts, closed in chains:
            mm = [f(pymupdf.Point(x, y)) for x, y in pts]
            if len(mm) > 2 and math.dist(mm[0], mm[-1]) < 1e-3:
                mm, closed = mm[:-1], True
            if stroke is None and fill is not None:
                if len(mm) >= 3:
                    ents.append({"type": "hatch", "layer": "Mat cat", "boundary": [mm], "pattern": "SOLID"})
                continue
            circ = _as_circle(mm) if len(mm) >= 8 and closed else None
            if circ:
                ents.append({"type": "circle", "layer": layer, "center": circ[0], "radius": circ[1]})
            elif len(mm) == 2:
                ents.append({"type": "line", "layer": layer, "start": mm[0], "end": mm[1]})
            else:
                ents.append({"type": "polyline", "layer": layer, "points": mm, "closed": closed})
    for i, e in enumerate(ents):
        e["id"] = f"R{i + 1}"
        e["evidence_level"] = "scaled"
    n["nguong_net_dam_pt"] = thick
    return ents, n


def _as_circle(pts, tol=0.02):
    """Đa giác kín gần đúng đường tròn → (tâm, bán kính), sai lệch bán kính ≤ tol × r."""
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    rs = [math.dist((cx, cy), p) for p in pts]
    r = sum(rs) / len(rs)
    if r <= 0 or max(abs(x - r) for x in rs) > tol * r:
        return None
    return [round(cx, 4), round(cy, 4)], round(r, 4)


def _thick_threshold(widths):
    """Ngưỡng bề rộng nét đậm: điểm giữa hai cụm bề rộng phổ biến nhất (nét đậm ≈ 2× nét mảnh)."""
    if not widths:
        return None
    ws = sorted(set(round(w, 3) for w in widths))
    if len(ws) == 1:
        return None
    lo, hi = ws[0], ws[-1]
    return (lo + hi) / 2 if hi >= 1.5 * lo else None


def texts(page):
    """Chữ đọc được của trang → entity text (mm, góc xoay, TCVN3 → Unicode theo tên font)."""
    import pymupdf
    f = _to_mm(page)
    out = []
    d = page.get_text("dict")
    for b in d.get("blocks", []):
        for ln in b.get("lines", []):
            dx, dy = ln.get("dir", (1, 0))
            ang = -math.degrees(math.atan2(dy, dx))
            for sp in ln.get("spans", []):
                s = sp.get("text", "").strip()
                if not s:
                    continue
                s = tcvn3.decode(s, sp.get("font", ""))
                o = sp.get("origin")
                h = max(float(sp.get("size", 10)) * 0.72 * PT_MM, 0.5)     # cỡ chữ PDF ≈ 1,39 × chiều cao chữ hoa
                pt = f(pymupdf.Point(o[0], o[1]))
                e = {"type": "text", "text": s, "point": pt, "height": round(h, 3),
                     "rotation": round(ang + page.rotation, 3) % 360 if (ang or page.rotation) else 0,
                     "evidence_level": "known"}
                # giữ chiều dài dòng như PDF (font gốc thường hẹp hơn Arial): co/giãn hệ số rộng chữ
                x0, y0, x1, y1 = sp["bbox"]
                room = (abs(x1 - x0) * abs(dx) + abs(y1 - y0) * abs(dy)) * PT_MM
                w = chu.width(s, h)
                if w > 0 and room > 0:
                    k = room / w
                    if abs(k - 1) > 0.03:
                        e["width_factor"] = round(max(0.4, min(1.6, k)), 3)
                out.append(e)
    for i, e in enumerate(out):
        e["id"] = f"T{i + 1}"
    return out


def text_mask(pdf, page_no, dpi, shape, pad_pt=1.0):
    """Mặt nạ (255) vùng chữ của trang ở độ phân giải dpi – để chồng hình không chấm chữ."""
    import cv2
    import numpy as np
    import pymupdf
    m = np.zeros(shape[:2], np.uint8)
    s = dpi / 72.0
    with pymupdf.open(pdf) as doc:
        page = doc[page_no - 1]
        rm = page.rotation_matrix
        for b in page.get_text("dict").get("blocks", []):
            for ln in b.get("lines", []):
                for sp in ln.get("spans", []):
                    if not sp.get("text", "").strip():
                        continue
                    r = pymupdf.Rect(sp["bbox"]) + (-pad_pt, -pad_pt, pad_pt, pad_pt)
                    q = [pymupdf.Point(x, y) * rm for x, y in ((r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1))]
                    cv2.fillPoly(m, [np.array([[p.x * s, p.y * s] for p in q], np.int32)], 255)
    return m


def build(pdf, page_no, fills=False, include_white=False, with_text=True):
    import pymupdf
    with pymupdf.open(pdf) as doc:
        page = doc[page_no - 1]
        ents, n = extract(page, fills, include_white)
        tx = texts(page) if with_text else []
        W, H = page.rect.width * PT_MM, page.rect.height * PT_MM
        rot = page.rotation
    spec = {"schema": "stv.dwg/1.0",
            "metadata": {"title": f"{pdf} tr.{page_no}", "units": "mm", "profile": "visual-trace",
                         "nguon": "W1 chế độ thô (mọi path PDF, mm tờ giấy)"},
            "source": {"path": str(pdf), "trang": page_no, "giay_mm": [round(W, 3), round(H, 3)], "xoay": rot},
            "calibration": [{"id": "pdf-pt-mm", "method": "vector-pdf", "value": PT_MM, "evidence_level": "known"}],
            "entities": ents + tx}
    n.update({"chu": len(tx), "entity": len(ents)})
    return spec, n
