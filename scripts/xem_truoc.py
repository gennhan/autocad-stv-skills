# -*- coding: utf-8 -*-
"""Ảnh xem trước PNG/PDF khổ cố định của bản vẽ DXF/DWG, kèm audit DXF (ezdxf). Không cần AutoCAD với DXF; DWG
được AutoCAD (phiên riêng) lưu bản sao thành DXF để đọc.

  py -3.14 -X utf8 scripts/xem_truoc.py --in ban_ve.dxf [--png x.png] [--pdf x.pdf] [--kho A3] [--dpi 200] [--mau]
Khổ trang lấy theo khung A0–A4 trong bản vẽ (đúng tỷ lệ 1:k); không có khung thì --kho (mặc định A3), vừa lề 10 mm."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import dwg_doc, preview  # noqa: E402
from lib.report import Report  # noqa: E402


def run(src, png=None, pdf=None, kho=None, dpi=200, mono=True, layout_name="Model", report=None, doc=None,
        session=None, version=None):
    if png is None and pdf is None:
        png = str(Path(src).with_suffix("")) + ".xem_truoc.png"
    if doc is None:
        doc, _ = dwg_doc.load(src, session, version)
    rep = Report("stv.xem_truoc", inputs=[src] if Path(src).is_file() else [])
    info = preview.render(doc, png, pdf, kho, dpi, mono, layout_name)
    info.pop("_plan", None)
    rep.check("audit_dxf", info["audit"]["loi"] == 0, f"ezdxf audit: {info['audit']['loi']} lỗi không sửa được, "
              f"{info['audit']['da_sua']} lỗi đã tự sửa trong bản đọc", "canh_bao")
    rep.metrics.update(info)
    if report:
        rep.write(report)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ảnh xem trước PNG/PDF khổ cố định của bản vẽ.")
    ap.add_argument("--in", dest="src", required=True, help=".dxf hoặc .dwg")
    ap.add_argument("--png")
    ap.add_argument("--pdf")
    ap.add_argument("--kho", choices=["A0", "A1", "A2", "A3", "A4"], help="Khổ khi bản vẽ không có khung")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--mau", action="store_true", help="Giữ màu layer (mặc định in đen)")
    ap.add_argument("--layout", default="Model")
    ap.add_argument("--report")
    ap.add_argument("--version")
    a = ap.parse_args(argv)
    rep = run(a.src, a.png, a.pdf, a.kho, a.dpi, not a.mau, a.layout, a.report, version=a.version)
    m = rep.metrics
    print(rep.summary())
    print(f"Trang {m['trang_mm'][0]:g}×{m['trang_mm'][1]:g} mm, {m['nguon']}")
    for k in ("png", "pdf"):
        if k in m:
            print(f"{k.upper()}: {m[k]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
