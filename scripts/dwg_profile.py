# -*- coding: utf-8 -*-
"""W5 – hồ sơ bản vẽ (chỉ đọc): phân bố entity theo không gian/loại/layer, block, kiểu chữ, dimstyle, kích thước,
khung, phân loại, rủi ro. Markdown dùng làm 'prompt riêng' cho việc dựng lại bản vẽ đó.

  py -3.14 -X utf8 scripts/dwg_profile.py --dwg ban_ve.dwg [--md ho_so.md] [--report r.json]
DWG được AutoCAD (phiên riêng) lưu bản sao thành DXF tạm để đọc; file nguồn không bị mở để ghi."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import dwg_doc, dwg_profile  # noqa: E402
from lib.report import Report  # noqa: E402


def load_profile(src, session=None, version=None):
    doc, info = dwg_doc.load(src, session, version)
    return dwg_profile.profile(doc, src, info["qua_autocad"]), doc


def run(src, md=None, report=None, session=None, version=None):
    pr, _ = load_profile(src, session, version)
    rep = Report("stv.dwg_profile", inputs=[src])
    total = sum(s["tong"] for s in pr["khong_gian"].values())
    rep.check("co_entity", total > 0, "bản vẽ không có entity nào", "canh_bao")
    for r in pr["rui_ro"]:
        rep.check("rui_ro", False, r, "thong_tin")
    rep.metrics = pr
    if md:
        Path(md).parent.mkdir(parents=True, exist_ok=True)
        Path(md).write_text(dwg_profile.markdown(pr), encoding="utf-8")
    if report:
        rep.write(report)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description="Hồ sơ bản vẽ DWG/DXF (chỉ đọc).")
    ap.add_argument("--dwg", required=True, help="File .dwg hoặc .dxf")
    ap.add_argument("--md", help="Hồ sơ Markdown (mặc định <tên>.ho_so.md cạnh file nguồn khi không có --report)")
    ap.add_argument("--report")
    ap.add_argument("--version")
    a = ap.parse_args(argv)
    md = a.md or (None if a.report else str(Path(a.dwg).with_suffix(".ho_so.md")))
    rep = run(a.dwg, md, a.report, version=a.version)
    pr = rep.metrics
    print(rep.summary())
    print(f"Phân loại: {pr['phan_loai']} – {pr['ly_do_phan_loai']}")
    print("Entity:", {k: v["tong"] for k, v in pr["khong_gian"].items()}, "· kích thước:", len(pr["kich_thuoc"]))
    if md:
        print("Hồ sơ:", md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
