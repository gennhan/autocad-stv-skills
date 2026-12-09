# -*- coding: utf-8 -*-
"""Test offline khung bản vẽ / khung tên mẫu cơ quan (lib/khung.py, tao_khung.classify, draw_spec, W1 --khung mau)."""
import importlib.util

import ezdxf
import pytest

from conftest import ROOT
import draw_spec
import pdf_to_dwg
import tao_khung
from lib import khung, tcvn_setup


def _doc():
    doc = ezdxf.new("R2018", setup=False)
    tcvn_setup.setup_dxf(doc, "0.5")
    return doc


def test_title_specs_from_template():
    w, h, lines, labels, attrs, _ = khung.title_spec("TK")
    assert (w, h) == (185.0, 55.0) and len(lines) >= 25
    assert {"S.đ", "Chữ ký", "Ngày"} <= {khung.plain(t["chu"]) for t in labels}
    assert khung.title_spec("BK")[:2] == (185.0, pytest.approx(40.0, abs=0.05))
    for k in ("A0", "A1", "A2", "A3", "A4"):
        src = khung.data()["nguon"]["file"][k]["khung"]
        W, H, le = khung.paper(k)
        assert abs(src["cao"] - H) < 0.5 and src["le"] == {"trai": 20.0, "phai": 5.0, "duoi": 5.0, "tren": 5.0}


def test_plain_mtext():
    assert khung.plain(r"\pxqc;{\W0.75;\T0.9;HỌC VIỆN}") == "HỌC VIỆN"
    assert khung.plain(r"{\W0.75;2026}") == "2026"


def test_insert_dxf_blocks_and_attributes():
    doc = _doc()
    info = khung.insert_dxf(doc.modelspace(), "A3", scale=2, values={"TEN": "TẤM", "TY_LE": "1:2"})
    assert info["giay"] == [0.0, 0.0, 840.0, 594.0]
    assert info["khung"] == [40.0, 10.0, 830.0, 584.0]
    refs = {r.dxf.name: r for r in doc.modelspace().query("INSERT")}
    assert set(refs) == {"STV_KHUNG_A3", "STV_KHUNG_TEN"}
    assert refs["STV_KHUNG_A3"].dxf.xscale == 2 and tuple(refs["STV_KHUNG_A3"].dxf.insert)[:2] == (840.0, 0.0)
    att = {a.dxf.tag: a.dxf.text for a in refs["STV_KHUNG_TEN"].attribs}
    assert att["TEN"] == "TẤM" and att["TY_LE"] == "1:2" and att["CO_QUAN"]
    assert len(att) == len(khung.title_spec("TK")[4])
    assert not doc.audit().has_errors


def test_no_defaults_for_source_documents():
    vals = khung.insert_values("TK", {"TEN": "X"}, use_defaults=False)
    assert vals["TEN"] == "X"
    assert all(vals[t] == "" for t in vals if t.startswith(("HO_TEN", "NGAY", "CHUC_DANH")) or t == "CO_QUAN")


def test_signers_keep_source_rows():
    title = {"chu_ky": {"Thiết kế": "A", "Người vẽ": "B"},
             "chu_ky_hang": [{"chuc_danh": "Thiết kế", "ho_ten": "A", "dy": 27.2},
                             {"chuc_danh": "Người vẽ", "ho_ten": "B", "dy": 22.5}]}
    v = khung.values_from_title(title, "TK")
    assert (v["CHUC_DANH_1"], v["HO_TEN_1"], v["CHUC_DANH_2"], v["HO_TEN_2"]) == ("Thiết kế", "A", "Người vẽ", "B")
    # không có cao độ → khớp theo nhãn mẫu ('KTTC' ~ 'K.T.T.C', 'Người vẽ' ~ 'Vẽ')
    v = khung.values_from_title({"chu_ky": {"KTTC": "C", "Người vẽ": "D"}}, "TK")
    assert v["HO_TEN_5"] == "C" and v["HO_TEN_6"] == "D"


def test_long_values_shrink_to_cell():
    wf = khung.fit_widths("TK", {"TEN": "TRỤC ĐỠ KHUNG QUAY TẦM RẤT DÀI", "TY_LE": "1:2"})
    assert wf["TEN"] < 1.0 and wf["TY_LE"] == 1.0


def test_classify_template_texts():
    attrs = [{"tag": "TEN", "o": [65, 15, 125, 45]}]
    src = {"chu": [{"chu": "TẤM", "tam": [90, 30]}, {"chu": "Ngày", "tam": [57, 33]}]}
    labels, dflt = tao_khung.classify(src, attrs)
    assert dflt == {"TEN": "TẤM"} and [t["chu"] for t in labels] == ["Ngày"]


def test_draw_spec_with_frame(tmp_path):
    out = tmp_path / "k.dxf"
    rep = draw_spec.run(str(ROOT / "samples" / "mau_co_khung.json"), str(out))
    assert rep.status == "pass", rep.summary()
    assert rep.metrics["khung"]["kho"] == "A4" and rep.metrics["khung"]["thuoc_tinh"]["HO_TEN_3"] == "Nguyễn Văn A"
    names = [r.dxf.name for r in ezdxf.readfile(out).modelspace().query("INSERT")]
    assert names == ["STV_KHUNG_A4", "STV_KHUNG_TEN"]


def test_w1_replaces_pdf_frame(tmp_path):
    sp = importlib.util.spec_from_file_location("tao_pdf_mau", ROOT / "samples" / "tao_pdf_mau.py")
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    pdf = mod.make(tmp_path / "mau.pdf")
    rep = pdf_to_dwg.run(pdf, 1, tmp_path / "m.dxf", overlay=False, khung_mau=True)
    assert rep.status == "pass", rep.summary()
    kh = rep.metrics["khung_mau"]
    assert kh["kho"] == "A4" and kh["mau"] == "TK" and kh["thuoc_tinh"]["KY_HIEU"] == "STV-MAU.01.00.01"
    assert rep.metrics["chong_hinh"]["do_phu_pdf_sang_dxf"]["ty_le_trong_tol"] == 1.0
    doc = ezdxf.readfile(tmp_path / "m.dxf")
    assert not [e for e in doc.modelspace() if e.dxf.layer == "Khung ten" and e.dxftype() == "LINE"]
