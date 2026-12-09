# -*- coding: utf-8 -*-
"""Test offline (không cần AutoCAD): TCVN3, report, spec, thiết lập TCVN, draw_spec ghi DXF."""
import copy
import json
import math

import ezdxf
import pytest

from conftest import ROOT
from lib import config, spec, tcvn3, tcvn_setup
from lib.report import Report
import draw_spec

SAMPLE = ROOT / "samples" / "mau_toi_thieu.json"


# ---------------------------------------------------------------- TCVN3

@pytest.mark.parametrize("raw, font, want", [
    ("B¶n vÏ", ".VnTime", "Bản vẽ"),
    ("Th©n kho¸ h·m", "VnArial", "Thân khoá hãm"),
    ("B¶n vÏ", "Arial", "B¶n vÏ"),                 # font Unicode: giữ nguyên
    ("b¶n vÏ", ".VnTimeH", "BẢN VẼ"),               # font chữ hoa
    ("Đ¹i", "VNTIME.SHX", "Đại"),
    ("B¶n vÏ", "", "Bản vẽ"),                       # không biết font: nhận theo ký tự đặc trưng
    ("Ban ve 120", "", "Ban ve 120"),
    ("Sè tμi liÖu", "", "Số tài liệu"),           # chữ từ AutoCAD PDFIMPORT (0xB5 → μ)
])
def test_tcvn3_decode(raw, font, want):
    assert tcvn3.decode(raw, font) == want


def test_tcvn3_font_detect():
    assert tcvn3.is_tcvn3_font("ABCDEF+.VnArialH")
    assert tcvn3.is_tcvn3_font("TT313t00")
    assert not tcvn3.is_tcvn3_font("ArialMT")
    assert tcvn3.is_upper_font("VNTIMEH.SHX")
    assert not tcvn3.is_upper_font("VNTIME.SHX")


# ---------------------------------------------------------------- report

def test_report_status_order():
    r = Report("t")
    assert r.status == "pass"
    r.warn("a", "x")
    assert r.status == "pass_with_warnings"
    r.check("b", False, "x", "can_duyet")
    assert r.status == "needs_review"
    r.check("c", False, "x", "chan")
    assert r.status == "blocked"
    r.check("d", False, "x", "loi")
    assert r.status == "fail"
    assert r.to_dict()["errors"] == ["d: x"]


# ---------------------------------------------------------------- spec

def load_sample():
    return spec.load(SAMPLE)


def test_sample_valid():
    rep = spec.validate(load_sample())
    assert rep.status == "pass", rep.summary()


def test_old_v2_spec_accepted():
    s = spec.normalize({"schema_version": "2.0", "metadata": {"units": "mm"},
                        "entities": [{"type": "line", "start": [0, 0], "end": [1, 0]}]})
    assert s["schema"] == spec.SCHEMA
    assert spec.validate(s).status == "pass"


@pytest.mark.parametrize("mutate, check_prefix", [
    (lambda s: s["entities"].append({"id": "bao", "type": "line", "start": [0, 0], "end": [1, 1]}), "id_duy_nhat"),
    (lambda s: s["entities"].append({"type": "circle", "center": [0, 0], "radius": -1}), "duong:"),
    (lambda s: s["entities"].append({"type": "line", "start": [0, "x"], "end": [1, 1]}), "toa_do:"),
    (lambda s: s["entities"].append({"type": "xline", "points": []}), "loai:"),
    (lambda s: s["entities"].append({"type": "arc", "center": [0, 0], "radius": 2}), "truong:"),
    (lambda s: s["constraints"].append({"id": "sai", "type": "sum", "terms": [1, 2], "expected": 4}), "rang_buoc:sai"),
])
def test_spec_errors(mutate, check_prefix):
    s = copy.deepcopy(load_sample())
    mutate(s)
    rep = spec.validate(s)
    assert rep.status == "fail"
    assert any(c["name"].startswith(check_prefix) and not c["ok"] for c in rep.checks), rep.summary()


def test_strict_profile_blocks_without_units():
    s = copy.deepcopy(load_sample())
    s["metadata"]["units"] = "unitless"
    assert spec.validate(s, "strict-dimensioned").status == "blocked"


def test_geometric_constraints():
    ents = {"a": {"id": "a", "type": "line", "start": [0, 0], "end": [10, 0]},
            "b": {"id": "b", "type": "line", "start": [0, 5], "end": [10, 5.0001]},
            "c": {"id": "c", "type": "line", "start": [0, 0], "end": [0, 10]},
            "o1": {"id": "o1", "type": "circle", "center": [1, 1], "radius": 2},
            "o2": {"id": "o2", "type": "arc", "center": [1, 1.005], "radius": 3, "start_angle": 0, "end_angle": 90}}
    assert spec.eval_constraint({"type": "parallel", "entities": ["a", "b"]}, ents)[0]
    assert spec.eval_constraint({"type": "perpendicular", "entities": ["a", "c"]}, ents)[0]
    assert not spec.eval_constraint({"type": "perpendicular", "entities": ["a", "b"]}, ents)[0]
    assert spec.eval_constraint({"type": "concentric", "entities": ["o1", "o2"], "tolerance": 0.01}, ents)[0]
    assert spec.eval_constraint({"type": "sum", "terms": ["a.length"], "expected": "o1.diameter",
                                 "absolute_tolerance": 7}, ents)[0]


def test_geometry_only_forbids_annotations():
    s = copy.deepcopy(load_sample())
    s["metadata"]["profile"] = "geometry-only"
    rep = spec.validate(s)
    assert any(c["name"].startswith("cam:") for c in rep.checks)


# ---------------------------------------------------------------- thiết lập TCVN

def test_line_group_by_paper():
    assert config.line_group("A4") == "0.5"
    assert config.line_group("a1") == "0.7"
    assert config.line_group("A3", "0.7") == "0.7"


def test_arrow_is_30_degrees():
    tip, a, b = tcvn_setup.arrow_points()
    ang = math.degrees(math.atan2(a[1], -a[0]) - math.atan2(b[1], -b[0]))
    assert abs(ang - 30) < 1e-9


def test_setup_dxf_tables():
    doc = ezdxf.new("R2018", setup=False)
    v = tcvn_setup.setup_dxf(doc, "0.7")
    assert doc.layers.get("Net dam").dxf.lineweight == 70
    assert doc.layers.get("Net khuat").dxf.linetype == "ACAD_ISO02W100"
    assert doc.layers.get("Phu tro").dxf.plot == 0
    ds = doc.dimstyles.get("TCVN")
    assert ds.dxf.dimdsep == ord(",")
    assert ds.dxf.dimblk == "_TCVN30"
    assert v["dimexe"] == pytest.approx(2.1)
    assert doc.header["$INSUNITS"] == 4


# ---------------------------------------------------------------- draw_spec

@pytest.mark.parametrize("etype, text, measured, want, warn", [
    ("linear_dimension", "120", 120.0, "<>", False),
    ("linear_dimension", "120,0", 120.0, "<>", False),
    ("linear_dimension", "Ø20", 20.0, "Ø<>", False),
    ("diameter_dimension", "Ø12", 12.0, "<>", False),
    ("radial_dimension", "R15", 15.0, "<>", False),
    ("linear_dimension", "2×Ø10", 10.0, "2×Ø<>", False),
    ("diameter_dimension", "2×Ø10", 10.0, "2×<>", False),     # '<>' đường kính đã có Ø
    ("diameter_dimension", "4 lỗ Ø11", 11.0, "4 lỗ <>", False),
    ("radial_dimension", "4×R5", 5.0, "4×<>", False),
    ("linear_dimension", "125", 120.0, "125", True),
    ("linear_dimension", "(120)", 120.0, "(<>)", False),       # kích thước tham khảo
    ("linear_dimension", "M10x1,5", 10.0, "M<>x1,5", False),
    ("angular_dimension", "45°", 45.0, "<>", False),
    ("linear_dimension", "Ø20H7", 20.0, "Ø<>H7", False),
])
def test_dim_text(etype, text, measured, want, warn):
    e = {"type": etype, "text": text}
    if text.endswith("H7"):
        e["fit"] = "H7"
    got, note = draw_spec.dim_text(e, measured)
    assert got == want
    assert bool(note) == warn


def test_draw_dxf(tmp_path):
    out = tmp_path / "mau.dxf"
    rep = draw_spec.run(str(SAMPLE), str(out), report_path=str(tmp_path / "r.json"))
    assert rep.status == "pass", rep.summary()
    doc = ezdxf.readfile(out)
    assert not doc.audit().has_errors
    msp = doc.modelspace()
    n = len(json.loads(SAMPLE.read_text(encoding="utf-8"))["entities"])
    assert rep.metrics["tong_da_ve"] == n
    dims = msp.query("DIMENSION")
    assert len(dims) == 6
    assert all(d.dxf.text == "<>" for d in dims)
    assert {d.dxf.layer for d in dims} == {"Kich thuoc"}
    assert msp.query("TEXT")[0].dxf.text.startswith("Tấm đế")


def test_dry_run_no_output(tmp_path):
    rep = draw_spec.run(str(SAMPLE), None, dry_run=True)
    assert rep.status == "pass"
    assert rep.metrics["nhom_net"] == "0.5"


def test_acad_version_from_config():
    v, info = config.acad_version("2027")
    assert info["progid"] == "AutoCAD.Application.26"
    with pytest.raises(KeyError):
        config.acad_version("1999")


def test_kieu_chu_tcvn_nghieng():
    """Yêu cầu người dùng 09/12/2026: chữ Arial nghiêng, không dùng chữ đứng."""
    import ezdxf
    from lib import tcvn_audit, tcvn_setup
    f = tcvn_setup.text_font()
    assert f["typeface"] == "Arial" and f["nghieng"] and f["font_file"] == "ariali.ttf"
    doc = ezdxf.new("R2018", setup=False)
    tcvn_setup.setup_dxf(doc, "0.5")
    st = doc.styles.get("TCVN")
    assert st.dxf.font == "ariali.ttf" and st.get_extended_font_data() == ("Arial", True, False)
    assert tcvn_audit.style_italic(st)
    up = doc.styles.add("DUNG", font="arial.ttf")
    assert not tcvn_audit.style_italic(up)
