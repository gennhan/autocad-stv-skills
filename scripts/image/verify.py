# -*- coding: utf-8 -*-
"""Chồng hình raster: nét đã vẽ (từ spec) ↔ mực của ảnh đã nắn (bỏ vùng chữ chưa đọc), hai chiều, theo khoảng cách
(cv2.distanceTransform). Chỉ đánh giá sự trùng khớp hình ảnh – không chứng minh kích thước vật lý."""
import math

import cv2
import numpy as np


def render(spec, prep, s, thick_px=None):
    """Vẽ entity spec về ảnh hệ tờ s px/mm (mực = 255)."""
    W, H = prep["giay"]
    k = float(spec["metadata"].get("drawing_scale", 1.0))
    img = np.zeros((int(round(H * s)), int(round(W * s))), np.uint8)
    t = thick_px or max(1, int(round(0.3 * s)))

    def P(pt):
        return int(round(pt[0] / k * s)), int(round((H - pt[1] / k) * s))

    for e in spec["entities"]:
        if e["type"] == "line":
            cv2.line(img, P(e["start"]), P(e["end"]), 255, t)
        elif e["type"] == "circle":
            cv2.circle(img, P(e["center"]), int(round(e["radius"] / k * s)), 255, t)
        elif e["type"] == "arc":
            c = P(e["center"])
            r = int(round(e["radius"] / k * s))
            a0, a1 = e["start_angle"], e["end_angle"]
            if a1 < a0:
                a1 += 360
            cv2.ellipse(img, c, (r, r), 0, -a1, -a0, 255, t)       # ảnh: y xuống → góc âm
    return img


def compare(spec, prep, ink_no_text, tol_mm=0.5, overlay_png=None, exclude=None):
    """exclude: mặt nạ vùng không chấm (vùng chữ chưa dựng, khung/khung tên đã thay bằng block mẫu) – bỏ ở cả mực
    lẫn nét vẽ để chỉ số không bị khung dài làm đẹp lên hay chữ làm xấu đi."""
    s = prep["s"]
    drawn = render(spec, prep, s)
    if exclude is not None:
        keep = 255 - exclude
        drawn = cv2.bitwise_and(drawn, keep)
        ink_no_text = cv2.bitwise_and(ink_no_text, keep)
    d_to_drawn = cv2.distanceTransform(255 - drawn, cv2.DIST_L2, 5)
    d_to_ink = cv2.distanceTransform(255 - ink_no_text, cv2.DIST_L2, 5)
    ink_px = ink_no_text > 0
    dr_px = drawn > 0
    tol = tol_mm * s
    cov = float((d_to_drawn[ink_px] <= tol).mean()) if ink_px.any() else 0.0
    acc = float((d_to_ink[dr_px] <= tol).mean()) if dr_px.any() else 0.0
    m = {"dung_sai_mm": tol_mm, "do_phu_muc_boi_net_ve": round(cov, 4), "do_dung_net_ve_tren_muc": round(acc, 4),
         "khoang_cach_trung_vi_mm": round(float(np.median(d_to_ink[dr_px])) / s, 3) if dr_px.any() else None,
         "khoang_cach_p95_mm": round(float(np.percentile(d_to_ink[dr_px], 95)) / s, 3) if dr_px.any() else None}
    if overlay_png:
        base = cv2.cvtColor(prep["anh"], cv2.COLOR_GRAY2BGR)
        base = (255 - (255 - base) * 0.35).astype(np.uint8)
        base[dr_px] = (0, 0, 220)
        cv2.imwrite(str(overlay_png), base)
        m["anh_chong_hinh"] = str(overlay_png)
    return m
