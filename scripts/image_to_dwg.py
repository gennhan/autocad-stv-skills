# -*- coding: utf-8 -*-
"""W2 – dựng DWG/DXF từ ảnh/scan bản vẽ (PNG/JPG/TIFF hoặc trang PDF scan).

Trình tự: preflight (chất lượng, khung, khổ giấy, nắn phối cảnh) → vector hóa nét → spec stv.dwg/1.0 (profile
visual-trace) → draw_spec → chồng hình raster. Chữ KHÔNG tự OCR: script cắt từng vùng chữ ra ảnh, agent đọc rồi ghi
chu.json ({"T001": "Ø20", "T002": {"text": "1:2", "evidence": "known"}}) và chạy lại với --chu. Vùng không phải chữ
(đường dẫn, mũi tên, ký hiệu bị nhận nhầm): ghi "" → mực trả lại cho bước đồ nét; vết bẩn cần bỏ: {"bo": true}.

  py -3.14 -X utf8 scripts/image_to_dwg.py --anh scan.png --out outputs/scan.dxf [--kho A3] [--ty-le 1:2]
        [--chu chu.json] [--khung mau] [--trang 3 (PDF)] [--px-mm 10]
  py -3.14 -X utf8 scripts/image_to_dwg.py --anh chup_man_hinh.png --out ra.dxf --che-do tu-do [--mm-px 0.1]
        [--cuc-tinh auto|sang|toi] [--khong-duong-tron]   # ảnh bất kỳ, không cần khung (đồ nét, unitless)
Cửa kiểm đầu vào: --profile (strict-dimensioned cần --don-vi và --neo, thiếu thì blocked), --canh-ngan-min.
Kích thước suy từ ảnh luôn là 'scaled' (theo khổ giấy chuẩn). Không khẳng định độ chính xác vật lý từ pixel."""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402

import draw_spec  # noqa: E402
from image import compare, preflight, to_spec, trace, trace_tu_do, verify  # noqa: E402
from lib import khung, spec as specmod  # noqa: E402
from lib.report import Report  # noqa: E402


def run(src, out, kho=None, ty_le=None, texts=None, khung_mau=False, page=1, px_mm=10.0, report_path=None,
        backend="dxf", version=None, profile="visual-trace", units=None, anchors=None, min_edge=700):
    t0 = time.time()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.with_suffix("")
    rep = Report("stv.image_to_dwg", profile, [str(Path(src).resolve())])
    img, dpi, desc = preflight.load(src, page)
    a = json.loads(Path(anchors).read_text(encoding="utf-8")) if anchors else None
    preflight.gate(rep, img, profile, units, a, min_edge, src)
    if rep.status == "blocked":
        rep.next_actions.append("Khai đơn vị (--don-vi) và mốc hiệu chuẩn (--neo), hoặc chọn profile visual-trace.")
        if report_path:
            rep.write(report_path)
        return rep
    q = preflight.quality(img)
    prep = preflight.rectify(img, kho, px_mm)
    prep["nguon"], prep["ten"] = desc, Path(src).stem
    W, H = prep["giay"]
    le = khung.data()["kho_giay"]["le"]
    frame = (le["trai"], le["tren"], W - le["phai"], H - le["duoi"]) if prep["khung_trong"] else None
    title = (W - le["phai"] - 185, H - le["duoi"] - 55, W - le["phai"], H - le["duoi"]) if frame else None
    cv2.imwrite(str(stem) + ".nan.png", prep["anh"])
    traced = trace.trace(prep["muc"], prep["s"], frame, title)
    regions = to_spec.crop_regions(prep["anh"], traced["text_regions"], prep["s"], str(stem) + "_chu")
    nt = _not_text(regions, texts)
    if nt:
        # lượt 2: vùng agent ghi "" không phải chữ → đồ lại nét trong đó (giữ danh sách vùng/mã T… của lượt 1)
        traced = trace.trace(prep["muc"], prep["s"], frame, title, not_text=[tuple(r["bbox_mm"]) for r in nt])
        rep.check("khong_phai_chu", True, f"{len(nt)} vùng ghi \"\" ({', '.join(r['id'] for r in nt)}) được đồ lại "
                  "thành nét vẽ", "thong_tin")
    Path(str(stem) + ".vung_chu.json").write_text(json.dumps(regions, ensure_ascii=False, indent=1), encoding="utf-8")
    k = 1.0
    if ty_le:
        from pdf.common import parse_scale
        k = parse_scale(ty_le) or 1.0
    km = None
    if khung_mau:
        if not frame:
            rep.warn("khung_mau", "không thấy khung trong ảnh – giữ nét khung đã vẽ")
        else:
            km = {"kho": prep["kho"], "mau": "TK", "goc": [0.0, 0.0], "mac_dinh": False,
                  "thuoc_tinh": {"TY_LE": ty_le} if ty_le else {}, "o_khung_ten": title}
    spec, notes = to_spec.build(traced, prep, k, texts, regions, km)
    spec_path = Path(str(stem) + ".spec.json")
    spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    vrep = specmod.validate(spec, spec_path=str(spec_path))
    rep.check("spec_hop_le", vrep.status not in ("fail", "blocked"), vrep.summary().splitlines()[0])
    # chất lượng / hiệu chuẩn
    for w in prep["canh_bao"]:
        rep.warn("anh", w)
    if not ty_le:
        rep.check("ty_le", False, "chưa khai tỷ lệ bản vẽ (--ty-le, đọc ở khung tên): vẽ theo mm giấy (1:1)",
                  "can_duyet")
    for lvl, name, msg in notes:
        rep.check(name, False, msg, lvl)
    rep.assumptions.append(f"Khổ giấy: {prep['can_cu']}. Kích thước là 'scaled' theo khổ chuẩn – sai số do in/scan/"
                           "nắn không được hiệu chỉnh; không dùng làm số đo chế tạo khi chưa đối chiếu số ghi.")
    if spec["entities"]:
        drep = draw_spec.run(str(spec_path), str(out), backend=backend, version=version, preview=True)
        rep.metrics["xem_truoc"] = drep.metrics.get("xem_truoc")
        for c in drep.checks:
            if not c["ok"]:
                rep.check("ve:" + c["name"], False, c["detail"], c["level"])
    excl = _text_mask(prep, traced)
    if km:                                   # khung + khung tên đã thay bằng block mẫu: không chấm vùng đó
        s_ = prep["s"]
        t = max(3, int(1.2 * s_))
        fx0, fy0, fx1, fy1 = [int(round(v * s_)) for v in frame]
        cv2.rectangle(excl, (fx0, fy0), (fx1, fy1), 255, t)
        tx0, ty0, tx1, ty1 = [int(round(v * s_)) for v in title]
        excl[max(0, ty0 - t):ty1 + t, max(0, tx0 - t):tx1 + t] = 255
    vm = verify.compare(spec, prep, prep["muc"], overlay_png=str(stem) + ".chong_hinh.png", exclude=excl)
    for name, key in (("do_phu", "do_phu_muc_boi_net_ve"), ("do_dung", "do_dung_net_ve_tren_muc")):
        r = vm[key]
        rep.check("chong_hinh:" + name, r >= 0.95, f"{r * 100:.1f} % trong {vm['dung_sai_mm']} mm (ngưỡng 95 %)",
                  "canh_bao" if r >= 0.85 else "can_duyet")
    rep.metrics.update({"nguon": desc, "dpi": dpi, "chat_luong": q, "kho": prep["kho"], "can_cu_kho": prep["can_cu"],
                        "do_phan_giai_goc_px_mm": prep["do_phan_giai_goc_px_mm"], "vector_hoa": traced["stats"],
                        "so_vung_chu": len(regions), "chong_hinh": vm, "spec": str(spec_path),
                        "vung_chu": str(stem) + ".vung_chu.json", "file_ra": str(out) if spec["entities"] else None,
                        "thoi_gian_s": round(time.time() - t0, 1)})
    if report_path:
        rep.write(report_path)
    return rep


def run_tu_do(src, out, page=1, mm_px=None, polarity="auto", circles=True, contours=True, report_path=None,
               backend="dxf", version=None, profile="visual-trace", units=None, anchors=None, min_edge=700,
               threshold=None):
    """Chế độ tự do: đồ nét ảnh bất kỳ (không khung, không khổ giấy). Tọa độ px × mm_px hoặc unitless."""
    t0 = time.time()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.with_suffix("")
    rep = Report("stv.image_to_dwg", profile, [str(Path(src).resolve())])
    img, dpi, desc = preflight.load(src, page)
    a = json.loads(Path(anchors).read_text(encoding="utf-8")) if anchors else None
    preflight.gate(rep, img, profile, units or ("mm" if mm_px else "unitless"), a, min_edge, src)
    if rep.status == "blocked":
        if report_path:
            rep.write(report_path)
        return rep
    mask, pol = trace_tu_do.ink_mask(img, polarity, threshold)
    box = trace_tu_do.crop_box(mask)
    tr = trace_tu_do.trace(mask, circles=circles, contours=contours)
    spec = trace_tu_do.to_spec(tr, img.shape, box, mm_px, Path(src).stem)
    spec_path = Path(str(stem) + ".spec.json")
    spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    vrep = specmod.validate(spec, spec_path=str(spec_path))
    rep.check("spec_hop_le", vrep.status not in ("fail", "blocked"), vrep.summary().splitlines()[0])
    rep.check("co_net", bool(spec["entities"]), "không đồ được nét nào (kiểm --cuc-tinh, ngưỡng)")
    if not mm_px:
        rep.check("ty_le", False, "không có tỷ lệ (--mm-px): bản vẽ unitless, 1 đơn vị = 1 px – không dùng để đo",
                  "canh_bao")
    if spec["entities"]:
        drep = draw_spec.run(str(spec_path), str(out), backend=backend, version=version, preview=True)
        for c in drep.checks:
            if not c["ok"]:
                rep.check("ve:" + c["name"], False, c["detail"], c["level"])
        rep.metrics["xem_truoc"] = drep.metrics.get("xem_truoc")
    cad = trace_tu_do.rasterize(spec, img.shape, box, mm_px)
    gray = img if pol == "toi" else 255 - img           # so trên nền sáng
    valid = np.zeros(img.shape[:2], np.uint8)
    valid[box[1]:box[3], box[0]:box[2]] = 255
    m = compare.compare(gray, cad, valid, None, out_dir=str(out.parent), stem=out.stem)
    cov = m.get("do_phu_nguon", {}).get("5px", 0.0)
    rep.check("chong_hinh:do_phu", cov >= 0.9, f"{cov * 100:.1f} % mực ảnh có nét vẽ trong 5 px (ngưỡng 90 %)",
              "canh_bao" if cov >= 0.75 else "can_duyet")
    rep.assumptions.append("Đồ nét tự do: hình học là ước lượng từ pixel (evidence 'scaled' khi có --mm-px, "
                           "'inferred' khi unitless); chữ, kích thước không được dựng.")
    rep.metrics.update({"che_do": "tu-do", "nguon": desc, "cuc_tinh": pol, "vung_cat_px": [int(v) for v in box],
                        "vector_hoa": tr["stats"], "chong_hinh": m, "spec": str(spec_path),
                        "file_ra": str(out) if spec["entities"] else None, "thoi_gian_s": round(time.time() - t0, 1)})
    if report_path:
        rep.write(report_path)
    return rep


def _not_text(regions, texts):
    """Vùng agent ghi rỗng ("" hoặc {"text": ""}) – không phải chữ, trả lại cho đồ nét. {"bo": true}: bỏ hẳn."""
    out = []
    for r in regions:
        v = (texts or {}).get(r["id"], None)
        if v is None or (isinstance(v, dict) and v.get("bo")):
            continue
        txt = v if isinstance(v, str) else v.get("text", "")
        if not str(txt).strip():
            out.append(r)
    return out


def _text_mask(prep, traced):
    import numpy as np
    m = np.zeros_like(prep["muc"])
    s = prep["s"]
    for x0, y0, x1, y1, _ in traced["text_regions"]:
        m[int(y0 * s):int(y1 * s) + 1, int(x0 * s):int(x1 * s) + 1] = 255
    return m


def main(argv=None):
    ap = argparse.ArgumentParser(description="Dựng DWG/DXF từ ảnh/scan bản vẽ (W2).")
    ap.add_argument("--anh", required=True, help="PNG/JPG/TIFF hoặc PDF scan")
    ap.add_argument("--out", required=True, help=".dxf hoặc .dwg")
    ap.add_argument("--trang", type=int, default=1, help="Trang (khi --anh là PDF)")
    ap.add_argument("--kho", choices=["A0", "A1", "A2", "A3", "A4"], help="Ép khổ giấy")
    ap.add_argument("--ty-le", help="Tỷ lệ bản vẽ đọc ở khung tên (vd 1:2)")
    ap.add_argument("--chu", help="JSON chữ đã đọc từ ảnh cắt: {id: chữ | {text, evidence}}")
    ap.add_argument("--khung", choices=["anh", "mau"], default="anh",
                    help="anh: giữ nét khung vẽ lại từ ảnh; mau: thay bằng block khung mẫu cơ quan")
    ap.add_argument("--px-mm", type=float, default=10.0, help="Độ phân giải ảnh nắn (px/mm)")
    ap.add_argument("--backend", choices=["dxf", "com"], default="dxf")
    ap.add_argument("--version")
    ap.add_argument("--report")
    ap.add_argument("--che-do", choices=["ban-ve", "tu-do"], default="ban-ve",
                    help="ban-ve: tờ bản vẽ có khung (nắn, khổ giấy, vùng chữ); tu-do: ảnh bất kỳ, chỉ đồ nét")
    ap.add_argument("--mm-px", type=float, help="tu-do: mm trên 1 px (không khai = unitless)")
    ap.add_argument("--cuc-tinh", choices=["auto", "toi", "sang"], default="auto",
                    help="tu-do: toi = nét tối nền sáng; sang = nét sáng nền tối (ảnh chụp màn hình CAD)")
    ap.add_argument("--nguong", type=int, help="tu-do: ngưỡng mức xám cố định (mặc định Otsu)")
    ap.add_argument("--khong-duong-tron", action="store_true",
                    help="tu-do: không dò đường tròn (mặc định có dò; ứng viên là nét chữ bị loại)")
    ap.add_argument("--duong-tron", action="store_true", help=argparse.SUPPRESS)   # cờ cũ, nay là mặc định
    ap.add_argument("--khong-contour", action="store_true", help="tu-do: không đồ đường viền tự do")
    ap.add_argument("--profile", default="visual-trace",
                    choices=["visual-trace", "general", "hybrid", "strict-dimensioned", "geometry-only"])
    ap.add_argument("--don-vi", help="Đơn vị vật lý khai báo (cửa kiểm strict-dimensioned)")
    ap.add_argument("--neo", help="JSON mốc hiệu chuẩn (cửa kiểm strict-dimensioned/hybrid)")
    ap.add_argument("--canh-ngan-min", type=int, default=700)
    a = ap.parse_args(argv)
    report = a.report or str(Path(a.out).with_suffix("")) + ".bao_cao.json"
    if a.che_do == "tu-do":
        rep = run_tu_do(a.anh, a.out, a.trang, a.mm_px, a.cuc_tinh, not a.khong_duong_tron, not a.khong_contour,
                        report, a.backend, a.version, a.profile, a.don_vi, a.neo, a.canh_ngan_min, a.nguong)
        print(rep.summary())
        print(json.dumps({k: rep.metrics.get(k) for k in ("cuc_tinh", "vung_cat_px", "vector_hoa")}, ensure_ascii=False))
        print("Báo cáo:", report)
        return 0 if rep.status not in ("fail", "blocked") else 1
    rep = run(a.anh, a.out, a.kho, a.ty_le, to_spec.read_texts(a.chu), a.khung == "mau", a.trang, a.px_mm, report,
              a.backend, a.version, a.profile, a.don_vi, a.neo, a.canh_ngan_min)
    if rep.status == "blocked":
        print(rep.summary())
        return 1
    from lib.report import manifest
    stem = str(Path(a.out).with_suffix(""))
    manifest(stem + ".manifest.json", [report], {
        "nguon": a.anh, "spec": rep.metrics.get("spec"), "ban_ve": rep.metrics.get("file_ra"),
        "anh_nan": stem + ".nan.png", "chong_hinh": stem + ".chong_hinh.png", "xem_truoc": rep.metrics.get("xem_truoc"),
        "vung_chu": rep.metrics.get("vung_chu"), "bao_cao": report}, units="mm")
    print(rep.summary())
    print(json.dumps({k: rep.metrics[k] for k in ("kho", "can_cu_kho", "vector_hoa", "so_vung_chu", "chong_hinh")},
                     ensure_ascii=False, default=str))
    print("Báo cáo:", report)
    return 0 if rep.status != "fail" else 1


if __name__ == "__main__":
    raise SystemExit(main())
