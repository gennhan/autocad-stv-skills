# -*- coding: utf-8 -*-
"""Test offline Lô G (v1.1.2): sửa điểm yếu tìm ra khi so với skill gốc – dò đường tròn mặc định có lọc nét chữ,
nét 1 px không khử răng cưa, sàn 1 px cho ngưỡng chồng hình, đồ nét tự do unitless, bộ eval chọn luồng."""
import json
import re

import cv2
import numpy as np
import pytest

from conftest import ROOT
from image import compare, trace_tu_do


def _trace(img):
    mask, _ = trace_tu_do.ink_mask(img)
    return trace_tu_do.trace(mask)


def test_circle_default_rejects_text():
    img = np.full((600, 900), 255, np.uint8)
    cv2.rectangle(img, (50, 50), (850, 550), 0, 2)
    for i in range(8):
        cv2.putText(img, "R25 x 40 A-A 3 o 8 Q", (80, 100 + i * 50), cv2.FONT_HERSHEY_SIMPLEX, 1.0, 0, 2)
    tr = _trace(img)
    assert tr["circles"] == [] and tr["stats"]["duong_tron_loai"] > 0          # chữ 0, 8, o, Q không thành đường tròn


def test_aliased_circles_and_centre_lines():
    # nét 1 px không khử răng cưa như AutoCAD chụp màn hình: vòng đồng tâm, đường tâm cắt qua, vòng nhỏ
    img = np.full((700, 900), 255, np.uint8)
    cv2.circle(img, (200, 200), 60, 0, 2)
    cv2.circle(img, (200, 200), 45, 0, 1)
    cv2.line(img, (120, 200), (280, 200), 0, 1)
    cv2.line(img, (200, 120), (200, 280), 0, 1)
    cv2.circle(img, (500, 200), 25, 0, 2)
    cv2.rectangle(img, (440, 140), (560, 260), 0, 2)
    cv2.circle(img, (750, 200), 12, 0, 2)
    cv2.circle(img, (300, 500), 80, 0, 2)
    cv2.line(img, (100, 500), (700, 500), 0, 2)
    tr = _trace(img)
    radii = sorted(round(c[2]) for c in tr["circles"])
    assert radii == [12, 25, 45, 60, 80] and tr["stats"]["polyline"] == 0
    # đường tâm liền một đoạn dù bị hai vòng tròn cắt
    assert any(abs(l[0] - 120) <= 1 and abs(l[2] - 280) <= 1 and abs(l[1] - 200) <= 1 for l in tr["lines"])
    assert len(tr["lines"]) == 7


def test_ink_mask_keeps_thin_strokes_drops_specks():
    # nét 2 px kéo ngưỡng Otsu xuống; vòng tròn 1 px không khử răng cưa bị làm mờ mất đoạn chéo
    img = np.full((300, 400), 255, np.uint8)
    cv2.rectangle(img, (10, 10), (390, 290), 0, 2)
    cv2.rectangle(img, (30, 30), (370, 270), 0, 2)
    cv2.circle(img, (200, 150), 45, 0, 1)
    rng = np.random.default_rng(1)
    for x, y in rng.integers(60, 240, (60, 2)):
        img[y, x + 40] = 0                                                    # chấm nhiễu 1 px
    blur_only, _ = trace_tu_do.ink_mask(img, min_raw=10 ** 9)
    mask, _ = trace_tu_do.ink_mask(img)
    ring = np.zeros_like(img)
    cv2.circle(ring, (200, 150), 45, 255, 1)
    on = ring > 0
    assert (mask[on] > 0).mean() == 1.0 and (blur_only[on] > 0).mean() < 0.9
    assert ((mask > 0) & ~on).sum() <= ((blur_only > 0) & ~on).sum() + 5      # không kéo chấm nhiễu vào


def test_overlay_threshold_floor_one_source_pixel():
    src = np.full((200, 300), 255, np.uint8)
    cv2.rectangle(src, (50, 50), (250, 150), 0, 2)
    good = np.full_like(src, 255)
    cv2.rectangle(good, (51, 50), (250, 151), 0, 1)                           # lệch ≤ 1 px
    bad = np.full_like(src, 255)
    cv2.rectangle(bad, (55, 54), (254, 154), 0, 1)                            # lệch 4 px
    valid = np.full_like(src, 255)
    px_mm = 1.444                                                             # 1 px nguồn = 0,69 mm giấy
    m = compare.compare(src, good, valid, px_mm)
    assert m["nguong_nang"]["nguong"] == ["0.25mm", "0.5mm"]
    assert m["do_phu_nguon"]["0.25mm"] > 0.95 and m["cad_den_nguon"]["p95_px"] <= 1.0
    assert compare.limit_mm(0.5, px_mm) == pytest.approx(1 / px_mm)
    assert compare.limit_mm(0.5, 10.0) == 0.5                                 # ảnh đủ mịn: giữ ngưỡng
    mb = compare.compare(src, bad, valid, px_mm)
    assert mb["cad_den_nguon"]["p95_mm"] > compare.limit_mm(0.5, px_mm) and mb["do_phu_nguon"]["0.5mm"] < 0.5


def test_free_trace_unitless_not_fail(tmp_path):
    import image_to_dwg
    img = np.full((500, 700), 255, np.uint8)
    cv2.rectangle(img, (60, 60), (620, 420), 0, 2)
    cv2.circle(img, (340, 240), 70, 0, 2)
    src = tmp_path / "phac_thao.png"
    cv2.imwrite(str(src), img)
    rep = image_to_dwg.run_tu_do(str(src), str(tmp_path / "ra.dxf"), min_edge=300)  # không --mm-px, dò tròn mặc định
    bad = {c["name"] for c in rep.checks if not c["ok"]}
    assert rep.status == "pass_with_warnings" and "spec_hop_le" not in bad and "ty_le" in bad
    assert rep.metrics["vector_hoa"]["duong_tron"] == 1


def test_chon_luong_eval():
    cases = json.loads((ROOT / "evals" / "chon_luong.json").read_text(encoding="utf-8"))
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert len(cases) >= 15 and all(set(c) == {"query", "luong", "script", "ly_do"} for c in cases)
    assert {f"W{i}" for i in range(1, 7)} <= {c["luong"] for c in cases}
    for c in cases:
        for s in c["script"]:
            assert (ROOT / "scripts" / s).exists() and s in skill, s
        if re.fullmatch(r"W\d", c["luong"]):
            assert f"| {c['luong']} –" in skill, c["luong"]
