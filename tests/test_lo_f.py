# -*- coding: utf-8 -*-
"""Test offline Lô F (v1.1.1): sửa 9 điểm yếu tìm ra khi thử mục 7 – đối chứng đủ định nghĩa khi chép, hình trong
khung, đồ nét tự do theo tâm nét, vùng không phải chữ của W2, ảnh xem trước không cắt nét mép, mốc nhất quán (ở
test_lo_c), nhận dạng TCVN3, ghi chú chuyển đổi spec v2."""
import json

import cv2
import ezdxf
import numpy as np
import pytest

from conftest import ROOT
from image import trace as w2trace
from image import trace_tu_do
from lib import dwg_compare, dwg_profile, preview, spec as specmod, tcvn3, tcvn_audit


def _defs_doc(path, extra=True):
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    doc.layers.add("DUNG")
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "DUNG"})
    if extra:                                           # định nghĩa không dùng – như block khung tên của file mẫu
        doc.layers.add("KHONG_DUNG")
        blk = doc.blocks.new("Khung ten BK")
        blk.add_line((0, 0), (185, 0))
        doc.styles.add("VN_THUA", font="arial.ttf")
    doc.saveas(path)
    return dwg_profile.profile(ezdxf.readfile(path), path)


def test_copy_compare_requires_all_definitions(tmp_path):
    full = _defs_doc(tmp_path / "nguon.dxf")
    purged = _defs_doc(tmp_path / "ban_sao.dxf", extra=False)
    rep = dwg_compare.compare(full, purged, "chep")
    bad = {c["name"] for c in rep.checks if not c["ok"] and c["level"] == "loi"}
    assert rep.status == "fail" and {"dinh_nghia_block", "dinh_nghia_layer", "dinh_nghia_kieu_chu"} <= bad
    assert rep.metrics["dinh_nghia"]["block"]["thieu"] == 1
    rep = dwg_compare.compare(full, purged, "chep_dang_dung")          # --chi-dang-dung: thiếu không dùng = thông tin
    assert rep.status == "pass", rep.summary()
    assert dwg_compare.compare(full, full, "chep").status == "pass"


def test_frame_fit_and_title_overlap(tmp_path):
    import draw_spec
    out = tmp_path / "td.dxf"
    assert draw_spec.run(str(ROOT / "samples" / "tam_de_td01.json"), str(out)).status == "pass"
    doc = ezdxf.readfile(out)
    fit = tcvn_audit.frame_fit(doc)
    assert fit and not fit["ngoai"] and not fit["de_khung_ten"] and fit["khung"][0]["kho"] == "A4"
    x0, y0, x1, y1 = fit["khung"][0]["khung_trong"]
    doc.modelspace().add_line((x1 - 20, y0 + 10), (x1 - 5, y0 + 10))  # nằm trong vùng khung tên
    doc.modelspace().add_circle((x1 + 30, y0 + 50), 5)                 # ra ngoài khung
    fit = tcvn_audit.frame_fit(doc)
    assert [i["loai"] for i in fit["ngoai"]] == ["CIRCLE"] and [i["loai"] for i in fit["de_khung_ten"]] == ["LINE"]


def _screenshot():
    img = np.full((520, 820), 30, np.uint8)
    cv2.rectangle(img, (80, 80), (620, 400), 230, 2)
    cv2.circle(img, (350, 240), 70, 230, 2)
    cv2.line(img, (80, 460), (620, 480), 210, 1)
    return img


def test_free_trace_stroke_centre_and_no_fragments():
    mask, pol = trace_tu_do.ink_mask(_screenshot())
    box = trace_tu_do.crop_box(mask)
    tr = trace_tu_do.trace(mask, circles=True)
    spec = trace_tu_do.to_spec(tr, mask.shape, box, 0.5)
    lines = [e for e in spec["entities"] if e["type"] == "line"]
    circ = [e for e in spec["entities"] if e["type"] == "circle"]
    assert len(lines) == 5 and len(circ) == 1 and tr["stats"]["polyline"] == 0      # xiên = 1 đoạn, không vẽ trùng
    assert circ[0]["radius"] == pytest.approx(35.0, abs=0.3)
    hor = sorted((e for e in lines if e["start"][1] == e["end"][1]), key=lambda e: e["start"][1])
    ver = sorted((e for e in lines if e["start"][0] == e["end"][0]), key=lambda e: e["start"][0])
    assert len(hor) == 2 and len(ver) == 2
    assert hor[1]["start"][1] - hor[0]["start"][1] == pytest.approx(160.0, abs=0.3)
    assert ver[1]["start"][0] - ver[0]["start"][0] == pytest.approx(270.0, abs=0.3)
    # góc chữ nhật khép kín: đầu mút cạnh ngang trùng cạnh đứng
    xs = {round(p, 3) for e in hor for p in (e["start"][0], e["end"][0])}
    assert xs == {round(ver[0]["start"][0], 3), round(ver[1]["start"][0], 3)}


def test_w2_split_text_region_merged():
    # hai nửa của "Ø20" bị nét viền cắt ngang (khe 0,4 mm) → một vùng; hai dòng chữ cách nhau xa → giữ riêng
    r = w2trace._merge_regions([(102.7, 78.4, 112.8, 79.9, 0), (102.5, 80.3, 112.9, 82.5, 0),
                                (102.6, 86.0, 112.8, 89.5, 0)])
    assert len(r) == 2 and r[0][1] == 78.4 and r[0][3] == 82.5


def test_w2_collinear_pieces_not_hatch():
    s = 10.0
    pieces = [(1017.8, 835.8, 995.3, 857.4, 136.3), (987.6, 865.6, 941.0, 912.0, 135.2),
              (930.0, 923.0, 907.0, 946.0, 135.0), (872.0, 981.0, 897.0, 956.0, 135.0)]
    assert w2trace._hatch_flags(pieces, s) == [False] * 4                          # khúc thẳng hàng ≠ gạch mặt cắt
    merged = w2trace._merge_collinear(pieces, s)
    assert len(merged) == 1
    hatch = [(0, 0, 50, 50, 45.0), (30, 0, 80, 50, 45.0), (60, 0, 110, 50, 45.0)]
    assert len(w2trace._merge_collinear(hatch, s)) == 3 and all(w2trace._hatch_flags(hatch, s))


def test_preview_keeps_edge_lines():
    doc = ezdxf.new()
    doc.modelspace().add_lwpolyline([(0, 0), (100, 0), (100, 50), (0, 50)], close=True)
    img, to_px, _ = preview.render_array(doc, 100)
    ink = img < 128
    (x0, _), (x1, _) = to_px(0, 0), to_px(100, 50)
    left = ink[:, int(round(x0)) - 1:int(round(x0)) + 2].sum()
    right = ink[:, int(round(x1)) - 1:int(round(x1)) + 2].sum()
    assert left > 0 and right > 0.8 * left and preview.plan(doc)["box"][2] > 100


@pytest.mark.parametrize("text,want", [
    ("Tấm đế – thép CT3, dày 10", False), ("Yêu cầu kỹ thuật: vát 0,5×45°", False), ("Thép C45", False),
    ("Ø20", False), ("TÊm ®Õ", True), ("Tê sè", True), ("B¶ng kª", True), ("Chi tiÕt", True), ("ThÐp CT3", True)])
def test_tcvn3_detection_unicode_not_flagged(text, want):
    assert tcvn3.looks_tcvn3(text) is want


def test_profile_unicode_text_no_tcvn3_risk(tmp_path):
    doc = ezdxf.new("R2018")
    doc.modelspace().add_text("Yêu cầu kỹ thuật: cạnh sắc vát 0,5×45°")
    doc.modelspace().add_text("Tấm đế – thép CT3")
    pr = dwg_profile.profile(doc)
    assert pr["chu"]["nghi_tcvn3"] == 0 and not any("TCVN3" in r for r in pr["rui_ro"])


def test_v2_conversion_notes_reported():
    d = json.loads((ROOT / "evals" / "spec-v2-tuong-thich" / "files" / "spec_cu.json").read_text(encoding="utf-8"))
    sp = specmod.normalize(d)
    rep = specmod.validate(sp)
    joined = " ".join(rep.assumptions)
    assert "v2" in joined and "layer v2 → TCVN" in joined
    if d.get("metadata", {}).get("text_style"):
        assert "text_style" in joined
