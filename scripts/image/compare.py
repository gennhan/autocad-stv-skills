# -*- coding: utf-8 -*-
"""Chồng hình ảnh nguồn ↔ ảnh CAD có đăng ký bằng điểm neo (homography RANSAC, từng view một), đo khoảng cách
mực hai chiều. Kế thừa ý tưởng compare_redraw của repo tham khảo (NOTICE.md); mã viết lại.

Chỉ chứng minh HÌNH DẠNG (thiếu/thừa nét, lệch vị trí, sai cung, sai bố cục view). KHÔNG chứng minh kích thước
thật, đơn vị, dung sai."""
import cv2
import numpy as np

from .preflight import binarize, find_frame


def _pts(v, key):
    p = np.asarray(v.get(key, []), np.float32)
    if p.ndim != 2 or p.shape[1] != 2 or len(p) < 4:
        raise ValueError(f"'{key}' cần ít nhất 4 điểm [x, y]")
    return p


def homography(src_pts, cad_pts):
    """H: ảnh CAD → ảnh nguồn. Trả (H, số inlier, sai số trung bình px)."""
    H, inl = cv2.findHomography(cad_pts, src_pts, cv2.RANSAC, 4.0)
    if H is None:
        raise ValueError("không tính được homography từ các điểm neo")
    proj = cv2.perspectiveTransform(cad_pts.reshape(-1, 1, 2), H).reshape(-1, 2)
    err = float(np.mean(np.linalg.norm(proj - src_pts, axis=1)))
    return H, int(inl.sum()), err


def auto_anchors(src, cad):
    """Điểm neo tự động: 4 góc khung (tứ giác lớn nhất) trên cả hai ảnh. None nếu một bên không thấy."""
    a, b = find_frame(binarize(src)), find_frame(binarize(cad))
    if a is None or b is None:
        return None
    return {"source_points": a.tolist(), "cad_points": b.tolist(), "nguon": "4 góc khung tự dò"}


def register(src, cad, anchors, cad_to_px=None):
    """Đưa ảnh CAD về hệ pixel ảnh nguồn. anchors: {source_points, cad_points[, source_roi]} hoặc {views: [...]}.
    cad_to_px: hàm model → pixel ảnh CAD (khi cad_points là tọa độ bản vẽ); None = cad_points đã là pixel.
    Trả (ảnh CAD đã đăng ký, mặt nạ vùng hợp lệ, [thông tin từng view])."""
    h, w = src.shape[:2]
    views = anchors.get("views") or [anchors]
    out = np.full((h, w), 255, np.uint8)
    mask = np.zeros((h, w), np.uint8)
    infos = []
    for i, v in enumerate(views):
        sp = _pts(v, "source_points")
        cp = _pts(v, "cad_points")
        if len(sp) != len(cp):
            raise ValueError(f"view {v.get('id', i)}: số điểm nguồn và CAD khác nhau")
        if cad_to_px is not None and v.get("cad_points_don_vi", "ban_ve") == "ban_ve":
            cp = np.asarray([cad_to_px(x, y) for x, y in cp], np.float32)
        H, nin, err = homography(sp, cp)
        warped = cv2.warpPerspective(cad, H, (w, h), flags=cv2.INTER_NEAREST, borderValue=255)
        valid = cv2.warpPerspective(np.full(cad.shape[:2], 255, np.uint8), H, (w, h), flags=cv2.INTER_NEAREST)
        roi = v.get("source_roi")
        if roi:
            x0, y0, x1, y1 = [int(round(c)) for c in roi]
            r = np.zeros_like(valid)
            r[max(0, y0):min(h, y1), max(0, x0):min(w, x1)] = 255
            valid = cv2.bitwise_and(valid, r)
        sel = valid > 0
        out[sel] = warped[sel]
        mask[sel] = 255
        # tỷ lệ px nguồn / px CAD tại tâm vùng (để đổi khoảng cách ra mm giấy)
        c = cp.mean(0)
        q = cv2.perspectiveTransform(np.float32([[c, c + [1, 0], c + [0, 1]]]), H)[0]
        u, v2 = q[1] - q[0], q[2] - q[0]
        scale = float(np.sqrt(abs(u[0] * v2[1] - u[1] * v2[0])))
        infos.append({"id": v.get("id", f"view{i + 1}"), "so_diem": int(len(sp)), "inlier": nin,
                      "sai_so_neo_px": round(err, 3), "ty_le_px_nguon_tren_px_cad": round(scale, 5),
                      "nguon_neo": v.get("nguon", "người dùng")})
    return out, mask, infos


MIN_PX = 1.0                     # sàn ngưỡng: hai nét cách nhau 1 px là trùng trong giới hạn lượng tử hóa ảnh


def limit_mm(lim_mm, px_per_mm, min_px=MIN_PX):
    """Ngưỡng mm hiệu dụng: không nhỏ hơn min_px pixel nguồn (ảnh thô thì 0,25 mm có thể < 1 px)."""
    return max(lim_mm, min_px / px_per_mm) if px_per_mm else lim_mm


def compare(src, cad_reg, mask, px_per_mm_src=None, thresholds_mm=(0.25, 0.5, 1.0), thresholds_px=(3, 5, 10),
            out_dir=None, stem="so_sanh", min_px=MIN_PX):
    """Đo mực hai chiều trong vùng hợp lệ. Trả metrics (+ đường dẫn ảnh khi có out_dir).
    Ngưỡng mm đổi ra px nguồn nhỏ hơn min_px được nâng lên min_px (ghi ở `nguong_nang`): dưới 1 px mọi ngưỡng
    cho cùng một số và một nét vẽ đúng vẫn bị coi là lệch."""
    from pathlib import Path
    si = binarize(src)
    ci = binarize(cad_reg)
    si = cv2.bitwise_and(si, mask)
    ci = cv2.bitwise_and(ci, mask)
    d_src = cv2.distanceTransform(255 - si, cv2.DIST_L2, 5)
    d_cad = cv2.distanceTransform(255 - ci, cv2.DIST_L2, 5)
    cpx, spx = ci > 0, si > 0
    m = {"so_px_muc_nguon": int(spx.sum()), "so_px_net_cad": int(cpx.sum())}
    if px_per_mm_src:
        thr = [(f"{t:g}mm", max(t * px_per_mm_src, min_px)) for t in thresholds_mm]
        m["px_tren_mm"] = round(px_per_mm_src, 4)
        raised = [f"{t:g}mm" for t in thresholds_mm if t * px_per_mm_src < min_px]
        if raised:
            m["nguong_nang"] = {"nguong": raised, "san_px": min_px, "san_mm": round(min_px / px_per_mm_src, 4),
                                "ly_do": f"1 px nguồn = {1 / px_per_mm_src:.3f} mm giấy, lớn hơn các ngưỡng này"}
    else:
        thr = [(f"{t:g}px", float(t)) for t in thresholds_px]
    if cpx.any():
        dc = d_src[cpx]
        m["cad_den_nguon"] = {"trung_vi_px": round(float(np.median(dc)), 3),
                              "p95_px": round(float(np.percentile(dc, 95)), 3)}
        if px_per_mm_src:
            m["cad_den_nguon"] |= {"trung_vi_mm": round(float(np.median(dc)) / px_per_mm_src, 4),
                                   "p95_mm": round(float(np.percentile(dc, 95)) / px_per_mm_src, 4)}
        m["ty_le_net_cad_trong_nguong"] = {name: round(float((dc <= t).mean()), 4) for name, t in thr}
    if spx.any():
        m["do_phu_nguon"] = {name: round(float((d_cad[spx] <= t).mean()), 4) for name, t in thr}
    if out_dir:
        od = Path(out_dir)
        od.mkdir(parents=True, exist_ok=True)
        t_mid = thr[len(thr) // 2][1]
        missing = (spx & (d_cad > t_mid))          # mực nguồn không có nét CAD gần
        extra = (cpx & (d_src > t_mid))            # nét CAD không có mực nguồn gần
        base = cv2.cvtColor(src, cv2.COLOR_GRAY2BGR)
        base = (255 - (255 - base.astype(np.float32)) * 0.35).astype(np.uint8)
        ov = base.copy()
        ov[cpx] = (0, 0, 220)
        ov[missing] = (220, 120, 0)
        sbs = np.hstack([cv2.cvtColor(src, cv2.COLOR_GRAY2BGR), cv2.cvtColor(cad_reg, cv2.COLOR_GRAY2BGR)])
        diff = np.full(src.shape, 255, np.uint8)
        diff[missing] = 0
        diff[extra] = 128
        files = {"canh_nhau": sbs, "chong_hinh": ov, "sai_khac": diff,
                 "thieu": np.where(missing, 0, 255).astype(np.uint8), "thua": np.where(extra, 0, 255).astype(np.uint8)}
        m["anh"] = {}
        for k, im in files.items():
            p = od / f"{stem}.{k}.png"
            cv2.imencode(".png", im)[1].tofile(str(p))
            m["anh"][k] = str(p)
        m["chu_giai"] = "chong_hinh: đỏ = nét CAD, xanh = mực nguồn thiếu nét CAD; sai_khac: đen = thiếu, xám = thừa"
    return m
