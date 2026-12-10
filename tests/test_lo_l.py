# -*- coding: utf-8 -*-
"""Test offline Lô L (v1.2.0): tối ưu tốc độ và chạy độc lập – chạy lô một phiên AutoCAD, đóng gói .pyz, chồng hình
W1 cắt đoạn, xem trước dựng đường nhanh (PDF giống hệt), kích thước đường kính thống nhất giữa các backend."""
import json
import subprocess
import sys

import ezdxf
import numpy as np
import pymupdf
import pytest
import shapely

from conftest import ROOT
from lib import acad_link, preview, preview_nhanh

PY = [sys.executable, "-X", "utf8"]


def test_chay_lo_dxf_only(tmp_path):
    """Lô toàn lệnh DXF: không mở AutoCAD, một lệnh lỗi không làm mất kết quả các lệnh sau."""
    import chay_lo
    spec = ROOT / "samples" / "tam_de_td01.json"
    (tmp_path / "lo.txt").write_text(
        "# lô thử\n"
        f'validate_spec --spec "{spec}" --report v.json\n'
        f'draw_spec --spec "{spec}" --out td.dxf --ghi-de --report d.json\n'
        "khong_co_lenh_nay --x 1\n"
        f'draw_spec --spec "{spec}" --out td2.dxf --ghi-de --khong-xem-truoc\n', encoding="utf-8")
    rep = chay_lo.run(str(tmp_path / "lo.txt"), str(tmp_path / "lo.json"))
    rows = rep.metrics["lenh"]
    assert [r["ma_thoat"] for r in rows] == [0, 0, 1, 0] and rep.status == "fail"
    assert "ModuleNotFoundError" in rows[2]["loi"]
    assert (tmp_path / "td.dxf").is_file() and (tmp_path / "td2.dxf").is_file()   # đường dẫn tính từ thư mục lô
    assert json.loads((tmp_path / "d.json").read_text(encoding="utf-8"))["status"] == "pass"
    assert acad_link._SHARED is None and not acad_link._SHARE_ON


def test_shared_session_borrow(monkeypatch):
    """Trong dung_chung(): ComSession mượn phiên chủ – không khởi động AutoCAD, đóng chỉ đóng bản vẽ của mình."""
    closed = []

    class FakeDoc:
        def Close(self, *a):
            closed.append(self)

    owner = acad_link.ComSession.__new__(acad_link.ComSession)
    owner.__dict__.update(acad=object(), pid=4242, version="2027", created=True, borrowed=False, _owner=True,
                          _opened=[], attach=False)
    monkeypatch.setattr(acad_link, "_SHARE_ON", True)
    monkeypatch.setattr(acad_link, "_SHARED", owner)
    monkeypatch.setattr(acad_link.ComSession, "close_doc", lambda self, d: closed.append(d))
    s = acad_link.ComSession(version="2027").connect()
    assert s.borrowed and s.acad is owner.acad and s.pid == 4242 and not s.created
    d = FakeDoc()
    s._opened.append(d)
    s.close()
    assert closed == [d] and s.acad is None and owner.acad is not None          # AutoCAD chủ vẫn sống
    s2 = acad_link.ComSession(version="2027", attach=True)
    assert s2.attach                                                            # --attach không bao giờ mượn


def test_dong_goi_pyz_runs_standalone(tmp_path):
    import dong_goi
    pyz, n = dong_goi.build(tmp_path / "autocad_stv.pyz")
    assert n > 50
    spec = ROOT / "samples" / "tam_de_td01.json"
    r = subprocess.run([*PY, str(pyz), "validate_spec", "--spec", str(spec)], capture_output=True, text=True,
                       cwd=tmp_path, encoding="utf-8")
    assert r.returncode == 0 and "pass" in r.stdout
    r = subprocess.run([*PY, str(pyz), "draw_spec", "--spec", str(spec), "--out", "td.dxf", "--khong-xem-truoc"],
                       capture_output=True, text=True, cwd=tmp_path, encoding="utf-8")
    assert r.returncode == 0 and (tmp_path / "td.dxf").is_file()
    r = subprocess.run([*PY, str(pyz)], capture_output=True, text=True, cwd=tmp_path, encoding="utf-8")
    assert "draw_spec" in r.stdout and "chay_lo" in r.stdout


def test_w1_coverage_segments_exact():
    from shapely import STRtree
    from pdf import verify
    rng = np.random.default_rng(1)
    t = np.linspace(0, 2 * np.pi, 400)
    long_poly = shapely.LineString(np.c_[50 * np.cos(t), 30 * np.sin(t)])             # polyline dài như viền chữ
    targets = [long_poly, shapely.LineString([(0, 0), (100, 5)]), shapely.LineString([(-40, -40), (-40, 40)])]
    pts = rng.uniform(-60, 110, (3000, 2))
    _, d_old = STRtree(np.array(targets, dtype=object)).query_nearest(shapely.points(pts), return_distance=True,
                                                                        all_matches=False)
    m, d_new = verify._coverage(pts, targets, 0.5)
    assert np.allclose(np.asarray(d_old), d_new, atol=1e-12) and m["so_diem"] == 3000 and "uoc_luong" not in m


def test_w1_coverage_big_sample_exact_ratio(monkeypatch):
    from pdf import verify
    monkeypatch.setattr(verify, "BIG_SAMPLE", 500)
    monkeypatch.setattr(verify, "BIG_SUBSAMPLE", 300)
    targets = [shapely.LineString([(0, 0), (100, 0)])]
    xs = np.linspace(0, 100, 1000)
    pts = np.c_[xs, np.where(np.arange(1000) % 10 == 0, 2.0, 0.0)]                      # 10 % điểm lệch 2 mm
    m, d = verify._coverage(pts, targets, 0.5)
    assert m["ty_le_trong_tol"] == pytest.approx(0.9) and m["max_mm"] == pytest.approx(2.0) and "uoc_luong" in m
    assert np.count_nonzero(d > 0.5) == 100


def test_preview_fast_path_identical(tmp_path):
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    msp.add_text("Chữ thử ĐẾ Ø20 – 0,5×45°", dxfattribs={"height": 5, "insert": (0, 0)})
    msp.add_circle((50, 10), 8)
    msp.add_arc((80, 10), 6, 30, 250)
    msp.add_spline([(0, 30), (20, 45), (40, 25), (60, 40)])
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    from ezdxf.addons.drawing import pymupdf as P
    orig = preview_nhanh.patched
    try:
        preview_nhanh.patched = lambda: __import__("contextlib").nullcontext()     # tắt bản nhanh
        preview.render(doc, pdf=str(a), kho="A4")
    finally:
        preview_nhanh.patched = orig
    preview.render(doc, pdf=str(b), kho="A4")
    assert P.add_path_to_shape is not preview_nhanh.fast_add_path_to_shape        # đã trả lại bản gốc
    assert pymupdf.open(a)[0].read_contents() == pymupdf.open(b)[0].read_contents()


def test_lisp_diameter_text_side_like_dxf(tmp_path):
    import spec_to_lisp
    sp = {"schema": "stv.dwg/1.0", "metadata": {"title": "t", "units": "mm"}, "entities": [
        {"id": "c", "type": "circle", "center": [0, 0], "radius": 10},
        {"id": "d", "type": "diameter_dimension", "center": [0, 0], "chord": [7.071, -7.071], "text": "Ø20"}]}
    (tmp_path / "s.json").write_text(json.dumps(sp), encoding="utf-8")
    spec_to_lisp.build(str(tmp_path / "s.json"), str(tmp_path / "s.lsp"))
    src = (tmp_path / "s.lsp").read_text(encoding="utf-8")
    line = next(l for l in src.splitlines() if "AddDimDiametric" in l)
    # điểm đối diện chord (list (- (* 2.0 cx) hx) …) đứng TRƯỚC chord: AutoCAD đặt chữ phía điểm thứ nhất
    assert "'AddDimDiametric (list (- (* 2.0" in line and line.index("(list (- (* 2.0") < line.index("(list 7.071 -7.071")
