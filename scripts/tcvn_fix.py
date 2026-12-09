# -*- coding: utf-8 -*-
"""W3 – sửa DWG/DXF theo TCVN, **ghi ra file mới** (không bao giờ ghi đè nguồn). Rà soát trước → sửa → đọc lại file
kết quả → rà soát sau → báo cáo trước/sau kèm nhật ký thay đổi và so sánh số đối tượng theo loại.

  py -3.14 -X utf8 scripts/tcvn_fix.py --in cu.dwg --out cu_tcvn.dwg [--anh-xa map.json] [--bo don_dep,chu]
map.json: {"LAYER_CU": "Net dam", "LAYER_GIU": null} – ghi đè gợi ý ánh xạ của rà soát (null = giữ nguyên layer).
Bước (--bo để bỏ): don_vi, thiet_lap, layer, bylayer, chu, kich_thuoc, don_dep."""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tcvn_audit as audit_cli  # noqa: E402
from lib import dwg_doc, tcvn_audit, tcvn_fix  # noqa: E402
from lib.report import Report  # noqa: E402


def _types(doc):
    return dict(Counter(e.dxftype() for e in doc.modelspace()))


def run(src, out, mapping=None, skip=(), group=None, version=None, report_path=None, extra=(), apply_guesses=False):
    t0 = time.time()
    src, out = Path(src).resolve(), Path(out).resolve()
    if src == out:
        raise SystemExit("--out phải khác --in (không ghi đè bản vẽ gốc)")
    need_acad = src.suffix.lower() == ".dwg" or out.suffix.lower() == ".dwg"
    session = None
    if need_acad:
        from lib.acad_link import ComSession
        session = ComSession(version=version).connect()
    try:
        doc, _ = dwg_doc.load(src, session)
        before, findings = tcvn_audit.audit(doc, src.name, group)
        types_before = _types(doc)
        model_handles = {e.dxf.handle for e in doc.modelspace()}
        removed = sum(1 for key in ("empty_text", "zero_len", "dup_line") for h in findings[key]
                      if h in model_handles)
        steps = [s for s in tcvn_fix.STEPS if s not in set(skip)] + [s for s in extra if s in tcvn_fix.OPTIONAL_STEPS]
        log = tcvn_fix.fix(doc, findings, before.metrics, steps, mapping, group, apply_guesses)
        dwg_doc.save(doc, out, session)
        doc2, _ = dwg_doc.load(out, session)          # đọc lại file thật đã ghi
        after, _ = tcvn_audit.audit(doc2, out.name, group)
        types_after = _types(doc2)
    finally:
        if session is not None:
            session.close()
    rep = Report("stv.tcvn_fix", None, [str(src)])
    if "don_dep" not in steps:
        removed = 0
    n_b, n_a = sum(types_before.values()), sum(types_after.values())
    rep.check("so_doi_tuong", n_a == n_b - removed, f"model: trước {n_b}, sau {n_a}, đã xóa có chủ ý {removed}", "loi")
    for c in after.checks:
        if not c["ok"]:
            rep.check("sau:" + c["name"], False, c["detail"], c["level"])
    fixed = [c["name"] for c in before.checks if not c["ok"] and
             all(a["ok"] for a in after.checks if a["name"] == c["name"])]
    rep.metrics.update({
        "file_ra": str(out), "buoc": steps, "nhat_ky": log, "da_het_loi": fixed,
        "truoc": {"trang_thai": before.status, "so_muc_khong_dat": len([c for c in before.checks if not c["ok"]])},
        "sau": {"trang_thai": after.status, "so_muc_khong_dat": len([c for c in after.checks if not c["ok"]])},
        "doi_tuong_theo_loai": {"truoc": types_before, "sau": types_after},
        "c10_sau": after.metrics["c10"], "thoi_gian_s": round(time.time() - t0, 1)})
    if report_path:
        rep.write(report_path)
        Path(report_path).with_suffix(".md").write_text(audit_cli.render_md(after, out), encoding="utf-8")
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sửa DWG/DXF theo TCVN, ghi ra file mới.")
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--anh-xa", help="JSON {layer cũ: layer mới | null}")
    ap.add_argument("--bo", default="", help="Các bước bỏ qua, cách nhau dấu phẩy")
    ap.add_argument("--ap-dung-suy-doan", action="store_true",
                    help="Áp cả gợi ý layer loại suy đoán (chỉ dựa bề rộng nét/loại đối tượng)")
    ap.add_argument("--don-block", action="store_true", help="Xóa cả block không dùng (mặc định giữ – có thể là thư viện)")
    ap.add_argument("--nhom-net", choices=["0.5", "0.7"])
    ap.add_argument("--version")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    mapping = json.loads(Path(a.anh_xa).read_text(encoding="utf-8")) if a.anh_xa else None
    report = a.report or str(Path(a.out).with_suffix("")) + ".sua.json"
    rep = run(a.src, a.out, mapping, [s.strip() for s in a.bo.split(",") if s.strip()], a.nhom_net, a.version, report,
              ["don_block"] if a.don_block else [], a.ap_dung_suy_doan)
    print(rep.summary())
    print(json.dumps({k: rep.metrics[k] for k in ("truoc", "sau", "da_het_loi")}, ensure_ascii=False))
    print("Báo cáo:", report)
    return 0 if rep.status != "fail" else 1


if __name__ == "__main__":
    raise SystemExit(main())
