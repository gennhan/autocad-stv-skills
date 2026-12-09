# -*- coding: utf-8 -*-
"""W1 – Dựng DWG/DXF từ một trang PDF vector (bản vẽ kỹ thuật xuất từ CAD).

Trình tự: phân tích trang (pdf/analyze.py, lõi pdfparse) → spec stv.dwg/1.0 (pdf/to_spec.py) → draw_spec.py
→ đọc lại DXF và chồng hình với PDF (pdf/verify.py) → báo cáo. Không cần AutoCAD khi ghi .dxf; đích .dwg thì mở
phiên AutoCAD riêng để chuyển DXF → DWG.

Ví dụ:
  py -3.14 -X utf8 scripts/pdf_to_dwg.py --pdf ban_ve.pdf --page 3 --out outputs/ban_ve_p03.dwg
  py -3.14 -X utf8 scripts/pdf_to_dwg.py --pdf ban_ve.pdf --page 3 --out outputs/p03.dxf --meta meta.json
  py -3.14 -X utf8 scripts/pdf_to_dwg.py --pdf ban_ve.pdf --page 3 --spec-only --out outputs/p03.spec.json
  py -3.14 -X utf8 scripts/pdf_to_dwg.py --pdf so_do.pdf --page 1 --out outputs/so_do.dxf --che-do tho [--vung-to]
--che-do tho: mọi path PDF → nét theo mm tờ giấy (visual-trace), cho PDF không phải bản vẽ cơ khí hoặc khi pdfparse
không tách được trang.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import draw_spec  # noqa: E402
from lib import spec as specmod  # noqa: E402
from lib.report import Report  # noqa: E402
from pdf.analyze import analyze_page  # noqa: E402
from pdf.to_spec import build_spec  # noqa: E402


def run(pdf, page, out, meta=None, k0=None, backend="dxf", version=None, spec_only=False, overlay=True,
        report_path=None, check_dwg=True, khung_mau=False):
    t0 = time.time()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.with_suffix("")
    rep = Report("stv.pdf_to_dwg", "hybrid", [str(Path(pdf).resolve())])
    S, res = analyze_page(pdf, page, meta)
    try:
        spec, b = build_spec(S, res, k0, khung_mau)
        st = res["stats"]
        tb = spec["metadata"]["title_block"]
        rep.metrics.update({
            "trang": page, "kho_giay": spec["metadata"]["kho_giay"], "ty_le_chinh": spec["metadata"]["ty_le"],
            "nguon_ty_le_chinh": b.k0_src, "so_hinh_chieu": st["so_hinh_chieu"],
            "so_chu_kich_thuoc": st["so_chu_kich_thuoc"], "so_ghep_duoc": st["so_ghep_duoc"],
            "so_dimension": sum(v for k, v in b.n.items() if k.endswith("_dimension")),
            "entity_theo_loai": dict(b.n), "so_net_pdf": st["so_net"], "so_net_thay_bang_dimension":
                len(b.consumed_prims), "khung_ten": {k: v for k, v in tb.items() if k != "chu_ky"},
            "thoi_gian_phan_tich_s": st["thoi_gian_s"], "khung_mau": b.khung})
        # khả năng đọc
        rep.check("khung_ban_ve", st["khung_ban_ve_tim_thay"], "không thấy khung bản vẽ: dùng khung mặc định",
                  "canh_bao")
        rep.check("khung_ten", st["khung_ten_tim_thay"], "không thấy khung tên: dùng vùng mặc định", "canh_bao")
        if res["chu_thanh_net"]:
            rep.check("chu_doc_duoc", False, f"chữ kích thước đã thành nét ({st['so_glyph_chu_thanh_net']} glyph): "
                      "không có số để dựng DIMENSION, giữ nguyên nét trên layer Chu", "can_duyet")
        if b.k0_src.startswith("do_tu_kich_thuoc"):
            rep.check("ty_le_chinh", False, f"khung tên ghi {tb.get('ty_le')} nhưng kích thước đo theo "
                      f"{spec['metadata']['ty_le']} (trang in thu nhỏ/phóng to?): dùng {spec['metadata']['ty_le']}",
                      "can_duyet")
        elif b.k0_src != "khung_ten":
            rep.check("ty_le_chinh", False, f"không đọc được tỷ lệ khung tên; dùng {spec['metadata']['ty_le']} "
                      f"({b.k0_src})", "can_duyet")
        for f in st["co"]:
            rep.warn("pdfparse:" + f, f)
        n_unm = st["so_chu_kich_thuoc"] - st["so_ghep_duoc"]
        if n_unm:
            rep.warn("kich_thuoc_chua_ghep", f"{n_unm}/{st['so_chu_kich_thuoc']} chữ kích thước chưa ghép được: "
                     "giữ chữ rời + nét trên layer Kich thuoc")
        for lvl, name, msg in b.notes:
            if lvl == "can_duyet":
                rep.check(name, False, msg, "can_duyet")
            else:
                rep.warn(name, msg)
        spec_path = stem.with_suffix(".spec.json") if not spec_only else out
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=None, separators=(",", ":"))
        rep.metrics["spec"] = str(spec_path)
        with open(stem.with_suffix(".phan_tich.json"), "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, default=float, separators=(",", ":"))
        vrep = specmod.validate(spec, spec_path=str(spec_path))
        rep.check("spec_hop_le", vrep.status not in ("fail", "blocked"), vrep.summary().splitlines()[0])
        if spec_only or vrep.status in ("fail", "blocked"):
            return _finish(rep, report_path, t0)
        drep = draw_spec.run(str(spec_path), str(out), backend=backend, version=version, preview=True)
        for c in drep.checks:
            if not c["ok"]:
                rep.check("ve:" + c["name"], False, c["detail"], c["level"])
        rep.assumptions.extend(drep.assumptions)
        rep.assumptions.append("[KN] " + b.cap_note)
        rep.metrics["file_ra"] = str(out)
        rep.metrics["xem_truoc"] = drep.metrics.get("xem_truoc")
        dxf = out if out.suffix.lower() == ".dxf" else Path(drep.metrics.get("dxf_trung_gian", ""))
        if dxf and dxf.is_file():
            from pdf import verify
            vr = verify.compare(S, spec, dxf, overlay_png=stem.with_suffix(".chong_hinh.png") if overlay else None)
            rep.metrics["chong_hinh"] = vr["metrics"]
            for name, ok, msg, lvl in vr["checks"]:
                rep.check("chong_hinh:" + name, ok, msg, lvl)
        if out.suffix.lower() == ".dwg" and check_dwg:
            from lib.acad_link import ComSession
            from pdf import verify
            with ComSession(version=version) as s:
                cd = verify.check_dwg(s, out, spec)
            rep.metrics["kiem_dwg_autocad"] = cd
            same = cd["so_entity_dwg"] == cd["so_entity_spec"]
            rep.check("dwg:so_entity", same, f"DWG {cd['so_entity_dwg']} / spec {cd['so_entity_spec']}", "loi")
            bad = cd["dimension_ghi_khac_so_pdf"]
            rep.check("dwg:dimension_ghi_dung", not bad, f"{cd['so_dimension_tu_do'] - len(bad)}/"
                      f"{cd['so_dimension_tu_do']} DIMENSION tự đo trong AutoCAD hiển thị đúng số PDF", "can_duyet")
    finally:
        S.close()
    return _finish(rep, report_path, t0)


def run_tho(pdf, page, out, fills=False, backend="dxf", version=None, report_path=None, overlay=True, dpi=150):
    """Chế độ thô (pdf/raw.py): không phân tích hình chiếu/kích thước; chồng hình raster trang PDF ↔ nét đã dựng."""
    import numpy as np
    from image import compare, trace_tu_do
    from pdf import raw
    t0 = time.time()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.with_suffix("")
    rep = Report("stv.pdf_to_dwg", "visual-trace", [str(Path(pdf).resolve())])
    spec, n = raw.build(pdf, page, fills)
    spec_path = stem.with_suffix(".spec.json")
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    vrep = specmod.validate(spec, spec_path=str(spec_path))
    rep.check("spec_hop_le", vrep.status not in ("fail", "blocked"), vrep.summary().splitlines()[0])
    rep.check("co_net", n["entity"] > 0, "trang không có path vector (PDF scan? dùng image_to_dwg.py)")
    if n["chu"] == 0:
        rep.check("chu", False, "không có chữ đọc được (chữ thành nét hoặc ảnh)", "canh_bao")
    if n["bo_qua_to"]:
        rep.check("vung_to", False, f"bỏ {n['bo_qua_to']} path chỉ tô (thêm --vung-to để giữ thành hatch SOLID)",
                  "thong_tin")
    rep.metrics.update({"che_do": "tho", "trang": page, "thong_ke": n, "spec": str(spec_path)})
    if vrep.status in ("fail", "blocked") or not spec["entities"]:
        return _finish(rep, report_path, t0)
    drep = draw_spec.run(str(spec_path), str(out), backend=backend, version=version, preview=True)
    for c in drep.checks:
        if not c["ok"]:
            rep.check("ve:" + c["name"], False, c["detail"], c["level"])
    rep.metrics.update({"file_ra": str(out), "xem_truoc": drep.metrics.get("xem_truoc")})
    from image import preflight
    img, _, _ = preflight.load(pdf, page, dpi)
    mm_px = 25.4 / dpi
    box = (0, 0, img.shape[1], img.shape[0])
    geo = {"entities": [e for e in spec["entities"] if e["type"] != "text"]}
    cad = trace_tu_do.rasterize(geo, img.shape, box, mm_px, thick=max(1, int(round(0.3 / mm_px))))
    valid = 255 - raw.text_mask(pdf, page, dpi, img.shape)          # chữ: không chấm ở cả hai phía
    m = compare.compare(img, cad, valid, 1 / mm_px,
                        out_dir=str(out.parent) if overlay else None, stem=out.stem)
    rep.metrics["chong_hinh"] = m
    if "cad_den_nguon" in m:
        p95 = m["cad_den_nguon"]["p95_mm"]
        lim = compare.limit_mm(0.5, 1 / mm_px)
        rep.check("chong_hinh:lech_p95", p95 <= lim + 1e-9, f"95 % nét dựng cách nét PDF ≤ {p95} mm "
                  f"(ngưỡng {round(lim, 4)})", "can_duyet")
        cov = m["do_phu_nguon"]["0.5mm"]
        rep.check("chong_hinh:do_phu", cov >= 0.9, f"{cov * 100:.1f} % mực PDF có nét dựng trong 0,5 mm (chữ không "
                  "tính vào nét)", "canh_bao")
    rep.assumptions.append("Chế độ thô: tọa độ là mm tờ giấy (tỷ lệ 1:1 tờ), không phải kích thước vật thể; "
                           "không có DIMENSION, hình chiếu, khung tên ngữ nghĩa.")
    return _finish(rep, report_path, t0)


def _finish(rep, report_path, t0):
    rep.metrics["thoi_gian_s"] = round(time.time() - t0, 2)
    if report_path:
        rep.write(report_path)
    return rep


def _manifest(out, src, rep, report):
    from lib.report import manifest
    o = Path(out)
    stem = o.with_suffix("")
    manifest(Path(str(stem) + ".manifest.json"), [report] if Path(report).is_file() else [rep],
             {"nguon": src, "spec": rep.metrics.get("spec"), "ban_ve": rep.metrics.get("file_ra"),
              "chong_hinh": str(stem) + ".chong_hinh.png", "xem_truoc": rep.metrics.get("xem_truoc"),
              "bao_cao": report}, units="mm")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Dựng DWG/DXF chuẩn TCVN từ một trang PDF vector.")
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--page", type=int, required=True, help="Số trang, đếm từ 1")
    ap.add_argument("--out", required=True, help=".dxf, .dwg, hoặc .json khi --spec-only")
    ap.add_argument("--meta", help="JSON khai báo/ghi đè khung tên: ty_le, ky_hieu, ten, vat_lieu, loai…")
    ap.add_argument("--ty-le", help="Tỷ lệ chính của bản vẽ (vd 1:2), ghi đè khung tên")
    ap.add_argument("--backend", choices=["dxf", "com"], default="dxf")
    ap.add_argument("--version", help="Phiên bản AutoCAD trong config (vd 2027)")
    ap.add_argument("--spec-only", action="store_true", help="Chỉ sinh spec, không vẽ")
    ap.add_argument("--no-overlay", action="store_true", help="Không xuất ảnh chồng hình PNG")
    ap.add_argument("--khung", choices=["pdf", "mau"], default="pdf",
                    help="pdf: giữ nét khung/khung tên của PDF (mặc định); mau: thay bằng block khung mẫu cơ quan có "
                         "thuộc tính, điền từ khung tên đọc được")
    ap.add_argument("--khong-kiem-dwg", action="store_true",
                    help="Đích .dwg: bỏ bước mở lại DWG trong AutoCAD để kiểm entity và chữ số kích thước")
    ap.add_argument("--report")
    ap.add_argument("--che-do", choices=["pdfparse", "tho"], default="pdfparse",
                    help="pdfparse: bản vẽ cơ khí (hình chiếu, DIMENSION, khung tên); tho: mọi path theo mm tờ giấy")
    ap.add_argument("--vung-to", action="store_true", help="tho: giữ path chỉ tô thành hatch SOLID")
    a = ap.parse_args(argv)
    if a.che_do == "tho":
        report = a.report or str(Path(a.out).with_suffix("")) + ".bao_cao.json"
        rep = run_tho(a.pdf, a.page, a.out, a.vung_to, a.backend, a.version, report, not a.no_overlay)
        _manifest(a.out, a.pdf, rep, report)
        print(rep.summary())
        print("Báo cáo:", report)
        return 0 if rep.status in ("pass", "pass_with_warnings", "needs_review") else 1
    meta = json.loads(Path(a.meta).read_text(encoding="utf-8")) if a.meta else None
    k0 = None
    if a.ty_le:
        from pdf.common import parse_scale
        k0 = parse_scale(a.ty_le)
        if not k0:
            raise SystemExit(f"Tỷ lệ không hợp lệ: {a.ty_le}")
    report = a.report or str(Path(a.out).with_suffix("")) + ".bao_cao.json"
    rep = run(a.pdf, a.page, a.out, meta, k0, a.backend, a.version, a.spec_only, not a.no_overlay, report,
              not a.khong_kiem_dwg, a.khung == "mau")
    _manifest(a.out, a.pdf, rep, report)
    print(rep.summary())
    print("Báo cáo:", report)
    return 0 if rep.status in ("pass", "pass_with_warnings", "needs_review") else 1


if __name__ == "__main__":
    raise SystemExit(main())
