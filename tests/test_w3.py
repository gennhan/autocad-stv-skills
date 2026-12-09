# -*- coding: utf-8 -*-
"""Test offline W3 (rà soát – sửa DWG theo TCVN) trên bản vẽ lỗi tổng hợp samples/tao_dxf_can_sua.py."""
import importlib.util
import json

import ezdxf
import pytest

from conftest import ROOT
import tcvn_audit as audit_cli
import tcvn_fix as fix_cli
from lib import tcvn_audit, tcvn_fix


@pytest.fixture()
def dirty(tmp_path):
    sp = importlib.util.spec_from_file_location("tao_dxf_can_sua", ROOT / "samples" / "tao_dxf_can_sua.py")
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    return mod.make(tmp_path / "ban.dxf")


def _failed(rep):
    return {c["name"] for c in rep.checks if not c["ok"]}


def test_audit_finds_planted_errors(dirty):
    rep, f = tcvn_audit.audit(ezdxf.readfile(dirty))
    want = {"don_vi", "layer_tcvn", "doi_tuong_bylayer", "chu_font", "chu_tcvn3", "chu_rong", "chu_co_nho",
            "kt_dau_phay", "kt_mui_ten", "net_dai_0", "net_trung", "kt_ghi_de"}
    assert want <= _failed(rep)
    assert {k: v["layer"] for k, v in f["layer_map"].items()} == {"LD": "Net dam", "LM": "Net manh",
                                                                   "KTHUOC": "Kich thuoc", "Hidden": "Net khuat"}
    assert "CHU" not in f["layer_map"]                         # trùng layer TCVN 'Chu' (không phân biệt hoa thường)
    m = rep.metrics
    assert m["kho"] == "A4" and m["khung"][0]["le"] == {"trai": 20.0, "phai": 5.0, "duoi": 5.0, "tren": 5.0}
    assert m["c10"]["A1"]["ket_qua"] == "dat" and m["c10"]["D7"]["ket_qua"] == "khong_dat"
    assert len(f["empty_text"]) == len(f["zero_len"]) == len(f["dup_line"]) == len(f["tcvn3_text"]) == 1


def test_suggest_layer_rules():
    from collections import Counter
    assert tcvn_audit.suggest_layer("DIM_01", Counter(), "Continuous", 25)[0] == "Kich thuoc"
    assert tcvn_audit.suggest_layer("X1", Counter({"HATCH": 9}), "Continuous", 18)[0] == "Mat cat"
    assert tcvn_audit.suggest_layer("X2", Counter({"LINE": 3}), "ACAD_ISO04W100", 18)[0] == "Duong tam"
    tgt, why, guess = tcvn_audit.suggest_layer("X3", Counter({"LINE": 3}), "Continuous", 50)
    assert (tgt, guess) == ("Net dam", True)


def test_fix_clears_fixable_issues(dirty, tmp_path):
    doc = ezdxf.readfile(dirty)
    rep, f = tcvn_audit.audit(doc)
    log = tcvn_fix.fix(doc, f, rep.metrics)
    out = tmp_path / "da_sua.dxf"
    doc.saveas(out)
    doc2 = ezdxf.readfile(out)
    assert not doc2.audit().has_errors
    after, _ = tcvn_audit.audit(doc2)
    left = _failed(after)
    assert not left & {"don_vi", "layer_tcvn", "layer_thuoc_tinh", "doi_tuong_bylayer", "chu_font", "chu_tcvn3",
                       "chu_rong", "kt_dau_phay", "kt_mui_ten", "net_dai_0", "net_trung"}
    assert left <= {"chu_co_nho", "kt_ghi_de", "c10:A6", "c10:C6", "don_dep"}   # cần người quyết định / thông tin
    texts = [t.dxf.text for t in doc2.modelspace().query("TEXT")]
    assert "Bản vẽ chi tiết – thân" in texts
    assert {e.dxf.layer for e in doc2.modelspace()} <= {"Net dam", "Net manh", "Net khuat", "Kich thuoc", "Chu",
                                                       "Defpoints"}
    assert "LD" not in doc2.layers and "TopLayer" not in doc2.layers
    assert log["thay_doi"]["don_dep:net_trung"] == 1


def test_guessed_mapping_needs_flag():
    from collections import Counter
    import ezdxf as ez
    doc = ez.new("R2018")
    doc.layers.add("XYZ", lineweight=50)
    doc.modelspace().add_line((0, 0), (100, 0), dxfattribs={"layer": "XYZ"})
    rep, f = tcvn_audit.audit(doc)
    assert f["layer_map"]["XYZ"]["suy_doan"]
    log = tcvn_fix.fix(doc, f, rep.metrics, steps=("layer",))
    assert doc.modelspace()[0].dxf.layer == "XYZ"                      # suy đoán: không tự áp
    assert log["ghi_chu"][0]["giu_layer_suy_doan"] == ["XYZ"]
    tcvn_fix.fix(doc, f, rep.metrics, steps=("layer",), apply_guesses=True)
    assert doc.modelspace()[0].dxf.layer == "Net dam"


def test_mapping_override_keeps_layer(dirty, tmp_path):
    doc = ezdxf.readfile(dirty)
    rep, f = tcvn_audit.audit(doc)
    tcvn_fix.fix(doc, f, rep.metrics, mapping={"Hidden": None, "LM": "Duong tam"})
    layers = {e.dxf.layer for e in doc.modelspace().query("LINE")}
    assert "Hidden" in layers and "Duong tam" in layers


def test_decode_mtext_keeps_codes():
    out = tcvn_fix._decode_mtext(r"{\fVnTime|b0;B¶n vÏ}\PTh©n", ".VnTime")
    assert out == r"{\fVnTime|b0;Bản vẽ}\PThân"


def test_cli_fix_report(dirty, tmp_path):
    rep = fix_cli.run(dirty, tmp_path / "ra.dxf", report_path=tmp_path / "ra.sua.json")
    assert rep.status != "fail", rep.summary()
    m = rep.metrics
    assert m["sau"]["so_muc_khong_dat"] < m["truoc"]["so_muc_khong_dat"]
    assert "chu_tcvn3" in m["da_het_loi"]
    assert (tmp_path / "ra.sua.md").is_file()
    with pytest.raises(SystemExit):
        fix_cli.run(dirty, dirty)                               # không ghi đè nguồn


def test_cli_audit_markdown(dirty, tmp_path):
    rep, f, _ = audit_cli.run(dirty, tmp_path / "r.json", tmp_path / "r.md")
    md = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "C10 – mục tự kiểm" in md and "| LD |" in md
    assert json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["status"] == rep.status
