# -*- coding: utf-8 -*-
"""Test offline luồng W1 (PDF vector → spec → DXF → chồng hình) trên PDF tổng hợp samples/tao_pdf_mau.py."""
import importlib.util
import math

import ezdxf
import numpy as np
import pytest

from conftest import ROOT
import draw_spec
from lib import spec as specmod
from pdf import geom
from pdf.analyze import analyze_page
from pdf.to_spec import build_spec
import pdf_to_dwg


def _sample_pdf(tmp_path):
    sp = importlib.util.spec_from_file_location("tao_pdf_mau", ROOT / "samples" / "tao_pdf_mau.py")
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    return mod.make(tmp_path / "mau.pdf")


@pytest.fixture(scope="module")
def pdf_path(tmp_path_factory):
    return _sample_pdf(tmp_path_factory.mktemp("pdf"))


@pytest.fixture(scope="module")
def built(pdf_path):
    S, res = analyze_page(pdf_path, 1)
    spec, b = build_spec(S, res)
    yield S, res, spec, b
    S.close()


def test_title_block(built):
    S, res, spec, b = built
    tb = spec["metadata"]["title_block"]
    assert tb["ty_le"] == "1:2"
    assert tb["ky_hieu"] == "STV-MAU.01.00.01"
    assert tb["vat_lieu"].endswith("C45")
    assert spec["metadata"]["drawing_scale"] == 2.0 and b.k0_src == "khung_ten"


def test_spec_valid_and_dimensions(built):
    S, res, spec, b = built
    assert specmod.validate(spec).status in ("pass", "pass_with_warnings")
    dims = [e for e in spec["entities"] if e["type"].endswith("_dimension")]
    assert sorted(e["type"] for e in dims) == ["diameter_dimension", "linear_dimension", "linear_dimension"]
    for e in dims:
        assert "measure_factor" not in e              # một tỷ lệ = k0
        assert e["evidence_level"] == "known" and "text_point" in e
        # AutoCAD hiển thị đúng số ghi
        nums = [float(x) for x in __import__("re").findall(r"\d+", e["text"])]
        assert any(abs(draw_spec.display_value(e) - v) < 1e-6 for v in nums), e


def test_layers_from_line_classes(built):
    S, res, spec, b = built
    layers = {e["layer"] for e in spec["entities"] if e["type"] in ("line", "circle")}
    assert {"Net dam", "Net khuat", "Duong tam", "Khung ten"} <= layers
    # nét đã thay bằng DIMENSION không vẽ lại
    assert not [e for e in spec["entities"] if e.get("layer") == "Kich thuoc" and e["type"] == "line"]


def test_model_scale(built):
    S, res, spec, b = built
    circ = [e for e in spec["entities"] if e["type"] == "circle" and e["layer"] == "Net dam"]
    assert len(circ) == 1 and circ[0]["radius"] == pytest.approx(10.0, abs=0.05)   # Ø20 thật ở 1:2
    d = next(e for e in spec["entities"] if e["type"] == "linear_dimension" and "120" in e["text"])
    assert abs(d["p2"][0] - d["p1"][0]) == pytest.approx(120.0, abs=0.1)


def test_end_to_end_dxf(pdf_path, tmp_path):
    out = tmp_path / "mau.dxf"
    rep = pdf_to_dwg.run(pdf_path, 1, out, overlay=True)
    assert rep.status == "pass", rep.summary()
    ch = rep.metrics["chong_hinh"]
    assert ch["do_phu_pdf_sang_dxf"]["ty_le_trong_tol"] == 1.0
    assert ch["do_dung_dxf_sang_pdf"]["ty_le_trong_tol"] == 1.0
    assert ch["so_dimension_dxf"] == 3 and not ch["dimension_ghi_khac_so_pdf"]
    doc = ezdxf.readfile(out)
    assert not doc.audit().has_errors
    assert doc.dimstyles.get("TCVN").dxf.dimscale == 2.0
    assert (tmp_path / "mau.chong_hinh.png").is_file()


def test_print_scale_differs_from_title(pdf_path, tmp_path):
    """Khung tên khai 1:1 nhưng kích thước đo theo 1:2 (trang in thu nhỏ) → dùng 1:2, cần duyệt."""
    rep = pdf_to_dwg.run(pdf_path, 1, tmp_path / "x.json", meta={"ty_le": "1:1"}, spec_only=True)
    assert rep.metrics["ty_le_chinh"] == "1:2"
    assert any(c["name"] == "ty_le_chinh" and not c["ok"] for c in rep.checks)
    assert rep.status == "needs_review"


def test_merge_keeps_overlapping_collinear():
    """[STV] hai nét thẳng hàng chồng nhau, nối tới-lui: không được gộp thành một đoạn ngắn."""
    P = np.array([[0.0, 0.0], [10.0, 0.0], [8.0, 0.0], [-2.0, 0.0]])
    els = geom.segment_polyline(P, 0.02)
    xs = sorted(x for e in els for x in (e[1][0], e[2][0]))
    assert xs[0] == pytest.approx(-2.0) and xs[-1] == pytest.approx(10.0)


def test_rounded_hexagon_is_not_circle():
    """[STV] lục giác có đỉnh nằm trên đường tròn nhưng cạnh phẳng: không nhận là đường tròn."""
    ang = np.radians(np.arange(0, 361, 60))
    P = np.column_stack([10 * np.cos(ang), 10 * np.sin(ang)])
    P = np.repeat(P, 2, axis=0)[1:-1]          # thêm đỉnh trùng để đủ ≥ 7 điểm như đường bao đóng
    els = geom.segment_polyline(P, 0.05, closed=True)
    assert all(e[0] != "circle" for e in els)
