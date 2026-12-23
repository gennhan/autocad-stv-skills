# -*- coding: utf-8 -*-
"""Test offline Lô M (v1.2.1): đợt vá cài đặt – thư viện khai báo đủ, tìm file STVPlot, DIMCEN = 0."""
import ast
import json
import re
import sys

import ezdxf
import pytest

from conftest import ROOT
from lib import config, stvplot, tcvn_setup

# module import → gói pip (chỉ ghi khi hai tên khác nhau)
PIP_NAME = {"cv2": "opencv-python-headless", "PIL": "pillow", "win32com": "pywin32", "win32process": "pywin32",
            "pythoncom": "pywin32", "pywintypes": "pywin32"}


def _third_party_imports():
    """Mọi thư viện ngoài mà scripts/, tests/, samples/ import (kể cả import trong hàm)."""
    files = [p for d in ("scripts", "tests", "samples") for p in (ROOT / d).rglob("*.py")]
    local = {p.stem for p in files} | {p.name for p in (ROOT / "scripts").iterdir() if p.is_dir()}
    found = set()
    for p in files:
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 else []
            found |= {n.split(".")[0] for n in names}
    return {PIP_NAME.get(n, n) for n in found - local - set(sys.stdlib_module_names)}


def test_moi_thu_vien_import_deu_khai_bao():
    """1.2.0 thiếu shapely trong requirements.txt: máy cài mới không chạy được W1."""
    import kiem_moi_truong
    used = _third_party_imports()
    assert {"ezdxf", "shapely", "pymupdf"} <= used
    assert used == set(kiem_moi_truong._requirements())
    assert used == set(kiem_moi_truong.PACKAGES)


def _lsp(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name
    p.write_text("(princ)", encoding="utf-8")
    return p


def test_stvplot_tim_ban_moi_nhat(tmp_path):
    v23 = _lsp(tmp_path / "STVPlot V2.3", "STVPlot_V2.3.lsp")
    v25 = _lsp(tmp_path / "STVPlot V2.4.0", "STVPlot_V2.5.lsp")
    _lsp(tmp_path / "STVPlot V2.4.0", "STVPlot_Autoload.lsp")
    _lsp(tmp_path / "Lisp khac", "STVPlot_V9.lsp")                       # không phải thư mục STVPlot
    assert stvplot.find_lsp(str(v23)) == (v23, "")                      # khai báo đúng: không tự đổi bản
    assert stvplot.find_lsp(str(v25.parent)) == (v25, "")
    assert stvplot.find_lsp(str(tmp_path)) == (v25, "")
    p, note = stvplot.find_lsp(str(v25.parent / "STVPlot_V2.4.lsp"))    # file đổi tên khi cập nhật
    assert p == v25 and "STVPlot_V2.4.lsp" in note
    p, note = stvplot.find_lsp(str(tmp_path / "STVPlot V2.2" / "STVPlot_V2.2.lsp"))   # thư mục đã xóa
    assert p == v25 and note
    v210 = _lsp(tmp_path / "STVPlot V2.10", "STVPlot_V2.10.lsp")        # so theo số, không theo chữ
    assert stvplot.find_lsp(str(tmp_path)) == (v210, "")


def test_stvplot_khong_doan_khi_chi_dinh_ro(tmp_path):
    import stvplot_run
    v25 = _lsp(tmp_path / "STVPlot V2.5", "STVPlot_V2.5.lsp")
    missing = str(v25.with_name("STVPlot_V2.4.lsp"))
    assert stvplot.find_lsp(missing, exact=True)[0] is None
    with pytest.raises(SystemExit, match="V2.4"):
        stvplot_run._lsp_path(missing)                                 # --lsp sai: báo lỗi, không thay bản khác
    assert stvplot_run._lsp_path(str(v25)) == (v25, "")
    for bad in ("", None, str(tmp_path / "khong" / "co" / "STVPlot_V1.lsp")):
        found, note = stvplot.find_lsp(bad)
        assert found is None and note


def _radial_spec(tmp_path):
    """Hai đường tròn đồng tâm, mỗi vòng một kích thước đường kính: trước 1.2.1 hai dấu '+' chồng nhau ở tâm."""
    sp = {"schema": "stv.dwg/1.0", "metadata": {"title": "thu", "units": "mm"},
          "entities": [
              {"id": "C1", "type": "circle", "center": [50, 50], "radius": 10, "evidence_level": "known"},
              {"id": "C2", "type": "circle", "center": [50, 50], "radius": 30, "evidence_level": "known"},
              {"id": "D1", "type": "diameter_dimension", "center": [50, 50], "chord": [60, 50],
               "evidence_level": "known"},
              {"id": "R1", "type": "radial_dimension", "center": [50, 50], "chord": [50, 80],
               "evidence_level": "known"}]}
    p = tmp_path / "spec.json"
    p.write_text(json.dumps(sp), encoding="utf-8")
    return p


def test_dimcen_khong_ve_dau_tam(tmp_path):
    import draw_spec
    out = tmp_path / "ra.dxf"
    draw_spec.run(str(_radial_spec(tmp_path)), str(out), preview=False)
    doc = ezdxf.readfile(out)
    name = config.tcvn_cad()["dim_style"]["ten"]
    assert doc.dimstyles.get(name).dxf.dimcen == 0 and doc.header["$DIMCEN"] == 0
    dims = doc.modelspace().query("DIMENSION")
    assert len(dims) == 2
    for d in dims:
        assert d.override().get("dimcen") == 0
        short = [ln for ln in d.get_geometry_block().query("LINE")
                 if (ln.dxf.end - ln.dxf.start).magnitude < 3
                 and (ln.dxf.start.lerp(ln.dxf.end) - ezdxf.math.Vec3(50, 50)).magnitude < 1]
        assert not short                                              # không có nét '+' quanh tâm


def test_dimcen_ghi_lai_dimstyle_cu():
    """W3 (force) đặt lại DIMCEN của dimstyle TCVN có sẵn trong bản vẽ cũ."""
    doc = ezdxf.new("R2018")
    name = config.tcvn_cad()["dim_style"]["ten"]
    doc.dimstyles.new(name, dxfattribs={"dimcen": 2.5})
    tcvn_setup.setup_dxf(doc, "0.5", force=True)
    assert doc.dimstyles.get(name).dxf.dimcen == 0


def test_dimcen_autolisp_va_com(tmp_path):
    import spec_to_lisp
    out = tmp_path / "ra.lsp"
    spec_to_lisp.build(str(_radial_spec(tmp_path)), str(out))
    m = re.search(r'"DIMCEN"\s+([-\d.]+)', out.read_text(encoding="utf-8-sig"))
    assert m and float(m.group(1)) == 0 and "." in m.group(1)          # DIMCEN là biến số thực
    assert isinstance(tcvn_setup.style_values("0.5")["dimcen"], float)  # COM: gửi double, không gửi số nguyên
