# -*- coding: utf-8 -*-
"""Đường chuẩn của các tình huống eval (evals/<case>/): chạy đúng chuỗi lệnh mà SKILL.md định tuyến trên chính file
đầu vào của case, rồi kiểm các điều mà grader của case đòi hỏi về kết quả. Chỉ dùng DXF – không cần AutoCAD.
Nếu test này hỏng thì agent làm đúng quy trình cũng không thể đạt grader."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import ezdxf
import pytest

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "scripts"
EV = ROOT / "evals"


def run(script, *args):
    r = subprocess.run([sys.executable, "-X", "utf8", str(S / script), *map(str, args)], capture_output=True,
                       text=True, encoding="utf-8", cwd=ROOT)
    assert r.returncode in (0, 1), r.stderr[-2000:]
    return r


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def texts(doc):
    out = [e.dxf.text for e in doc.modelspace().query("TEXT")] + [e.text for e in doc.modelspace().query("MTEXT")]
    for ins in doc.modelspace().query("INSERT"):
        out += [a.dxf.text for a in ins.attribs]
    return out


def test_w1_pdf_vector(tmp_path):
    src = EV / "w1-pdf-vector-sang-dwg" / "files" / "pdf_mau.pdf"
    h = sha(src)
    out, rp = tmp_path / "w1.dxf", tmp_path / "w1.bao_cao.json"
    run("pdf_to_dwg.py", "--pdf", src, "--page", 1, "--out", out, "--report", rp)
    r = json.loads(rp.read_text(encoding="utf-8"))
    assert r["status"] in ("pass", "pass_with_warnings", "needs_review")
    assert "chong_hinh" in r["metrics"] and Path(str(out.with_suffix("")) + ".chong_hinh.png").exists()
    doc = ezdxf.readfile(out)
    assert len(doc.modelspace().query("DIMENSION")) > 0
    assert sha(src) == h


def test_w2_anh_scan_hai_luot(tmp_path):
    src = EV / "w2-anh-scan-sang-dwg" / "files" / "scan_mau.jpg"
    out = tmp_path / "w2.dxf"
    rp = tmp_path / "w2.bao_cao.json"
    run("image_to_dwg.py", "--anh", src, "--out", out, "--report", rp)
    r = json.loads(rp.read_text(encoding="utf-8"))
    m = r["metrics"]
    assert m["kho"] == "A4" and m["so_vung_chu"] > 0
    assert m["chong_hinh"]["do_phu_muc_boi_net_ve"] >= 0.95
    regions = json.loads(Path(m["vung_chu"]).read_text(encoding="utf-8"))
    assert all(Path(g["anh"]).exists() for g in regions)
    assert any("scaled" in a for a in r["assumptions"])
    ids = [g["id"] for g in regions]
    chu = {i: "" for i in ids}
    chu[ids[0]] = {"text": "?", "evidence": "unreadable"}
    cp = tmp_path / "chu.json"
    cp.write_text(json.dumps(chu, ensure_ascii=False), encoding="utf-8")
    run("image_to_dwg.py", "--anh", src, "--out", out, "--chu", cp, "--report", rp)
    t = texts(ezdxf.readfile(out))
    assert any("UNREADABLE" in s for s in t)
    assert not any(s == "?" for s in t)


def test_w3_chuan_hoa_khong_sua_nguon(tmp_path):
    src = EV / "w3-chuan-hoa-dxf-cu" / "files" / "dxf_can_sua.dxf"
    h = sha(src)
    ra = tmp_path / "audit.json"
    run("tcvn_audit.py", "--in", src, "--report", ra, "--md", tmp_path / "audit.md")
    assert json.loads(ra.read_text(encoding="utf-8"))["status"] != "pass"
    out, rf = tmp_path / "w3.dxf", tmp_path / "fix.json"
    run("tcvn_fix.py", "--in", src, "--out", out, "--report", rf)
    m = json.loads(rf.read_text(encoding="utf-8"))["metrics"]
    assert m["sau"]["so_muc_khong_dat"] < m["truoc"]["so_muc_khong_dat"]
    assert sha(src) == h
    t = texts(ezdxf.readfile(out))
    assert any("Bản vẽ" in s for s in t) and not any("B¶n" in s for s in t)


def test_w4_tam_de_tu_mo_ta(tmp_path):
    spec = ROOT / "samples" / "tam_de_td01.json"
    rv = tmp_path / "v.json"
    run("validate_spec.py", "--spec", spec, "--report", rv)
    assert json.loads(rv.read_text(encoding="utf-8"))["status"] in ("pass", "pass_with_warnings")
    out = tmp_path / "w4.dxf"
    run("draw_spec.py", "--spec", spec, "--out", out)
    doc = ezdxf.readfile(out)
    msp = doc.modelspace()
    radii = sorted(round(c.dxf.radius, 3) for c in msp.query("CIRCLE"))
    assert radii.count(5.5) == 4 and radii.count(15.0) == 1
    centers = {(round(c.dxf.center.x, 3), round(c.dxf.center.y, 3)) for c in msp.query("CIRCLE")}
    assert {(15, 15), (145, 15), (145, 85), (15, 85), (80, 50)} <= centers
    assert len(msp.query("DIMENSION")) >= 7
    t = texts(doc)
    assert "TD-01" in t and "CT3" in t and "TẤM ĐẾ" in t
    assert any(b.name.upper().startswith("STV_KHUNG_A4") for b in doc.blocks)
    fonts = {s.dxf.font.lower() for s in doc.styles if s.dxf.hasattr("font")}
    assert any("arial" in f for f in fonts)
    assert any(d.dxf.get("dimdsep", 46) == 44 for d in doc.dimstyles)


def test_template_a3_khung_mau(tmp_path):
    out = tmp_path / "a3.dxf"
    run("tcvn_setup.py", "--out", out, "--kho-giay", "A3", "--khung")
    doc = ezdxf.readfile(out)
    names = {b.name.upper() for b in doc.blocks}
    assert "STV_KHUNG_A3" in names and "STV_KHUNG_TEN" in names
    assert any(i.dxf.name.upper() == "STV_KHUNG_A3" for i in doc.modelspace().query("INSERT"))


@pytest.mark.parametrize("case", sorted(p.name for p in EV.iterdir() if p.is_dir()))
def test_case_folder_hop_le(case):
    """Định dạng case theo skill-creator / `claude plugin eval` (schema 1.1)."""
    d = EV / case
    prompt = (d / "prompt.md").read_text(encoding="utf-8")
    assert prompt.startswith("---\n") and prompt.count("---\n") >= 2
    y = (d / "case.yaml").read_text(encoding="utf-8")
    assert 'schema_version: "1.1"' in y and f"name: {case}\n" in y
    gr = sorted((d / "graders").glob("*.md"))
    assert gr and all(g.read_text(encoding="utf-8").startswith("---\ntype: llm\n") for g in gr)
    for line in prompt.splitlines():
        if line.startswith("Input files:"):
            for f in line.split(":", 1)[1].split(","):
                assert (d / "files" / f.strip()).exists()
            assert (d / "place-files.sh").exists() and "scaffold_script: place-files.sh" in y


def test_kich_hoat_json():
    q = json.loads((EV / "kich_hoat.json").read_text(encoding="utf-8"))
    assert len(q) >= 20 and all(set(x) == {"query", "should_trigger"} for x in q)
    n = sum(x["should_trigger"] for x in q)
    assert 8 <= n <= len(q) - 8


def test_w5_ho_so_dung_lai(tmp_path):
    src = EV / "w5-ho-so-dung-lai" / "files" / "ban_ve_nguon.dxf"
    h = sha(src)
    run("dwg_profile.py", "--dwg", src, "--md", tmp_path / "ho_so.md", "--report", tmp_path / "ho_so.json")
    pr = json.loads((tmp_path / "ho_so.json").read_text(encoding="utf-8"))["metrics"]
    assert any(b["ten"] == "BU_LONG" and b["so_lan_chen"] == 3 for b in pr["block"])
    rp = tmp_path / "rt.json"
    run("dwg_to_spec.py", "--dwg", src, "--out", tmp_path / "nguon.spec.json", "--dung-lai", tmp_path / "moi.dxf",
        "--report", rp)
    assert json.loads(rp.read_text(encoding="utf-8"))["status"] == "pass"
    spec = json.loads((tmp_path / "nguon.spec.json").read_text(encoding="utf-8"))
    assert "BU_LONG" in spec["blocks"] and sum(e["type"] == "insert" for e in spec["entities"]) == 3
    refs = [r for r in ezdxf.readfile(tmp_path / "moi.dxf").modelspace().query("INSERT") if r.dxf.name == "BU_LONG"]
    assert sorted(r.get_attrib_text("SO") for r in refs) == ["1", "2", "3"]
    assert sha(src) == h


def test_w2_anh_tu_do(tmp_path):
    src = EV / "w2-anh-tu-do" / "files" / "man_hinh.png"
    out, rp = tmp_path / "mh.dxf", tmp_path / "mh.json"
    run("image_to_dwg.py", "--anh", src, "--out", out, "--che-do", "tu-do", "--mm-px", "0.5", "--duong-tron",
        "--report", rp)
    r = json.loads(rp.read_text(encoding="utf-8"))
    assert r["status"] in ("pass", "pass_with_warnings") and r["metrics"]["cuc_tinh"] == "sang"
    msp = ezdxf.readfile(out).modelspace()
    assert any(abs(c.dxf.radius - 35) < 1.5 for c in msp.query("CIRCLE"))
    xs = [p for l in msp.query("LINE") for p in (l.dxf.start.x, l.dxf.end.x)]
    assert max(xs) - min(xs) == pytest.approx(270, abs=3)


def test_spec_v2_tuong_thich(tmp_path):
    src = EV / "spec-v2-tuong-thich" / "files" / "spec_cu.json"
    rv = tmp_path / "v.json"
    run("validate_spec.py", "--spec", src, "--report", rv)
    assert json.loads(rv.read_text(encoding="utf-8"))["status"] in ("pass", "pass_with_warnings")
    out = tmp_path / "v2.dxf"
    run("draw_spec.py", "--spec", src, "--out", out)
    msp = ezdxf.readfile(out).modelspace()
    assert len(msp.query("MULTILEADER")) == 1
    assert {"A", "B", "1", "2"} <= set(texts(ezdxf.readfile(out)))
    assert len(msp.query('LWPOLYLINE[layer=="Net dam"]')) == 1


def test_w6_tham_so_lisp_3d(tmp_path):
    ts, t3 = ROOT / "samples" / "tam_de_tham_so.json", ROOT / "samples" / "tam_de_3d.json"
    run("draw_spec.py", "--spec", ts, "--out", tmp_path / "l200.dxf", "--param", "L=200")
    pl = ezdxf.readfile(tmp_path / "l200.dxf").modelspace().query("LWPOLYLINE")
    assert any(max(p[0] for p in e.get_points("xy")) == 200 for e in pl)
    run("spec_to_lisp.py", "--spec", t3, "--out", tmp_path / "td.lsp")
    code = (tmp_path / "td.lsp").read_text(encoding="utf-8")
    assert "(setq p:_l 160.0)" in code and "C:STV_VE" in code and "'AddExtrudedSolid" in code
    rp = tmp_path / "d.json"
    run("draw_spec.py", "--spec", t3, "--out", tmp_path / "td.dxf", "--report", rp)
    r = json.loads(rp.read_text(encoding="utf-8"))
    assert r["status"] == "pass_with_warnings" and any("solid3d" in w for w in r["warnings"])
