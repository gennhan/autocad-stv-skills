# -*- coding: utf-8 -*-
"""Test offline Lô D: tham số và biểu thức, ràng buộc trong_bao / khong_chong, block (insert), solid3d, AutoLISP."""
import json

import ezdxf
import pytest

from conftest import ROOT
import draw_spec
import spec_to_lisp
from lib import bieu_thuc as bt
from lib import lisp, spec as specmod

TS = ROOT / "samples" / "tam_de_tham_so.json"
T3 = ROOT / "samples" / "tam_de_3d.json"


def test_expressions():
    p = bt.resolve_params({"L": 160, "a": 15, "B": "=L*0.625", "c": "=B-2*a"})
    assert p == {"L": 160.0, "a": 15.0, "B": 100.0, "c": 70.0}
    assert bt.evaluate("=sqrt(9)+cos(60)*2+max(a,3)", p) == pytest.approx(3 + 1 + 15)
    with pytest.raises(bt.BieuThucLoi):
        bt.resolve_params({"x": "=y+1", "y": "=x+1"})
    for bad in ("=__import__('os')", "=a.real", "=[1,2]", "=open('f')"):
        with pytest.raises(bt.BieuThucLoi):
            bt.evaluate(bad, p)
    assert bt.substitute({"t": "4 lỗ Ø{d}", "m": "{\\W0.75;X}"}, {"d": 5.5})[0] == {"t": "4 lỗ Ø5,5", "m": "{\\W0.75;X}"}


def test_lisp_names_and_exprs():
    assert bt.lisp_name("D") == "p:_d" and bt.lisp_name("d") == "p:d" and bt.lisp_name("Lx") == "p:_lx"
    assert bt.to_lisp("=L-2*a") == "(- p:_l (* 2.0 p:a))"
    assert bt.to_lisp("=sin(30)") == "(sin (* 30.0 (/ pi 180.0)))"
    assert bt.to_lisp(5) == "5.0"


def test_params_override_and_text():
    sp = specmod.load(TS, {"L": 200})
    rect = next(e for e in sp["entities"] if e["id"] == "bao")
    assert rect["p2"] == [200.0, 100.0]
    assert next(e for e in sp["entities"] if e["id"] == "kt-lo")["text"] == "4 lỗ Ø11"
    assert specmod.validate(sp).status == "pass"
    bad = json.loads(TS.read_text(encoding="utf-8"))
    bad["entities"][0]["p2"] = ["=L", "=KHONG_CO"]
    rep = specmod.validate(specmod.normalize(bad))
    assert rep.status == "fail" and "bieu_thuc" in {c["name"] for c in rep.checks if not c["ok"]}


def test_constraints_bound_overlap():
    base = {"schema": "stv.dwg/1.0", "metadata": {"units": "mm", "profile": "thiet-ke"},
            "entities": [{"id": "b", "type": "rectangle", "p1": [0, 0], "p2": [100, 50]},
                         {"id": "c1", "type": "circle", "center": [20, 25], "radius": 10},
                         {"id": "c2", "type": "circle", "center": [35, 25], "radius": 10},
                         {"id": "c3", "type": "circle", "center": [95, 25], "radius": 10}],
            "constraints": [{"id": "tb", "type": "trong_bao", "entities": ["c1", "c3"], "bao": "b"},
                            {"id": "kc", "type": "khong_chong", "entities": ["c1", "c2", "c3"]},
                            {"id": "ok", "type": "khong_chong", "entities": ["c1", "c3"]}]}
    rep = specmod.validate(specmod.normalize(base))
    bad = {c["name"] for c in rep.checks if not c["ok"]}
    assert any("tb" in n for n in bad) and any("kc" in n for n in bad) and not any(n.endswith(":ok") for n in bad)


def test_blocks_insert_dxf(tmp_path):
    out = tmp_path / "ts.dxf"
    rep = draw_spec.run(str(TS), str(out), params={"L": 200})              # 1:1: tấm 200 tràn khung A4 đứng
    assert rep.status == "fail" and "trong_khung" in {c["name"] for c in rep.checks if not c["ok"]}
    rep = draw_spec.run(str(TS), str(out), params={"L": 200, "k": 2})    # 1:2: vừa khung
    assert rep.status == "pass", rep.summary()
    doc = ezdxf.readfile(out)
    refs = [r for r in doc.modelspace().query("INSERT") if r.dxf.name == "LO_BAT"]
    assert len(refs) == 4 and max(r.dxf.insert.x for r in refs) == 185.0
    assert {e.dxftype() for e in doc.blocks.get("LO_BAT")} == {"CIRCLE", "LINE"}


def test_block_validation():
    d = json.loads(TS.read_text(encoding="utf-8"))
    d["blocks"]["LO_BAT"]["entities"].append({"type": "circle", "center": [0, 0]})
    rep = specmod.validate(specmod.normalize(d))
    assert any(c["name"].startswith("block:LO_BAT:truong") for c in rep.checks if not c["ok"])


def test_solid3d_validation_and_dxf_skip(tmp_path):
    sp = specmod.load(T3)
    assert specmod.validate(sp).status == "pass"
    assert sp["entities"][0]["the_tich_mong_doi"] == pytest.approx(160 * 100 * 8 - 4 * 3.14159265 * 5.5 ** 2 * 8
                                                                   - 3.14159265 * 15 ** 2 * 8, rel=1e-6)
    rep = draw_spec.run(str(T3), str(tmp_path / "s.dxf"))
    assert rep.status == "pass_with_warnings" and rep.metrics["bo_qua"]["solid3d"] == 7
    bad = {"schema": "stv.dwg/1.0", "metadata": {"units": "mm"},
           "entities": [{"id": "x", "type": "solid3d", "op": "xoay", "bien_dang": {"points": [[0, 0], [1, 0], [1, 1]]}}]}
    assert specmod.validate(specmod.normalize(bad)).status == "fail"


def _balanced(code):
    depth, i, n = 0, 0, len(code)
    while i < n:
        ch = code[i]
        if ch == ";":
            i = code.find("\n", i)
            if i < 0:
                break
        elif ch == '"':
            i += 1
            while code[i] != '"':
                i += 2 if code[i] == "\\" else 1
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            assert depth >= 0
        i += 1
    return depth == 0


@pytest.mark.parametrize("name", ["tam_de_tham_so", "tam_de_3d", "mau_ban_ve_lap", "tam_de_td01", "mau_co_khung"])
def test_lisp_generation(tmp_path, name):
    out = tmp_path / f"{name}.lsp"
    rep, p = spec_to_lisp.build(str(ROOT / "samples" / f"{name}.json"), out)
    assert rep.status in ("pass", "pass_with_warnings"), rep.summary()
    code = out.read_text(encoding="utf-8")
    assert _balanced(code) and "(defun C:STV_VE" in code and "(defun stv:setup" in code
    assert all(ord(c) < 127 for c in code.split("(vl-load-com)", 1)[1])      # mã sau phần chú thích chỉ có ASCII
    if name == "tam_de_tham_so":
        assert "(setq p:_l 160.0)" in code and "(setq p:_d 30.0)" in code and "(- p:_l p:a)" in code
        # tỷ lệ 1:k là tham số: khung, DIMSCALE và chữ có {tham số} đổi theo khi sửa .lsp
        assert '"STV_KHUNG_A4" p:k p:k' in code and '(setvar "DIMSCALE" (* 1.0 p:k))' in code
        assert '(strcat "1:" (stv:fmt p:k))' in code and "(stv:fmt p:s)" in code
        assert "'InsertBlock" in code and '(stv:block-LO_BAT doc)' in code
    if name == "tam_de_3d":
        assert "'AddExtrudedSolid" in code and "'AddRevolvedSolid" in code and "(vla-boolean" in code
    if name == "mau_co_khung":
        assert '"STV_KHUNG_TEN"' in code and "ATTDEF" in code and ":vlax-true 0 34" in code   # Arial nghiêng


def test_lisp_string_escape():
    assert lisp.s_('Tấm "đế"\\P') == '"T\\\\U+1EA5m \\"\\\\U+0111\\\\U+1EBF\\"\\\\P"'


def test_lisp_param_override(tmp_path):
    rep, p = spec_to_lisp.build(str(TS), tmp_path / "x.lsp", {"L": 250})
    assert "(setq p:_l 250.0)" in p.read_text(encoding="utf-8")
