# -*- coding: utf-8 -*-
"""Test offline Lô H (v1.1.3): ý tưởng từ skill gốc và mở rộng ý tưởng có sẵn – nguồn không đổi tự động, ghi đổi
profile, W3 kiểm hình trong khung với mọi loại khung, kiểm môi trường, duyệt theo confidence/evidence."""
import json
import os
import time

import ezdxf

from lib import report as rp, spec as specmod, tcvn_audit


def test_report_detects_modified_input(tmp_path):
    src = tmp_path / "nguon.dxf"
    src.write_text("0\nEOF\n", encoding="utf-8")
    rep = rp.Report("thu", inputs=[src])
    rep.write(tmp_path / "r1.json")
    assert rep.status == "pass" and any(c["name"] == "nguon_khong_doi" and c["ok"] for c in rep.checks)
    rep2 = rp.Report("thu", inputs=[src])
    src.write_text("0\nSECTION\n0\nEOF\n", encoding="utf-8")            # công cụ lỡ ghi vào nguồn
    d = json.loads(rep2.write(tmp_path / "r2.json").read_text(encoding="utf-8"))
    assert d["status"] == "fail" and any("nguon_khong_doi" in e for e in d["errors"])
    rep2.write(tmp_path / "r3.json")                                   # kiểm một lần, không lặp mục
    assert sum(c["name"] == "nguon_khong_doi" for c in rep2.checks) == 1


def test_manifest_records_profile_change(tmp_path):
    r_hy = rp.Report("thu", "hybrid")
    first = rp.manifest(tmp_path / "ban_ve.manifest.json", [r_hy])
    assert first["status"] == "pass" and "doi_profile" not in first
    time.sleep(0.05)
    r_vt = rp.Report("thu", "visual-trace")
    low = rp.manifest(tmp_path / "ban_ve_20261210_101500.manifest.json", [r_vt])   # tên mới vì không ghi đè
    assert low["doi_profile"]["ha_profile"] and low["doi_profile"]["truoc"] == "hybrid"
    assert low["status"] == "pass_with_warnings" and "doi_profile" in low["warnings"][0]
    time.sleep(0.05)
    up = rp.manifest(tmp_path / "ban_ve.manifest.json", [rp.Report("thu", "strict-dimensioned")])
    assert up["doi_profile"]["truoc"] == "visual-trace" and not up["doi_profile"]["ha_profile"]
    assert up["status"] == "pass"
    other = rp.manifest(tmp_path / "khac.manifest.json", [r_vt])          # đích khác: không so
    assert "doi_profile" not in other


def _a4_doc(frame="polyline"):
    doc = ezdxf.new("R2018")
    msp = doc.modelspace()
    if frame == "polyline":
        msp.add_lwpolyline([(0, 0), (210, 0), (210, 297), (0, 297)], close=True)
        msp.add_lwpolyline([(20, 5), (205, 5), (205, 292), (20, 292)], close=True)
    else:                                                               # 4 LINE rời
        for a, b in (((0, 0), (210, 0)), ((210, 0), (210, 297)), ((210, 297), (0, 297)), ((0, 297), (0, 0))):
            msp.add_line(a, b)
    msp.add_circle((100, 150), 30)
    return doc


def test_w3_frame_fit_any_frame():
    for kind in ("polyline", "line"):
        doc = _a4_doc(kind)
        rep, _ = tcvn_audit.audit(doc)
        c = next(c for c in rep.checks if c["name"] == "trong_khung")
        assert c["ok"] and c["level"] == "canh_bao", (kind, c)             # nét khung không bị tính là "ngoài"
        doc.modelspace().add_line((5, 100), (15, 100))                   # nằm ở lề đóng, ngoài khung trong
        doc.modelspace().add_text("ghi chú", dxfattribs={"insert": (230, 50), "height": 3.5})
        rep, _ = tcvn_audit.audit(doc)
        c = next(c for c in rep.checks if c["name"] == "trong_khung")
        assert not c["ok"] and c["detail"].startswith("2 đối tượng"), (kind, c["detail"])
        assert len(rep.metrics["ngoai_khung"]) == 2
    assert tcvn_audit.frame_fit(_a4_doc()) is None                       # mặc định chỉ xét khung STV


def test_kiem_moi_truong_runs(tmp_path):
    import kiem_moi_truong
    rep = kiem_moi_truong.run(tmp_path / "mt.json")
    names = {c["name"]: c for c in rep.checks}
    assert names["python"]["ok"] and names["goi:ezdxf"]["ok"] and names["standards"]["ok"]
    assert rep.status in ("pass", "pass_with_warnings") and rep.metrics["goi"]["ezdxf"]
    assert (tmp_path / "mt.json").is_file()


def _review_spec(tmp_path):
    sp = {"schema": "stv.dwg/1.0", "metadata": {"title": "thu", "units": "mm", "profile": "hybrid"},
          "entities": [
              {"id": "L1", "type": "line", "start": [0, 0], "end": [100, 0], "evidence_level": "known"},
              {"id": "L2", "type": "line", "start": [0, 0], "end": [0, 50], "evidence_level": "scaled",
               "confidence": 0.4, "color": 3},
              {"id": "C1", "type": "circle", "center": [50, 25], "radius": 10, "evidence_level": "inferred"}]}
    p = tmp_path / "spec.json"
    p.write_text(json.dumps(sp), encoding="utf-8")
    return p


def test_review_list_and_mark_layer(tmp_path):
    import draw_spec
    p = _review_spec(tmp_path)
    rep = specmod.validate(specmod.load(str(p)), spec_path=str(p))
    names = {c["name"]: c for c in rep.checks if not c["ok"]}
    assert names["tin_cay_thap"]["level"] == "canh_bao" and "L2" in names["tin_cay_thap"]["detail"]
    assert names["can_xem_suy_doan"]["level"] == "thong_tin"
    assert rep.metrics["can_xem"] == {"tin_cay_thap": ["L2"], "suy_doan": ["C1"]}
    out = tmp_path / "ra.dxf"
    r = draw_spec.run(str(p), str(out), mark_review=True)
    assert r.status == "pass_with_warnings"
    doc = ezdxf.readfile(out)
    marked = [e for e in doc.modelspace() if e.dxf.layer == specmod.MARK_LAYER]
    assert sorted(e.dxftype() for e in marked) == ["CIRCLE", "LINE"]
    assert all(e.dxf.get("color", 256) == 256 for e in marked)            # màu theo layer (đỏ)
    assert doc.layers.get(specmod.MARK_LAYER).dxf.plot == 0
    plain = tmp_path / "thuong.dxf"
    draw_spec.run(str(p), str(plain))
    assert not [e for e in ezdxf.readfile(plain).modelspace() if e.dxf.layer == specmod.MARK_LAYER]
    os.remove(plain)


def test_validate_keeps_v2_conversion_metrics():
    from conftest import ROOT
    d = json.loads((ROOT / "evals" / "spec-v2-tuong-thich" / "files" / "spec_cu.json").read_text(encoding="utf-8"))
    rep = specmod.validate(specmod.normalize(d))
    assert rep.metrics["chuyen_doi_v2"] and rep.metrics["so_entity"] > 0      # trước đây bị gán đè mất
