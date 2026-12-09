# -*- coding: utf-8 -*-
"""W5 – đối chứng hai bản vẽ (nguồn ↔ đích): số entity mỗi không gian, phân bố loại, kích thước và trị số đo,
layer, block, nội dung chữ, bao hình.

  py -3.14 -X utf8 scripts/dwg_compare.py --a nguon.dwg --b dich.dwg [--che-do chep|chep_dang_dung|dung_lai] [--report r.json]
--che-do chep (mặc định): bản sao phải giống hệt, đủ mọi định nghĩa (block, layer, kiểu, linetype) kể cả không
dùng. chep_dang_dung: định nghĩa không dùng được phép thiếu. dung_lai: dựng lại qua spec/sửa TCVN, chỉ kích thước và bao hình
là bắt buộc."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import dwg_compare, dwg_doc, dwg_profile  # noqa: E402


def run(a, b, mode="chep", tol=0.01, report=None, session=None, version=None):
    if session is None and any(Path(p).suffix.lower() == ".dwg" for p in (a, b)):
        from lib.acad_link import ComSession
        with ComSession(version=version) as s:      # một phiên cho cả hai file
            pa, pb = dwg_profile_pair(a, b, s, version)
    else:
        pa, pb = dwg_profile_pair(a, b, session, version)
    rep = dwg_compare.compare(pa, pb, mode, tol, inputs=[a, b])
    if report:
        rep.write(report)
    return rep


def dwg_profile_pair(a, b, session, version=None):
    out = []
    for p in (a, b):
        doc, info = dwg_doc.load(p, session, version)
        out.append(dwg_profile.profile(doc, p, info["qua_autocad"]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Đối chứng hai bản vẽ DWG/DXF.")
    ap.add_argument("--a", required=True, help="Bản vẽ nguồn")
    ap.add_argument("--b", required=True, help="Bản vẽ đích")
    ap.add_argument("--che-do", choices=["chep", "chep_dang_dung", "dung_lai"], default="chep")
    ap.add_argument("--dung-sai", type=float, default=0.01, help="Dung sai bao hình (đơn vị bản vẽ)")
    ap.add_argument("--report")
    ap.add_argument("--version")
    a = ap.parse_args(argv)
    rep = run(a.a, a.b, a.che_do, a.dung_sai, a.report, version=a.version)
    print(rep.summary())
    for n, v in rep.metrics["khong_gian"].items():
        print(f"  {n}: {v['nguon']} → {v['dich']} entity")
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
