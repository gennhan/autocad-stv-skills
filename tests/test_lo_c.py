# -*- coding: utf-8 -*-
"""Test offline Lô C: cửa kiểm ảnh theo profile, W2 tự do, W1 thô, spec v2 (leader, table, layer tiếng Anh),
cờ draw_spec (chỉ hình học, bỏ loại, paper space, template .dxf, font, không ghi đè)."""
import json

import cv2
import ezdxf
import numpy as np
import pymupdf
import pytest

from conftest import ROOT
import draw_spec
import image_to_dwg
import kiem_anh
import pdf_to_dwg
from lib import spec as specmod


def _dark_screenshot(path):
    img = np.full((520, 820), 30, np.uint8)
    cv2.rectangle(img, (80, 80), (620, 400), 230, 2)
    cv2.circle(img, (350, 240), 70, 230, 2)
    cv2.line(img, (80, 460), (620, 480), 210, 1)
    cv2.imencode(".png", img)[1].tofile(str(path))
    return path


def test_gate_blocks_strict_without_units(tmp_path):
    src = _dark_screenshot(tmp_path / "a.png")
    r = kiem_anh.run(str(src), "strict-dimensioned", min_edge=300)
    assert r.status == "blocked" and {"don_vi_vat_ly", "moc_hieu_chuan"} <= {c["name"] for c in r.checks if not c["ok"]}
    neo = tmp_path / "neo.json"
    neo.write_text(json.dumps({"calibration": [{"id": "w", "value": 100}]}), encoding="utf-8")
    r = kiem_anh.run(str(src), "strict-dimensioned", "mm", str(neo), 300)
    assert r.status == "blocked" and "moc_do_duoc" in {c["name"] for c in r.checks if not c["ok"]}  # không có điểm ảnh
    good = {"calibration": [{"id": "a", "source_points": [[0, 0], [200, 0]], "cad_points": [[0, 0], [100, 0]]},
                            {"id": "b", "source_points": [[0, 0], [0, 101]], "cad_points": [[0, 0], [0, 50]]}]}
    neo.write_text(json.dumps(good), encoding="utf-8")
    r = kiem_anh.run(str(src), "strict-dimensioned", "mm", str(neo), 300)
    assert r.status != "blocked" and r.metrics["preflight"]["kiem_moc"]["px_tren_don_vi"] == pytest.approx(2.01)
    good["calibration"][1]["cad_points"] = [[0, 0], [0, 40]]          # mốc thứ hai đọc sai số ghi
    neo.write_text(json.dumps(good), encoding="utf-8")
    r = kiem_anh.run(str(src), "strict-dimensioned", "mm", str(neo), 300)
    assert r.status == "blocked" and "moc_nhat_quan" in {c["name"] for c in r.checks if not c["ok"]}
    rep = image_to_dwg.run(str(src), str(tmp_path / "x.dxf"), profile="strict-dimensioned", min_edge=300)
    assert rep.status == "blocked" and not (tmp_path / "x.dxf").exists()


def test_free_mode_dark_screenshot(tmp_path):
    src = _dark_screenshot(tmp_path / "man_hinh.png")
    out = tmp_path / "mh.dxf"
    rep = image_to_dwg.run_tu_do(str(src), str(out), mm_px=0.5, circles=True, min_edge=300)
    assert rep.status in ("pass", "pass_with_warnings"), rep.summary()
    assert rep.metrics["cuc_tinh"] == "sang" and rep.metrics["vector_hoa"]["duong_tron"] == 1
    spec = json.loads((tmp_path / "mh.spec.json").read_text(encoding="utf-8"))
    assert spec["metadata"]["units"] == "mm" and spec["metadata"]["profile"] == "visual-trace"
    c = next(e for e in spec["entities"] if e["type"] == "circle")
    assert abs(c["radius"] - 35) < 1.5                     # 70 px × 0,5 mm/px
    assert rep.metrics["chong_hinh"]["do_phu_nguon"]["5px"] >= 0.9
    doc = ezdxf.readfile(out)
    assert len(doc.modelspace().query("LINE")) >= 5


def test_free_mode_unitless(tmp_path):
    src = _dark_screenshot(tmp_path / "m.png")
    rep = image_to_dwg.run_tu_do(str(src), str(tmp_path / "u.dxf"), min_edge=300)
    assert json.loads((tmp_path / "u.spec.json").read_text(encoding="utf-8"))["metadata"]["units"] == "unitless"
    assert "ty_le" in {c["name"] for c in rep.checks if not c["ok"]}


def _diagram_pdf(path, rotate=0):
    doc = pymupdf.open()
    pg = doc.new_page(width=842, height=595)
    pg.draw_rect(pymupdf.Rect(100, 100, 300, 200), color=(0, 0, 0), width=1.5)
    pg.insert_text((120, 160), "Khoi A", fontsize=14)
    pg.draw_line((300, 150), (450, 150), color=(0, 0, 0), width=0.6)
    pg.draw_circle((550, 350), 50, color=(0, 0, 0), width=0.6)
    pg.draw_rect(pymupdf.Rect(650, 400, 720, 470), color=None, fill=(0, 0, 0))
    if rotate:
        pg.set_rotation(rotate)
    doc.save(path)
    return path


def test_raw_pdf_mode(tmp_path):
    for rot in (0, 90):
        pdf = _diagram_pdf(tmp_path / f"s{rot}.pdf", rot)
        out = tmp_path / f"s{rot}.dxf"
        rep = pdf_to_dwg.run_tho(str(pdf), 1, str(out), fills=True)
        assert rep.status == "pass", rep.summary()
        spec = json.loads((tmp_path / f"s{rot}.spec.json").read_text(encoding="utf-8"))
        types = {e["type"] for e in spec["entities"]}
        assert {"polyline", "line", "circle", "hatch", "text"} <= types
        assert any(e["type"] == "text" and e["text"] == "Khoi A" for e in spec["entities"])
        W, H = spec["source"]["giay_mm"]
        assert (W > H) == (rot == 0)                       # trang xoay: khổ theo hướng xem
        c = next(e for e in spec["entities"] if e["type"] == "circle")
        assert abs(c["radius"] - 50 * 25.4 / 72) < 0.05
        assert rep.metrics["chong_hinh"]["cad_den_nguon"]["p95_mm"] <= 0.5


V2 = {"schema_version": "2.0",
      "metadata": {"title": "v2", "units": "mm", "profile": "hybrid", "text_style": "CN_TEXT"},
      "views": [{"id": "front"}],
      "layers": [{"name": "OBJECT", "color": 7}, {"name": "WINDOW", "color": 4, "linetype": "DASHDOT"}],
      "entities": [
          {"id": "o", "type": "rectangle", "layer": "OBJECT", "p1": [0, 0], "p2": [100, 50], "view_id": "front"},
          {"id": "w", "type": "line", "layer": "WINDOW", "start": [10, 10], "end": [40, 10], "linetype": "DASHDOT"},
          {"id": "ld", "type": "leader", "layer": "TEXT", "points": [[50, 25], [70, 60]], "text": "Ghi chú"},
          {"id": "t", "type": "table", "layer": "TABLE", "origin": [120, 0], "col_widths": [20, 30],
           "row_heights": [8, 8], "cells": [["A", "B"], ["1", "2"]]}],
      "validation": {"required_layers": ["OBJECT"], "required_view_ids": ["front"]}}


def test_spec_v2_compat(tmp_path):
    p = tmp_path / "v2.json"
    p.write_text(json.dumps(V2, ensure_ascii=False), encoding="utf-8")
    sp = specmod.load(p)
    assert sp["schema"] == "stv.dwg/1.0" and sp["validation"]["required_layers"] == ["Net dam"]
    ld = next(e for e in sp["entities"] if e["id"] == "ld")
    assert ld["type"] == "mleader" and ld["layer"] == "Chu"
    assert "linetype" not in next(e for e in sp["entities"] if e["id"] == "w")
    assert {l["name"] for l in sp["layers"]} == {"WINDOW"}
    rep = draw_spec.run(str(p), str(tmp_path / "v2.dxf"))
    assert rep.status in ("pass", "pass_with_warnings"), rep.summary()
    msp = ezdxf.readfile(tmp_path / "v2.dxf").modelspace()
    assert len(msp.query("MULTILEADER")) == 1
    assert sorted(t.dxf.text for t in msp.query("TEXT")) == ["1", "2", "A", "B"]
    assert len(msp.query('LINE[layer=="Net manh"]')) == 6        # 3 đường dọc + 3 đường ngang của bảng


def test_required_view_missing(tmp_path):
    d = json.loads(json.dumps(V2))
    d["views"] = []
    d["entities"][0].pop("view_id")
    rep = specmod.validate(specmod.normalize(d))
    assert "view_bat_buoc:front" in {c["name"] for c in rep.checks if not c["ok"]}


def test_draw_flags(tmp_path):
    s = str(ROOT / "samples" / "mau_ban_ve_lap.json")
    rep = draw_spec.run(s, str(tmp_path / "hh.dxf"), geometry_only=True)
    assert rep.status in ("pass", "pass_with_warnings") and rep.metrics["bo_theo_yeu_cau"]["balloon"] == 2
    msp = ezdxf.readfile(tmp_path / "hh.dxf").modelspace()
    assert not msp.query("DIMENSION MULTILEADER TOLERANCE TEXT MTEXT")
    rep = draw_spec.run(s, str(tmp_path / "bo.dxf"), omit=["hatch"])
    assert not ezdxf.readfile(tmp_path / "bo.dxf").modelspace().query("HATCH")
    draw_spec.run(str(ROOT / "samples" / "mau_toi_thieu.json"), str(tmp_path / "ps.dxf"), space="paper")
    doc = ezdxf.readfile(tmp_path / "ps.dxf")
    assert len(doc.modelspace()) == 0 and len(doc.paperspace().query("CIRCLE")) == 2
    tpl = ezdxf.new("R2018")
    tpl.layers.add("CUA_MAU", color=3)
    tpl.saveas(tmp_path / "tpl.dxf")
    draw_spec.run(str(ROOT / "samples" / "mau_toi_thieu.json"), str(tmp_path / "t.dxf"), template=str(tmp_path / "tpl.dxf"),
                  font="simhei.ttf")
    doc = ezdxf.readfile(tmp_path / "t.dxf")
    assert "CUA_MAU" in doc.layers and doc.styles.get("TCVN").dxf.font == "simhei.ttf"


def test_cli_no_overwrite(tmp_path):
    out = tmp_path / "a.dxf"
    s = str(ROOT / "samples" / "mau_toi_thieu.json")
    draw_spec.main(["--spec", s, "--out", str(out), "--khong-xem-truoc"])
    t0 = out.stat().st_mtime_ns
    draw_spec.main(["--spec", s, "--out", str(out), "--khong-xem-truoc"])
    assert out.stat().st_mtime_ns == t0 and len(list(tmp_path.glob("a_*.dxf"))) == 1
