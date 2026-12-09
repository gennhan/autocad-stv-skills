# -*- coding: utf-8 -*-
"""Test offline GĐ3 lô 2: entity mới (hatch, spline, ellipse, mleader, balloon, roughness, gdt, parts_list),
bảng kê trên bản vẽ và tờ riêng, tao_bang_ke, stvplot_run (phần không cần AutoCAD)."""
import copy
import json
import math
from collections import Counter

import ezdxf
import pytest

from conftest import ROOT
import draw_spec
import stvplot_run
import tao_bang_ke
from lib import bang_ke, khung, ky_hieu, spec

SAMPLE = ROOT / "samples" / "mau_ban_ve_lap.json"


def test_sample_assembly_valid():
    rep = spec.validate(spec.load(SAMPLE))
    assert rep.status == "pass", rep.summary()


@pytest.mark.parametrize("ent, prefix", [
    ({"type": "hatch", "boundary": [[[0, 0], [1, 0]]]}, "toa_do:"),
    ({"type": "gdt", "point": [0, 0], "frames": [{"dac_trung": "khong_co"}]}, "toa_do:"),
    ({"type": "roughness", "point": [0, 0], "kieu": "la"}, "toa_do:"),
    ({"type": "ellipse", "center": [0, 0], "major_axis": [5, 0], "ratio": 1.5}, "toa_do:"),
    ({"type": "text", "text": "x", "point": [0, 0], "align": "tren"}, "toa_do:"),
])
def test_new_entity_errors(ent, prefix):
    s = copy.deepcopy(spec.load(SAMPLE))
    s["entities"].append(ent)
    rep = spec.validate(s)
    assert rep.status == "fail" and any(c["name"].startswith(prefix) and not c["ok"] for c in rep.checks)


def test_draw_assembly_dxf(tmp_path):
    out = tmp_path / "bvl.dxf"
    rep = draw_spec.run(str(SAMPLE), str(out))
    assert rep.status == "pass", rep.summary()
    doc = ezdxf.readfile(out)
    assert not doc.audit().has_errors
    msp = doc.modelspace()
    n = Counter(e.dxftype() for e in msp)
    assert (n["HATCH"], n["SPLINE"], n["ELLIPSE"], n["MULTILEADER"], n["TOLERANCE"], n["LEADER"]) == (3, 1, 1, 3, 1, 1)
    tol = msp.query("TOLERANCE")[0]
    assert tol.dxf.content == r"{\Fgdt;f}%%v0,05%%vA"
    nham = [r for r in msp.query("INSERT") if r.dxf.name.startswith("STV_NHAM")]
    assert sorted(r.dxf.name for r in nham) == ["STV_NHAM_CAT", "STV_NHAM_CAT", "STV_NHAM_NGOAC"]
    assert "(" not in {t.dxf.text for t in msp.query("TEXT")}         # ngoặc là cung trong block, không phải chữ
    assert {a.dxf.text for r in nham for a in r.attribs} >= {"3,2", "6,3"}
    assert msp.query("HATCH")[2].dxf.pattern_angle == pytest.approx(90)
    # bảng kê: 3 hàng + tiêu đề, sát trên khung tên
    texts = {t.dxf.text for t in msp.query("TEXT")}
    assert {"Vị trí", "Tên gọi", "Đế gá", "Bu lông M10×40 ISO 4017-8.8"} <= texts


def test_gdt_content_and_errors():
    c = ky_hieu.gdt_content([{"dac_trung": "vi_tri", "dung_sai": "0,1", "duong_kinh": True, "bo_tro": "M",
                              "chuan": ["A", "B"]}])
    assert c == r"{\Fgdt;j}%%v{\Fgdt;n}0,1{\Fgdt;m}%%vA%%vB"
    with pytest.raises(ValueError):
        ky_hieu.gdt_content([{"dac_trung": "xyz"}])


def test_roughness_symbol_geometry():
    geo, short_top, long_top = ky_hieu.nham_geometry()
    assert short_top[1] == pytest.approx(1.5) and long_top[1] == pytest.approx(3.0)
    a = math.degrees(math.atan2(short_top[1], short_top[0]) - math.atan2(long_top[1], long_top[0]))
    assert a == pytest.approx(60.0)
    (c, r) = geo["khong_cat"][1]
    assert c[1] * math.sin(math.radians(30)) == pytest.approx(r)      # tròn tiếp xúc hai nhánh


def test_roughness_value_clear_of_long_branch():
    """Trị số căn phải sát nhánh dài: chữ dài bao nhiêu cũng không đè nhánh dài (lỗi '12,5' cũ)."""
    x, y = ky_hieu.nham_value_point()                                   # mép phải chữ, cố định
    t60 = math.tan(math.radians(60))
    assert x < y / t60                                                  # trái nhánh dài tại chân chữ
    assert y > 1.5                                                      # trên đỉnh nhánh ngắn
    assert y + 1.0 < 3.0                                                # dưới đỉnh nhánh dài


def test_roughness_general_brackets():
    """'(√)': ngoặc cung cao 3,5h ôm √ cùng cỡ, không chạm √, cả cụm gọn trong ~7,3h bên phải đỉnh."""
    lines, arcs = ky_hieu.nham_ngoac_geometry()
    xs = [p[0] for a in lines for p in a]
    ys = [p[1] for a in lines for p in a]
    (cl, r, a0, a1), (cr, r2, b0, b1) = arcs
    left_inner = cl[0] - r * math.cos(math.radians(30))                # đầu mút ngoặc trái
    right_inner = cr[0] + r2 * math.cos(math.radians(30))              # đầu mút ngoặc phải
    assert left_inner < min(xs) and max(xs) < right_inner
    assert min(xs) - left_inner == pytest.approx(0.5) and right_inner - max(xs) == pytest.approx(0.5)
    assert cl[1] - r / 2 <= min(ys) and max(ys) <= cl[1] + r / 2       # dây cung 3,5h ôm √ cao 3h
    assert cl[0] - r > 3.0 / math.tan(math.radians(60))                # cách mép phải ký hiệu chính
    assert ky_hieu.nham_chung_rong() == pytest.approx(7.27, abs=0.01)


def test_parts_list_on_drawing():
    info = khung.frame_info("A3", "TK", (0.0, 0.0), 1.0)
    rows = [{"vi_tri": str(i), "ten": f"Chi tiết {i}", "so_luong": "1"} for i in range(1, 4)]
    ents, meta = bang_ke.tren_ban_ve(rows, info)
    assert meta["rong"] == pytest.approx(140.0) and meta["tren_cung"] == pytest.approx(60 + 10 + 3 * 8)
    xs = [e["end"][0] for e in ents if e["type"] == "line"]
    assert max(xs) == pytest.approx(info["khung_ten"][2])        # căn mép phải khung tên
    first = next(e for e in ents if e["type"] == "text" and e["text"] == "1")
    assert 70 < first["point"][1] < 78                            # hàng 1 sát trên hàng tiêu đề


def test_parts_list_sheets_and_sections():
    rows = [{"phan": "Chi tiết", "vi_tri": "1", "ten": "A"}, {"phan": "Tài liệu", "ky_hieu": "X.BL", "ten": "BVL"}]
    order = bang_ke.sap_xep_phan(rows)
    assert [r.get("_tieu_de_phan") or r.get("ten") for r in order] == ["Tài liệu", "BVL", "Chi tiết", "A"]
    many = [{"vi_tri": str(i), "ten": "x"} for i in range(60)]
    ents, frames = bang_ke.to_rieng(many, {"KY_HIEU": "K"})
    assert len(frames) == 3 and [f["thuoc_tinh"]["TO"] for f in frames] == ["1", "2", "3"]
    assert all(f["thuoc_tinh"]["SO_TO"] == "3" and f["mau"] == "BK" for f in frames)
    assert frames[1]["goc"][0] == pytest.approx(230.0)


def test_tao_bang_ke_from_csv(tmp_path):
    info, rows = tao_bang_ke.read_rows(ROOT / "samples" / "bang_ke_mau.csv")
    s = tao_bang_ke.build_spec(rows, {"KY_HIEU": "K", "TEN": "T"})
    assert spec.validate(s).status == "pass"
    assert len(s["metadata"]["khung"]) == 2
    p = tmp_path / "bk.json"
    p.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    rep = draw_spec.run(str(p), str(tmp_path / "bk.dxf"))
    assert rep.status == "pass", rep.summary()
    names = Counter(r.dxf.name for r in ezdxf.readfile(tmp_path / "bk.dxf").modelspace().query("INSERT"))
    assert names["STV_KHUNG_A4"] == 2 and names["STV_KHUNG_TEN_BK"] == 2


def test_text_alignment_dxf(tmp_path):
    s = {"schema": "stv.dwg/1.0", "metadata": {"units": "mm"},
         "entities": [{"type": "text", "text": "G", "point": [10, 10], "align": "giua"}]}
    p = tmp_path / "t.json"
    p.write_text(json.dumps(s), encoding="utf-8")
    draw_spec.run(str(p), str(tmp_path / "t.dxf"))
    t = ezdxf.readfile(tmp_path / "t.dxf").modelspace().query("TEXT")[0]
    assert (t.dxf.halign, t.dxf.valign) == (1, 2) and tuple(t.dxf.align_point)[:2] == (10, 10)


def test_stvplot_lisp_string():
    assert stvplot_run._lisp_str(r'D:\a b\c"d.lsp') == '"D:/a b/c\\"d.lsp"'
