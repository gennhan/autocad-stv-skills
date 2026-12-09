# -*- coding: utf-8 -*-
"""Test offline W5 (DWG nguồn): hồ sơ bản vẽ, đối chứng, trích spec và khứ hồi trên DXF tổng hợp."""
import json

import ezdxf
import pytest

from conftest import ROOT
import draw_spec
import dwg_to_spec as to_spec_cli
from lib import dwg_compare, dwg_profile, dwg_spec, ky_hieu, spec as specmod


def _draw(tmp_path, name):
    out = tmp_path / f"{name}.dxf"
    rep = draw_spec.run(str(ROOT / "samples" / f"{name}.json"), str(out))
    assert rep.status in ("pass", "pass_with_warnings")
    return out


def _prof(path):
    return dwg_profile.profile(ezdxf.readfile(path), path)


def _failed(rep):
    return {c["name"] for c in rep.checks if not c["ok"]}


def test_profile_counts_and_class(tmp_path):
    pr = _prof(_draw(tmp_path, "mau_co_khung"))
    m = pr["khong_gian"]["Model"]
    assert m["tong"] == 20 and m["theo_loai"]["DIMENSION:linear"] == 3 and m["theo_loai"]["DIMENSION:aligned"] == 1
    assert len(pr["kich_thuoc"]) == 6 and pr["phan_loai"] == "chi_tiet"
    assert pr["khung"][0]["kho"] == "A4" and pr["khung_ten"][0]["KY_HIEU"] == "STV-MAU.01.00.01"
    assert {b["ten"] for b in pr["block"] if b["so_lan_chen"]} >= {"STV_KHUNG_A4", "STV_KHUNG_TEN"}
    md = dwg_profile.markdown(pr)
    for head in ("## 1. Định danh", "## 5. Layer", "## 9. Kích thước", "## 10. Tiêu chí nghiệm thu", "## 11. Rủi ro"):
        assert head in md
    assert _prof(_draw(tmp_path, "mau_ban_ve_lap"))["phan_loai"] == "ban_ve_lap"


def test_profile_risks(tmp_path):
    doc = ezdxf.new("R2018")
    doc.styles.add("VN", font=".VnTime.shx")
    msp = doc.modelspace()
    msp.add_text("Tê sè", dxfattribs={"style": "VN"})
    d = msp.add_linear_dim(base=(0, 5), p1=(0, 0), p2=(10, 0), text="12")
    d.render()
    pr = dwg_profile.profile(doc)
    joined = " ".join(pr["rui_ro"])
    assert "SHX" in joined and "TCVN3" in joined and "ghi đè" in joined


def test_compare_identical_and_missing_dim(tmp_path):
    p = _draw(tmp_path, "mau_toi_thieu")
    a = _prof(p)
    assert dwg_compare.compare(a, _prof(p)).status == "pass"
    doc = ezdxf.readfile(p)
    doc.modelspace().delete_entity(next(iter(doc.modelspace().query("DIMENSION"))))
    q = tmp_path / "thieu.dxf"
    doc.saveas(q)
    rep = dwg_compare.compare(a, _prof(q))
    assert rep.status == "fail" and "so_kich_thuoc" in _failed(rep)


def test_compare_modes(tmp_path):
    p = _draw(tmp_path, "mau_toi_thieu")
    doc = ezdxf.readfile(p)
    doc.layers.add("KHAC")
    for e in doc.modelspace().query("TEXT"):
        e.dxf.layer = "KHAC"
    q = tmp_path / "doi_layer.dxf"
    doc.saveas(q)
    a, b = _prof(p), _prof(q)
    assert dwg_compare.compare(a, b, "chep").status == "needs_review"
    assert dwg_compare.compare(a, b, "dung_lai").status == "pass"


@pytest.mark.parametrize("name", ["mau_toi_thieu", "mau_co_khung", "mau_ban_ve_lap", "tam_de_td01"])
def test_round_trip(tmp_path, name):
    src = _draw(tmp_path, name)
    rep = to_spec_cli.run(str(src), str(tmp_path / "rt.json"), rebuild=str(tmp_path / "rt.dxf"))
    assert rep.status == "pass", rep.summary()
    km = rep.metrics["khu_hoi"]["khong_gian"]["Model"]
    assert km["nguon"] == km["dich"] and not km["lech"]


def test_extract_frame_and_symbols(tmp_path):
    spec, stats = dwg_spec.extract(ezdxf.readfile(_draw(tmp_path, "mau_ban_ve_lap")))
    meta = spec["metadata"]
    assert meta["khung"]["kho"] == "A3" and meta["khung"]["mac_dinh"] is False
    types = stats["theo_loai"]
    assert types["roughness"] == 2 and types["gdt"] == 1 and types["mleader"] == 3
    g = next(e for e in spec["entities"] if e["type"] == "gdt")
    assert g["frames"][0]["dac_trung"] == "song_song" and len(g["leader"]) == 3
    assert specmod.validate(specmod.normalize(spec)).status in ("pass", "pass_with_warnings")


def test_extract_reports_unmapped(tmp_path):
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0, 0.5), (10, 0, 0), (10, 10, 0)], format="xyb")
    blk = doc.blocks.new("CUM")
    blk.add_circle((0, 0), 2)
    blk.add_line((0, 0), (5, 0))
    msp.add_blockref("CUM", (20, 0))
    msp.add_point((1, 1))
    doc.layouts.get("Layout1").add_line((0, 0), (1, 1))
    spec, stats = dwg_spec.extract(doc)                                    # mặc định: giữ block
    t = stats["theo_loai"]
    assert t == {"arc": 1, "line": 1, "insert": 1}                         # bulge → arc + line
    assert [e["type"] for e in spec["blocks"]["CUM"]["entities"]] == ["circle", "line"]
    assert {r["loai"] for r in stats["can_duyet"]} == {"POINT", "LAYOUT"}
    spec, stats = dwg_spec.extract(doc, explode=True)
    t = stats["theo_loai"]
    assert t["arc"] == 1 and t["line"] == 2 and t["circle"] == 1
    assert any("phân rã" in k for k in stats["ghi_chu"])
    c = next(e for e in spec["entities"] if e["type"] == "circle")
    assert c["center"] == [20.0, 0.0] and "block:CUM" in c["source_refs"]


def test_block_round_trip(tmp_path):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("BU_LONG", base_point=(1, 1))
    blk.add_circle((1, 1), 3)
    blk.add_attdef("SO", (5, 1), dxfattribs={"height": 2.5}).dxf.text = "?"
    msp = doc.modelspace()
    for i in range(3):
        msp.add_blockref("BU_LONG", (20 * i, 0), dxfattribs={"rotation": 30 * i}).add_auto_attribs({"SO": str(i + 1)})
    src = tmp_path / "bl.dxf"
    doc.saveas(src)
    rep = to_spec_cli.run(str(src), str(tmp_path / "bl.json"), rebuild=str(tmp_path / "bl2.dxf"))
    assert rep.status == "pass", rep.summary()
    d2 = ezdxf.readfile(tmp_path / "bl2.dxf")
    refs = list(d2.modelspace().query("INSERT"))
    assert len(refs) == 3 and sorted(r.get_attrib_text("SO") for r in refs) == ["1", "2", "3"]
    assert tuple(d2.blocks.get("BU_LONG").block.dxf.base_point)[:2] == (1, 1)


def test_gdt_parse_inverse():
    fr = [{"dac_trung": "vi_tri", "duong_kinh": True, "dung_sai": "0,1", "bo_tro": "M", "chuan": ["A", "B"]}]
    assert ky_hieu.parse_gdt(ky_hieu.gdt_content(fr)) == fr
    assert ky_hieu.parse_gdt("không phải dung sai") is None


def test_spec_json_written(tmp_path):
    src = _draw(tmp_path, "tam_de_td01")
    out = tmp_path / "td.json"
    to_spec_cli.run(str(src), str(out))
    spec = json.loads(out.read_text(encoding="utf-8"))
    dims = [e for e in spec["entities"] if e["type"].endswith("_dimension")]
    assert len(dims) == 7 and any(e.get("text") == "4 lỗ Ø11" for e in dims)
