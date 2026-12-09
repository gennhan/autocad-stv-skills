# -*- coding: utf-8 -*-
"""Lập bảng kê (TCVN 3824, standards C09 §6.1) trên các tờ A4 riêng, khung tên BK, tự sang tờ khi hết hàng.

Đầu vào JSON {"thuoc_tinh": {"KY_HIEU": "...", "TEN": "..."}, "hang": [...]} hoặc CSV có các cột
phan, kho, mien, vi_tri, ky_hieu, ten, so_luong, ghi_chu (dòng đầu là tên cột, mã UTF-8).
Cột 'phan' (Tài liệu, Đơn vị lắp, Chi tiết, Sản phẩm tiêu chuẩn…) để chèn tiêu đề phần và sắp theo thứ tự TCVN.
Kết quả: spec stv.dwg/1.0 (nhiều khung trên một model) → draw_spec → DXF/DWG; in được bằng stvplot_run.py.

  py -3.14 -X utf8 scripts/tao_bang_ke.py --in bang_ke.csv --out outputs/bang_ke.dwg --ky-hieu STV.02.00.00.BK --ten "BỘ GÁ"
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import draw_spec  # noqa: E402
from lib import bang_ke  # noqa: E402

COLS = ("phan", "kho", "mien", "vi_tri", "ky_hieu", "ten", "so_luong", "ghi_chu")


def read_rows(path):
    p = Path(path)
    if p.suffix.lower() == ".csv":
        with open(p, encoding="utf-8-sig", newline="") as f:
            rows = [{k: (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]
        return {}, rows
    d = json.loads(p.read_text(encoding="utf-8"))
    return d.get("thuoc_tinh", {}), d.get("hang", [])


def build_spec(rows, info=None):
    ents, frames = bang_ke.to_rieng(rows, info)
    return {"schema": "stv.dwg/1.0",
            "metadata": {"title": "Bảng kê " + str((info or {}).get("KY_HIEU", "")), "units": "mm",
                         "profile": "thiet-ke", "kho_giay": "A4", "drawing_scale": 1.0,
                         "khung": [dict(f, mac_dinh=True) for f in frames], "luong": "W4 tao_bang_ke"},
            "entities": ents}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lập bảng kê TCVN 3824 trên tờ A4 riêng.")
    ap.add_argument("--in", dest="src", required=True, help=".json hoặc .csv")
    ap.add_argument("--out", required=True, help=".dxf / .dwg (hoặc .json: chỉ ghi spec)")
    ap.add_argument("--ky-hieu")
    ap.add_argument("--ten")
    ap.add_argument("--backend", choices=["dxf", "com"], default="dxf")
    ap.add_argument("--version")
    a = ap.parse_args(argv)
    info, rows = read_rows(a.src)
    if a.ky_hieu:
        info["KY_HIEU"] = a.ky_hieu
    if a.ten:
        info["TEN"] = a.ten
    spec = build_spec(rows, info)
    out = Path(a.out)
    spec_path = out if out.suffix.lower() == ".json" else out.with_suffix(".spec.json")
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    print(f"{len(rows)} hàng → {len(spec['metadata']['khung'])} tờ; spec {spec_path}")
    if out.suffix.lower() == ".json":
        return 0
    rep = draw_spec.run(str(spec_path), str(out), backend=a.backend, version=a.version)
    print(rep.summary())
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
