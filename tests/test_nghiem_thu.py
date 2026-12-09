# -*- coding: utf-8 -*-
"""Test offline Lô B: ảnh xem trước khổ cố định, chồng hình có điểm neo, manifest, kiểm yêu cầu của inspect_dwg."""
import json
import math

import cv2
import ezdxf
import numpy as np

from conftest import ROOT
import draw_spec
import inspect_dwg
import so_chong_hinh
import xem_truoc
from image import compare
from lib import preview
from lib.report import Report, manifest


def _dxf(tmp_path, name="tam_de_td01"):
    out = tmp_path / f"{name}.dxf"
    draw_spec.run(str(ROOT / "samples" / f"{name}.json"), str(out))
    return out


def _ring_hit(img, f, s, x, y, r):
    c = f(x, y)
    ink = img < 160
    hits = []
    for t in np.linspace(0, 2 * math.pi, 72, endpoint=False):
        px, py = int(round(c[0] + r * s * math.cos(t))), int(round(c[1] - r * s * math.sin(t)))
        hits.append(ink[py - 1:py + 2, px - 1:px + 2].any())
    return float(np.mean(hits))


def test_preview_page_and_transform(tmp_path):
    p = _dxf(tmp_path)
    img, f, info = preview.render_array(ezdxf.readfile(p), dpi=100)
    assert info["trang_mm"] == [210.0, 297.0] and abs(img.shape[1] - 210 / 25.4 * 100) <= 2
    assert _ring_hit(img, f, info["px_mm"], 80, 50, 15) == 1.0          # lỗ Ø30 đúng vị trí
    rep = xem_truoc.run(str(p), png=str(tmp_path / "a.png"), pdf=str(tmp_path / "a.pdf"))
    assert rep.status == "pass" and (tmp_path / "a.pdf").stat().st_size > 1000


def test_preview_without_frame(tmp_path):
    p = _dxf(tmp_path, "mau_toi_thieu")
    img, f, info = preview.render_array(ezdxf.readfile(p), dpi=100, kho="A4")
    assert "không có khung" in info["nguon"]
    assert _ring_hit(img, f, info["px_mm"] / info["k"], 30, 30, 6) == 1.0


def _fake_photo(tmp_path):
    p = _dxf(tmp_path)
    img, f, _ = preview.render_array(ezdxf.readfile(p), dpi=120)
    h, w = img.shape
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]),
                                    np.float32([[50, 30], [w + 15, 70], [w - 25, h + 50], [25, h - 5]]))
    photo = cv2.warpPerspective(img, M, (w + 80, h + 100), borderValue=230)
    photo = np.clip(photo + np.random.default_rng(0).normal(0, 5, photo.shape), 0, 255).astype(np.uint8)
    src = tmp_path / "anh.png"
    cv2.imencode(".png", photo)[1].tofile(str(src))
    pts = [(0, 0), (160, 0), (160, 100), (0, 100), (80, 50)]
    sp = [cv2.perspectiveTransform(np.float32([[f(*q)]]), M)[0][0].tolist() for q in pts]
    neo = tmp_path / "neo.json"
    neo.write_text(json.dumps({"source_points": sp, "cad_points": [list(q) for q in pts]}), encoding="utf-8")
    return p, src, neo


def test_compare_with_anchors_and_auto(tmp_path):
    p, src, neo = _fake_photo(tmp_path)
    for anchors in (str(neo), None):
        rep = so_chong_hinh.run(str(src), str(p), str(tmp_path / "ss"), anchors, dpi=120)
        m = rep.metrics
        assert rep.status == "pass", rep.summary()
        assert m["cad_den_nguon"]["p95_mm"] <= 0.5 and m["do_phu_nguon"]["0.5mm"] >= 0.95
    for k in ("canh_nhau", "chong_hinh", "sai_khac", "thieu", "thua"):
        assert (tmp_path / "ss" / f"{p.stem}.{k}.png").is_file()


def test_compare_detects_missing(tmp_path):
    p, src, neo = _fake_photo(tmp_path)
    doc = ezdxf.readfile(p)
    for e in list(doc.modelspace().query("CIRCLE")):
        doc.modelspace().delete_entity(e)
    q = tmp_path / "thieu_lo.dxf"
    doc.saveas(q)
    rep = so_chong_hinh.run(str(src), str(q), str(tmp_path / "ss2"), str(neo), dpi=120)
    full = so_chong_hinh.run(str(src), str(p), str(tmp_path / "ss3"), str(neo), dpi=120)
    assert rep.metrics["do_phu_nguon"]["0.25mm"] < full.metrics["do_phu_nguon"]["0.25mm"]


def test_register_rejects_few_points():
    img = np.full((50, 50), 255, np.uint8)
    try:
        compare.register(img, img, {"source_points": [[0, 0], [1, 1]], "cad_points": [[0, 0], [1, 1]]})
    except ValueError as exc:
        assert "4 điểm" in str(exc)
    else:
        raise AssertionError("phải báo thiếu điểm neo")


def test_manifest_worst_status(tmp_path):
    a = Report("t.a")
    a.check("x", True)
    b = Report("t.b")
    b.check("y", False, "cần người xem", "can_duyet")
    b.assumptions.append("[KN] giả định")
    f = tmp_path / "f.txt"
    f.write_text("abc", encoding="utf-8")
    m = manifest(tmp_path / "m.json", [a, b], {"ban_ve": str(f), "khong_co": str(tmp_path / "nope")})
    assert m["status"] == "needs_review" and [x["vai_tro"] for x in m["files"]] == ["ban_ve"]
    assert m["assumptions"] == ["[KN] giả định"] and len(m["files"][0]["sha256"]) == 64


def test_inspect_requirements_offline():
    info = {"sysvars": {"INSUNITS": 4}, "layers": {"Net dam": {}}, "entities_by_layer": {"Net dam": 3},
            "entities_by_type": {"AcDbLine": 3, "AcDbText": 1}}
    rep = Report("t")
    inspect_dwg.check_requirements(info, rep, "mm", ["Net dam", "Duong tam"], True, ["text"])
    bad = {c["name"] for c in rep.checks if not c["ok"]}
    assert bad == {"layer_bat_buoc:Duong tam", "chi_hinh_hoc", "cam:text"}
    boxes = [("AcDbLine", str(i), i, 0, i + 1, 1) for i in range(20)] + [("AcDbLine", "X", 1e6, 1e6, 1e6 + 1, 1e6 + 1)]
    assert [o["handle"] for o in inspect_dwg.outliers(boxes)] == ["X"]
