# -*- coding: utf-8 -*-
"""W2 – dựng DWG/DXF từ ảnh/scan bản vẽ (PNG/JPG/TIFF hoặc trang PDF scan).

Trình tự: preflight (chất lượng, khung, khổ giấy, nắn phối cảnh) → vector hóa nét → spec stv.dwg/1.0 (profile
visual-trace) → draw_spec → chồng hình raster. Chữ KHÔNG tự OCR: script cắt từng vùng chữ ra ảnh, agent đọc rồi ghi
chu.json ({"T001": "Ø20", "T002": {"text": "1:2", "evidence": "known"}}) và chạy lại với --chu.

  py -3.14 -X utf8 scripts/image_to_dwg.py --anh scan.png --out outputs/scan.dxf [--kho A3] [--ty-le 1:2]
        [--chu chu.json] [--khung mau] [--trang 3 (PDF)] [--px-mm 10]
Kích thước suy từ ảnh luôn là 'scaled' (theo khổ giấy chuẩn). Không khẳng định độ chính xác vật lý từ pixel."""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402

import draw_spec  # noqa: E402
from image import preflight, to_spec, trace, verify  # noqa: E402
from lib import khung, spec as specmod  # noqa: E402
from lib.report import Report  # noqa: E402


def run(src, out, kho=None, ty_le=None, texts=None, khung_mau=False, page=1, px_mm=10.0, report_path=None,
        backend="dxf", version=None):
    t0 = time.time()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.with_suffix("")
    rep = Report("stv.image_to_dwg", "visual-trace", [str(Path(src).resolve())])
    img, dpi, desc = preflight.load(src, page)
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
    a = ap.parse_args(argv)
    report = a.report or str(Path(a.out).with_suffix("")) + ".bao_cao.json"
    rep = run(a.anh, a.out, a.kho, a.ty_le, to_spec.read_texts(a.chu), a.khung == "mau", a.trang, a.px_mm, report,
              a.backend, a.version)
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
