# -*- coding: utf-8 -*-
"""Đọc ảnh/scan, đánh giá chất lượng, tìm khung bản vẽ và nắn về hệ tờ (mm).

- Đọc PNG/JPG/TIFF (xoay theo EXIF) hoặc một trang PDF (render).
- Chỉ số chất lượng (ngưỡng là kinh nghiệm, chỉ để cảnh báo): độ phân giải, tương phản, độ nét (phương sai
  Laplacian), góc nghiêng.
- Khung: tứ giác lớn nhất (khung trong, lề 20/5). Khổ giấy suy từ tỉ lệ bề rộng khung tên (185 mm) / bề rộng khung
  (A4 1,0 · A3 0,47 · A2 0,33 · A1 0,23 · A0 0,16); không thấy khung tên thì theo tỉ lệ cạnh khung hoặc --kho.
- Nắn phối cảnh 4 góc khung trong → (20, 5)…(W−5, H−5) mm, ảnh nắn có độ phân giải cố định px/mm.
Kích thước suy từ ảnh luôn là 'scaled' (hiệu chuẩn theo khổ giấy chuẩn), không phải số đo vật lý."""
import math
from pathlib import Path

import cv2
import numpy as np

from lib import khung


def load(path, page=1, dpi=300):
    """(ảnh xám uint8, dpi hoặc None, mô tả nguồn)."""
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        import pymupdf
        with pymupdf.open(p) as doc:
            pix = doc[page - 1].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
            img = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).copy()
        return img, float(dpi), f"{p.name} tr.{page} (render {dpi} dpi)"
    from PIL import Image, ImageOps
    im = Image.open(p)
    dpi_info = im.info.get("dpi")
    im = ImageOps.exif_transpose(im).convert("L")
    img = np.array(im)
    d = float(dpi_info[0]) if dpi_info and dpi_info[0] and dpi_info[0] > 1 else None
    return img, d, p.name


def quality(img):
    """Chỉ số chất lượng ảnh (heuristic)."""
    small = img if max(img.shape) <= 2500 else cv2.resize(img, None, fx=2500 / max(img.shape), fy=2500 / max(img.shape),
                                                          interpolation=cv2.INTER_AREA)
    p5, p95 = np.percentile(small, [5, 95])
    lap = cv2.Laplacian(small, cv2.CV_64F).var()
    return {"kich_thuoc_px": [int(img.shape[1]), int(img.shape[0])], "tuong_phan": round(float(p95 - p5), 1),
            "do_net_laplacian": round(float(lap), 1), "ty_le_muc": round(float((small < (p5 + p95) / 2).mean()), 4)}


def binarize(img):
    """Mực = 255. Otsu sau làm mờ nhẹ; ảnh nền tối thì đảo. Ngưỡng không vượt quá điểm 55 % từ màu giấy xuống màu nét
    đậm nhất: ảnh chụp tờ giấy trên mặt bàn xám có ba mức (nét, bàn, giấy), Otsu tách bàn khỏi giấy và coi cả mặt bàn
    là mực (kịch bản nâng cao N02: Otsu 207, bàn 175 → khung nhận nhầm là mép giấy, khổ ra A0)."""
    g = cv2.GaussianBlur(img, (3, 3), 0)
    if g.mean() < 128:
        g = 255 - g
    t, _ = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    paper, dark = np.percentile(g, 90), np.percentile(g, 0.5)
    t = min(t, paper - 0.45 * (paper - dark))
    _, b = cv2.threshold(g, t, 255, cv2.THRESH_BINARY_INV)
    return b


def _order(pts):
    pts = np.asarray(pts, np.float32).reshape(4, 2)
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]], np.float32)  # TL TR BR BL


def find_frame(ink):
    """4 góc (TL, TR, BR, BL) của khung trong: tứ giác lớn nhất có diện tích ≥ 25 % ảnh; nếu trong nó còn một tứ giác
    chiếm ≥ 60 % (mép giấy bao khung trong – ảnh chụp trên nền tối) thì lấy tứ giác trong cùng. None nếu không thấy."""
    h, w = ink.shape
    closed = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    quads = []
    for c in cnts:
        a = cv2.contourArea(c)
        if a < 0.25 * w * h:
            continue
        approx = cv2.approxPolyDP(c, 0.01 * cv2.arcLength(c, True), True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            # bỏ chính viền ảnh (contour bao toàn ảnh)
            x, y, bw, bh = cv2.boundingRect(approx)
            if bw > 0.995 * w and bh > 0.995 * h:
                continue
            quads.append((a, approx))
    if not quads:
        return None
    quads.sort(key=lambda q: -q[0])
    best_a, best = quads[0]

    def aspect(q):
        o = _order(q)
        wq = (np.linalg.norm(o[1] - o[0]) + np.linalg.norm(o[2] - o[3])) / 2
        hq = (np.linalg.norm(o[3] - o[0]) + np.linalg.norm(o[2] - o[1])) / 2
        return wq / max(hq, 1.0)

    gap = 0.005 * min(w, h)
    for a, q in quads[1:]:
        # khung trong nằm trong mép giấy: nhỏ hơn rõ rệt (không phải viền trong/ngoài của cùng một nét), cùng dáng
        # (tỉ lệ cạnh lệch ≤ 12 %) và lùi vào ở cả bốn phía. Vùng vẽ phía trên khung tên A4 cũng là tứ giác ≥ 60 %
        # nhưng chung ba cạnh với khung và khác dáng – không được chọn.
        if not (0.6 * best_a <= a <= 0.97 * best_a) or abs(math.log(aspect(q) / aspect(best))) > 0.12:
            continue
        if all(cv2.pointPolygonTest(best, (float(px), float(py)), True) >= gap for px, py in q.reshape(-1, 2)):
            best_a, best = a, q
    return _order(best)


def _warp(img, corners, size_px, dst_px):
    M = cv2.getPerspectiveTransform(corners, dst_px)
    return cv2.warpPerspective(img, M, size_px, flags=cv2.INTER_LINEAR, borderValue=255), M


def title_block_ratio(rect_ink):
    """Tỉ lệ (bề rộng khung tên / bề rộng khung) trên ảnh mực của khung trong đã nắn tạm. Khung tên: hàng ngang chạm
    mép phải, rộng nhất trong 40 % dưới, có đường đứng ở đầu trái chạy xuống đáy (bảng kê phía trên hẹp hơn)."""
    h, w = rect_ink.shape
    k = max(9, int(0.02 * w))
    vert = cv2.morphologyEx(rect_ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, k)))
    hor = cv2.morphologyEx(rect_ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1)))
    band = max(2, int(0.004 * w))
    cands = []
    y = int(0.6 * h)
    while y < h - 3 * band:
        row = hor[max(0, y - band):y + band + 1].max(axis=0) > 0
        if row[w - 3 * band:].any():
            x, gap = w - 1, 0
            while x > 0 and gap <= 2 * band:
                gap = 0 if row[x] else gap + 1
                x -= 1
            x0 = x + gap
            col = vert[y + 2 * band:h - 2 * band, max(0, x0 - 2 * band):x0 + 2 * band + 1]
            if col.size and (col.max(axis=1) > 0).mean() > 0.85:
                cands.append((y, (w - x0) / w))
                y += 2 * band
                continue
        y += 1
    if not cands:
        return None
    wmax = max(c[1] for c in cands)
    top = min(c for c in cands if c[1] > 0.97 * wmax)          # hàng cao nhất có bề rộng lớn nhất
    return top[1], (h - top[0]) / h


def rectify(img, kho=None, px_per_mm=10.0):
    """Nắn ảnh về hệ tờ. Trả dict: anh (ảnh nắn, xám), muc (mực), s (px/mm), kho, giay (W, H mm), H_px2mm (3×3, ảnh
    gốc px → tờ mm), can_cu, canh_bao."""
    ink = binarize(img)
    corners = find_frame(ink)
    warn = []
    if corners is None:
        warn.append("không thấy khung trong (tứ giác lớn) – dùng toàn ảnh, tỷ lệ theo dpi/--kho")
        h, w = img.shape
        corners = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], np.float32)
        inner = False
    else:
        inner = True
    # nắn tạm theo tỉ lệ cạnh để tìm khung tên
    wpx = float(np.linalg.norm(corners[1] - corners[0]) + np.linalg.norm(corners[2] - corners[3])) / 2
    hpx = float(np.linalg.norm(corners[3] - corners[0]) + np.linalg.norm(corners[2] - corners[1])) / 2
    tw, th = 800, int(round(800 * hpx / wpx))
    rect_tmp, _ = _warp(ink, corners, (tw, th), np.array([[0, 0], [tw - 1, 0], [tw - 1, th - 1], [0, th - 1]], np.float32))
    rect_tmp = (rect_tmp > 127).astype(np.uint8) * 255
    papers = khung.data()["kho_giay"]
    le = papers["le"]
    basis = None
    if kho:
        basis = f"khổ {kho} do người dùng chỉ định"
    elif inner:
        tb = title_block_ratio(rect_tmp)
        if tb:
            frac = tb[0]
            cand = {k: 185.0 / (papers[k]["rong"] - le["trai"] - le["phai"]) for k in ("A0", "A1", "A2", "A3", "A4")}
            kho = min(cand, key=lambda k: abs(math.log(cand[k] / frac)))
            if abs(math.log(cand[kho] / frac)) > 0.12:
                warn.append(f"tỉ lệ khung tên/khung {frac:.3f} lệch mẫu {kho} ({cand[kho]:.3f})")
            basis = f"khung tên rộng {frac:.3f} bề rộng khung → {kho}"
        if not kho:
            ar = wpx / hpx
            cand = {k: (papers[k]["rong"] - 25) / (papers[k]["cao"] - 10) for k in ("A0", "A1", "A2", "A3", "A4")}
            kho = min(cand, key=lambda k: abs(math.log(cand[k] / ar)))
            basis = f"tỉ lệ cạnh khung {ar:.3f} → {kho} (khó phân biệt A0–A2, nên khai --kho)"
            warn.append("không tìm thấy khung tên – khổ suy từ tỉ lệ cạnh")
    else:
        kho = kho or "A3"
        basis = f"không có khung: mặc định {kho}"
    W, H = float(papers[kho]["rong"]), float(papers[kho]["cao"])
    s = float(px_per_mm)
    if inner:
        dst_mm = np.array([[le["trai"], le["tren"]], [W - le["phai"], le["tren"]], [W - le["phai"], H - le["duoi"]],
                           [le["trai"], H - le["duoi"]]], np.float32)
    else:
        dst_mm = np.array([[0, 0], [W, 0], [W, H], [0, H]], np.float32)
    rect, M = _warp(img, corners, (int(round(W * s)), int(round(H * s))), dst_mm * s)
    H_mm = np.diag([1 / s, 1 / s, 1.0]) @ M
    src_px_per_mm = wpx / ((W - le["trai"] - le["phai"]) if inner else W)
    if src_px_per_mm < 6:
        warn.append(f"độ phân giải ảnh gốc thấp ({src_px_per_mm:.1f} px/mm ≈ {src_px_per_mm * 25.4:.0f} dpi): khó "
                    "phân biệt nét đậm/mảnh và chữ nhỏ")
    return {"anh": rect, "muc": binarize(rect), "s": s, "kho": kho, "giay": (W, H), "H_px2mm": H_mm.tolist(),
            "goc_khung_px": corners.tolist(), "khung_trong": inner, "can_cu": basis, "canh_bao": warn,
            "do_phan_giai_goc_px_mm": round(src_px_per_mm, 2)}


# ---------------------------------------------------------------- cửa kiểm theo profile

def exif_orientation(path):
    """Mã EXIF Orientation của ảnh gốc (1 = đúng chiều), None nếu không có/PDF."""
    if Path(path).suffix.lower() == ".pdf":
        return None
    from PIL import Image
    try:
        with Image.open(path) as im:
            return im.getexif().get(274)
    except Exception:
        return None


UNIT_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}


def anchor_scales(anchors, units=None):
    """Mỗi mốc có ≥ 2 source_points: [{id, px, do_dai, px_tren_don_vi}] – px = khoảng cách hai điểm ảnh đầu, độ dài
    = khoảng cách hai cad_points (hoặc 'value'), quy về đơn vị khai (units của mốc khác thì đổi)."""
    recs = anchors.get("anchors", anchors.get("calibration", anchors.get("views", []))) if anchors else []
    if not isinstance(recs, list) or (not recs and anchors and anchors.get("source_points")):
        recs = [anchors] if anchors and anchors.get("source_points") else []
    out = []
    for i, r in enumerate(recs):
        sp, cp = r.get("source_points") or [], r.get("cad_points") or []
        rid = r.get("id", f"moc{i + 1}")
        if len(sp) < 2:
            out.append({"id": rid, "loi": "thiếu source_points (cần 2 điểm ảnh)"})
            continue
        px = math.dist(sp[0][:2], sp[1][:2])
        if len(cp) >= 2:
            L = math.dist(cp[0][:2], cp[1][:2])
        elif r.get("value") is not None:
            L = float(r["value"])
        else:
            out.append({"id": rid, "loi": "thiếu cad_points/value (độ dài thật)"})
            continue
        u, base = r.get("units"), units
        if u in UNIT_MM and base in UNIT_MM:
            L *= UNIT_MM[u] / UNIT_MM[base]
        if px <= 0 or L <= 0:
            out.append({"id": rid, "loi": "độ dài bằng 0"})
            continue
        out.append({"id": rid, "px": round(px, 3), "do_dai": round(L, 4), "px_tren_don_vi": px / L})
    return out


def check_anchors(rep, anchors, units, profile, dpi=None, ty_le=None, tol=0.02):
    """Mốc phải đo được và nhất quán với nhau (px/đơn vị lệch ≤ tol so với trung vị); có dpi + tỷ lệ khai thì tỷ lệ
    suy ra từ mốc phải khớp. Mức lỗi theo profile: strict → chan, hybrid → can_duyet, còn lại → canh_bao."""
    lvl = {"strict-dimensioned": "chan", "hybrid": "can_duyet"}.get(profile, "canh_bao")
    sc = anchor_scales(anchors, units)
    bad = [a for a in sc if "loi" in a]
    ok = [a for a in sc if "loi" not in a]
    rep.check("moc_do_duoc", not bad, f"mốc không đo được: {[(a['id'], a['loi']) for a in bad]}", lvl)
    info = {"moc": [{k: (round(v, 5) if isinstance(v, float) else v) for k, v in a.items()} for a in sc]}
    if len(ok) >= 2:
        vals = sorted(a["px_tren_don_vi"] for a in ok)
        med = vals[len(vals) // 2] if len(vals) % 2 else (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2
        dev = {a["id"]: round(a["px_tren_don_vi"] / med - 1, 5) for a in ok}
        worst = max(abs(v) for v in dev.values())
        rep.check("moc_nhat_quan", worst <= tol, f"các mốc cho tỷ lệ px/đơn vị lệch nhau tới {worst:.2%} (cho phép "
                  f"{tol:.0%}): {dev} – số ghi đọc sai, điểm đặt lệch hoặc ảnh méo phối cảnh", lvl)
        info |= {"px_tren_don_vi": round(med, 5), "lech_tuong_doi": dev}
    elif len(ok) == 1:
        rep.check("moc_nhat_quan", False, "chỉ 1 mốc: không kiểm chéo được – thêm mốc thứ hai (khác phương nếu có thể)",
                  "canh_bao" if lvl != "canh_bao" else "thong_tin")
        info["px_tren_don_vi"] = round(ok[0]["px_tren_don_vi"], 5)
    if ok and dpi and units in UNIT_MM:
        px_mm_paper = dpi / 25.4
        k = px_mm_paper / (info["px_tren_don_vi"] / UNIT_MM[units])       # mẫu số tỷ lệ 1:k
        info["ty_le_suy_ra"] = f"1:{k:.3g}" if k >= 1 else f"{1 / k:.3g}:1"
        if ty_le:
            from pdf.common import parse_scale
            kd = parse_scale(ty_le)
            if kd:
                rep.check("moc_ty_le", abs(k / kd - 1) <= max(tol, 0.03), f"tỷ lệ suy từ mốc và dpi {info['ty_le_suy_ra']}"
                          f" ≠ tỷ lệ khai {ty_le} (dpi {dpi:g})", lvl)
    return info


def gate(rep, img, profile="general", units=None, anchors=None, min_short_edge=700, path=None, dpi=None,
         ty_le=None, anchor_tol=0.02):
    """Kiểm đầu vào trước khi dựng (kế thừa preflight_image_redraw của repo tham khảo). Ghi vào Report rep.
    strict-dimensioned: thiếu đơn vị vật lý hoặc mốc hiệu chuẩn → blocked; hybrid thiếu → cần duyệt.
    Có mốc: kiểm mốc đo được và nhất quán (check_anchors). Ngưỡng chất lượng là kinh nghiệm: chỉ cảnh báo."""
    q = quality(img)
    h, w = img.shape[:2]
    rep.check("anh_doc_duoc", True, "", "thong_tin")
    rep.check("canh_ngan", min(w, h) >= min_short_edge, f"cạnh ngắn {min(w, h)} px < {min_short_edge} px: chi tiết nhỏ "
              "và chữ có thể không tin cậy", "canh_bao")
    std = float(img.std())          # bản vẽ nét: phần lớn là giấy trắng nên dùng độ lệch chuẩn, không dùng p95 − p5
    q["do_lech_chuan_xam"] = round(std, 1)
    rep.check("tuong_phan", std >= 18, f"tương phản thấp (độ lệch chuẩn mức xám {std:.1f})", "canh_bao")
    rep.check("do_net", q["do_net_laplacian"] >= 45, f"ảnh có thể mờ (phương sai Laplacian {q['do_net_laplacian']})",
              "canh_bao")
    paper = float((img > 200).mean())
    rep.check("giong_giay", paper >= 0.15 or q["ty_le_muc"] <= 0.5, f"ảnh không giống tờ giấy (nền sáng {paper:.0%}):"
              " kiểm ngưỡng tách nét (có thể là ảnh chụp màn hình nền tối – dùng --cuc-tinh sang)", "canh_bao")
    ori = exif_orientation(path) if path else None
    if ori not in (None, 1):
        rep.check("exif", False, f"đã xoay ảnh theo EXIF Orientation = {ori}", "thong_tin")
    n_anchor = 0
    if anchors:
        recs = anchors.get("anchors", anchors.get("calibration", anchors.get("views", [])))
        n_anchor = len(recs) if isinstance(recs, list) else 0
        if not n_anchor and anchors.get("source_points"):
            n_anchor = 1
    physical = units not in (None, "", "unknown", "unitless")
    if profile == "strict-dimensioned":
        rep.check("don_vi_vat_ly", physical, "profile strict-dimensioned cần đơn vị vật lý (--don-vi)", "chan")
        rep.check("moc_hieu_chuan", n_anchor > 0, "profile strict-dimensioned cần ít nhất một mốc hiệu chuẩn (--neo)",
                  "chan")
    elif profile == "hybrid":
        rep.check("don_vi_moc", physical and n_anchor > 0, "hybrid thiếu đơn vị hoặc mốc hiệu chuẩn: vùng có kích "
                  "thước cần duyệt", "can_duyet")
    moc = check_anchors(rep, anchors, units, profile, dpi, ty_le, anchor_tol) if n_anchor else {}
    rep.metrics["preflight"] = q | {"exif_orientation": ori, "so_moc": n_anchor, "don_vi_khai": units or "unknown",
                                    "profile": profile} | ({"kiem_moc": moc} if moc else {})
    return q
