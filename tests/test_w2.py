# -*- coding: utf-8 -*-
"""Test offline W2 (ảnh/scan → DWG) trên ảnh 'scan giả' sinh từ PDF tổng hợp samples/tao_pdf_mau.py
(render 200 dpi, phối cảnh nhẹ, xoay 1,2°, mờ, nhiễu)."""
import importlib.util
import json

import cv2
import ezdxf
import numpy as np
import pytest

from conftest import ROOT
import image_to_dwg
from image import preflight, trace


def fake_scan(pdf, out, dpi=200, angle=1.2, seed=1):
    img, _, _ = preflight.load(pdf, 1, dpi)
    big = cv2.copyMakeBorder(img, 80, 80, 80, 80, cv2.BORDER_CONSTANT, value=245)
    H, W = big.shape
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [W, 0], [W, H], [0, H]]),
                                    np.float32([[12, 8], [W - 6, 20], [W - 18, H - 4], [4, H - 14]]))
    o = cv2.warpPerspective(big, M, (W, H), borderValue=240)
    o = cv2.warpAffine(o, cv2.getRotationMatrix2D((W / 2, H / 2), angle, 1.0), (W, H), borderValue=240)
    rng = np.random.default_rng(seed)
    o = np.clip(cv2.GaussianBlur(o, (3, 3), 0.8).astype(np.float32) + rng.normal(0, 8, o.shape), 0, 255)
    cv2.imwrite(str(out), o.astype(np.uint8))
    return out


@pytest.fixture(scope="module")
def scan(tmp_path_factory):
    d = tmp_path_factory.mktemp("w2")
    sp = importlib.util.spec_from_file_location("tao_pdf_mau", ROOT / "samples" / "tao_pdf_mau.py")
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    return fake_scan(mod.make(d / "mau.pdf"), d / "scan.png")


def test_rectify_detects_a4_and_frame(scan):
    img, _, _ = preflight.load(scan)
    r = preflight.rectify(img)
    assert r["kho"] == "A4" and r["khung_trong"] and "khung tên" in r["can_cu"]
    assert r["anh"].shape == (2970, 2100)


def test_trace_finds_geometry(scan):
    img, _, _ = preflight.load(scan)
    r = preflight.rectify(img)
    res = trace.trace(r["muc"], r["s"], (20, 5, 205, 292), (20, 237, 205, 292))
    assert any(abs(cx - 90) < 0.5 and abs(cy - 95) < 0.5 and abs(rr - 5) < 0.3 for cx, cy, rr in res["circles"])
    kinds = {l[5] for l in res["lines"]}
    assert {"thay", "khuat", "khung_ten"} <= kinds
    # cạnh dưới tấm 60 mm giấy (120 ở 1:2) tại y = 110
    assert any(abs(y1 - 110) < 0.4 and abs(y2 - 110) < 0.4 and abs(abs(x2 - x1) - 60) < 1.0
               for x1, y1, x2, y2, t, c in res["lines"] if c == "thay")
    assert 5 <= res["stats"]["so_vung_chu"] <= 20


def test_end_to_end_with_texts(scan, tmp_path):
    out = tmp_path / "w2.dxf"
    rep = image_to_dwg.run(scan, out, ty_le="1:2")
    assert rep.metrics["chong_hinh"]["do_phu_muc_boi_net_ve"] >= 0.95
    assert rep.metrics["chong_hinh"]["do_dung_net_ve_tren_muc"] >= 0.95
    assert any(c["name"] == "chu_chua_doc" and not c["ok"] for c in rep.checks)
    regions = json.loads((tmp_path / "w2.vung_chu.json").read_text(encoding="utf-8"))
    big = max(regions, key=lambda r: (r["bbox_mm"][2] - r["bbox_mm"][0]) * (r["bbox_mm"][3] - r["bbox_mm"][1]))
    texts = {r["id"]: "" for r in regions}
    texts[big["id"]] = {"text": "TẤM ĐẾ MẪU", "evidence": "known"}
    rep2 = image_to_dwg.run(scan, out, ty_le="1:2", texts=texts)
    assert not any(c["name"] == "chu_chua_doc" and not c["ok"] for c in rep2.checks)
    doc = ezdxf.readfile(out)
    assert not doc.audit().has_errors
    assert [t.dxf.text for t in doc.modelspace().query("TEXT")] == ["TẤM ĐẾ MẪU"]
    spec = json.loads((tmp_path / "w2.spec.json").read_text(encoding="utf-8"))
    assert spec["metadata"]["profile"] == "visual-trace" and spec["metadata"]["drawing_scale"] == 2.0
    circ = [e for e in spec["entities"] if e["type"] == "circle"]
    assert any(abs(e["radius"] - 10.0) < 0.6 for e in circ)      # Ø20 thật ở 1:2


def test_template_frame_option(scan, tmp_path):
    rep = image_to_dwg.run(scan, tmp_path / "k.dxf", ty_le="1:2", khung_mau=True)
    names = [r.dxf.name for r in ezdxf.readfile(tmp_path / "k.dxf").modelspace().query("INSERT")]
    assert names == ["STV_KHUNG_A4", "STV_KHUNG_TEN"]
    spec = json.loads((tmp_path / "k.spec.json").read_text(encoding="utf-8"))
    assert not [e for e in spec["entities"] if e.get("layer") == "Khung ten"]


def test_no_frame_warns(tmp_path):
    img = np.full((600, 800), 255, np.uint8)
    cv2.line(img, (100, 300), (700, 300), 0, 3)
    p = tmp_path / "x.png"
    cv2.imwrite(str(p), img)
    r = preflight.rectify(preflight.load(p)[0], kho="A4")
    assert not r["khung_trong"] and r["canh_bao"]
