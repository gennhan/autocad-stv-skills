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
    """Mực = 255. Otsu sau làm mờ nhẹ; ảnh nền tối thì đảo."""
    g = cv2.GaussianBlur(img, (3, 3), 0)
    if g.mean() < 128:
        g = 255 - g
    _, b = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return b


def _order(pts):
    pts = np.asarray(pts, np.float32).reshape(4, 2)
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]], np.float32)  # TL TR BR BL


def find_frame(ink):
    """4 góc (TL, TR, BR, BL) của khung trong: tứ giác lớn nhất có diện tích ≥ 25 % ảnh. None nếu không thấy."""
    h, w = ink.shape
    closed = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    best, area_best = None, 0
    for c in cnts:
        a = cv2.contourArea(c)
        if a < 0.25 * w * h or a <= area_best:
            continue
        approx = cv2.approxPolyDP(c, 0.01 * cv2.arcLength(c, True), True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            # bỏ chính viền ảnh (contour bao toàn ảnh)
            x, y, bw, bh = cv2.boundingRect(approx)
            if bw > 0.995 * w and bh > 0.995 * h:
                continue
            best, area_best = approx, a
    return None if best is None else _order(best)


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


def gate(rep, img, profile="general", units=None, anchors=None, min_short_edge=700, path=None):
    """Kiểm đầu vào trước khi dựng (kế thừa preflight_image_redraw của repo tham khảo). Ghi vào Report rep.
    strict-dimensioned: thiếu đơn vị vật lý hoặc mốc hiệu chuẩn → blocked; hybrid thiếu → cần duyệt.
    Ngưỡng chất lượng là kinh nghiệm: chỉ cảnh báo."""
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
    rep.metrics["preflight"] = q | {"exif_orientation": ori, "so_moc": n_anchor, "don_vi_khai": units or "unknown",
                                    "profile": profile}
    return q
