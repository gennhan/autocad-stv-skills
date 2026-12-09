# -*- coding: utf-8 -*-
"""Chồng hình nguồn (ảnh chụp/scan/trang PDF) ↔ bản vẽ CAD (DXF/DWG hoặc ảnh PNG đã xuất), đăng ký bằng điểm neo.

  py -3.14 -X utf8 scripts/so_chong_hinh.py --nguon anh.jpg --cad ra.dxf --out-dir so_sanh [--neo neo.json]
  py -3.14 -X utf8 scripts/so_chong_hinh.py --nguon bv.pdf --trang 3 --cad ra.dwg --out-dir so_sanh

neo.json: {"source_points": [[x, y] ×≥4], "cad_points": [[x, y] ×≥4]} hoặc {"views": [{"id", "source_roi":
[trái, trên, phải, dưới], "source_points", "cad_points"}, …]} – mỗi view có tỷ lệ/phối cảnh riêng một homography.
source_points là pixel ảnh nguồn (gốc trên-trái). cad_points là tọa độ BẢN VẼ (mm model) khi --cad là DXF/DWG,
là pixel khi --cad là ảnh (hoặc ghi "cad_points_don_vi": "px"). Không có --neo: tự lấy 4 góc khung trên hai ảnh.

Kết quả chỉ chứng minh hình dạng (thiếu/thừa/lệch nét), không chứng minh kích thước thật."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from image import compare, preflight  # noqa: E402
from lib import dwg_doc, preview  # noqa: E402
from lib.report import Report  # noqa: E402

CAD_SUFFIX = (".dxf", ".dwg")


def run(src, cad, out_dir, anchors=None, page=1, dpi=200, thr_mm=(0.25, 0.5, 1.0), report=None, version=None,
        p95_max_mm=0.5, cover_min=0.9):
    rep = Report("stv.so_chong_hinh", "visual-trace", [src, cad])
    img, sdpi, desc = preflight.load(src, page, dpi)
    to_px, cad_info = None, {}
    if Path(cad).suffix.lower() in CAD_SUFFIX:
        doc, _ = dwg_doc.load(cad, None, version)
        cad_img, to_px, cad_info = preview.render_array(doc, dpi)
        cad_px_mm = cad_info["px_mm"]
    else:
        cad_img = cv2.imdecode(np.fromfile(str(cad), np.uint8), cv2.IMREAD_GRAYSCALE)
        cad_px_mm = None
    a = json.loads(Path(anchors).read_text(encoding="utf-8")) if anchors else None
    if a is None:
        a = compare.auto_anchors(img, cad_img)
        if a is None:
            rep.check("diem_neo", False, "không có --neo và không dò được khung trên cả hai ảnh: cần điểm neo", "chan")
            return _done(rep, report)
        a["cad_points_don_vi"] = "px"
        rep.check("diem_neo", True, a["nguon"], "thong_tin")
    else:
        n = sum(len(v["source_points"]) for v in (a.get("views") or [a]))
        rep.check("diem_neo", n >= 4, f"{n} điểm neo do người dùng cung cấp", "chan")
    try:
        reg, mask, views = compare.register(img, cad_img, a, to_px)
    except ValueError as exc:
        rep.check("dang_ky", False, str(exc), "chan")
        return _done(rep, report)
    for v in views:
        rep.check(f"neo:{v['id']}", v["sai_so_neo_px"] <= 3.0,
                  f"sai số điểm neo {v['sai_so_neo_px']} px ({v['inlier']}/{v['so_diem']} inlier)", "can_duyet")
    px_mm = None
    if cad_px_mm:
        # mm giấy của bản vẽ CAD ↔ px nguồn: px CAD/mm × (px nguồn / px CAD) của view đầu
        px_mm = cad_px_mm * views[0]["ty_le_px_nguon_tren_px_cad"]
    m = compare.compare(img, reg, mask, px_mm, thr_mm, out_dir=out_dir, stem=Path(cad).stem)
    m.update({"nguon": desc, "views": views, "cad": cad_info})
    rep.metrics = m
    if "cad_den_nguon" in m:
        key = "p95_mm" if px_mm else "p95_px"
        lim = compare.limit_mm(p95_max_mm, px_mm) if px_mm else 5.0
        p95 = m["cad_den_nguon"][key]
        note = f", nâng từ {p95_max_mm} vì 1 px nguồn = {1 / px_mm:.3f} mm" if px_mm and lim > p95_max_mm else ""
        rep.check("lech_net_p95", p95 <= lim + 1e-9,
                  f"95 % nét CAD cách mực nguồn ≤ {p95} {key[4:]} (ngưỡng {round(lim, 4)}{note})", "can_duyet")
    else:
        rep.check("co_net_cad", False, "không có nét CAD trong vùng đăng ký", "loi")
    if "do_phu_nguon" in m:
        name = list(m["do_phu_nguon"])[len(m["do_phu_nguon"]) // 2]
        cov = m["do_phu_nguon"][name]
        raised = name in m.get("nguong_nang", {}).get("nguong", [])
        within = f"{name} (nâng lên 1 px = {m['nguong_nang']['san_mm']} mm)" if raised else name
        rep.check("do_phu_nguon", cov >= cover_min, f"{cov * 100:.1f} % mực nguồn có nét CAD trong {within} "
                  f"(ngưỡng {cover_min * 100:.0f} %; chữ chưa dựng và nhiễu ảnh làm giảm số này)", "can_duyet")
    if "nguong_nang" in m:
        rep.check("nguong_duoi_1px", False, f"ảnh nguồn thô: ngưỡng {', '.join(m['nguong_nang']['nguong'])} "
                  f"< 1 px nguồn, đã nâng lên {m['nguong_nang']['san_mm']} mm – chồng hình không phân biệt "
                  "được sai lệch nhỏ hơn mức này", "thong_tin")
    rep.assumptions.append("Chồng hình chỉ đánh giá hình dạng; không chứng minh kích thước, đơn vị, dung sai.")
    return _done(rep, report)


def _done(rep, report):
    if report:
        rep.write(report)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description="Chồng hình nguồn ↔ CAD có điểm neo.")
    ap.add_argument("--nguon", required=True, help="Ảnh PNG/JPG/TIFF hoặc PDF")
    ap.add_argument("--trang", type=int, default=1, help="Trang PDF (từ 1)")
    ap.add_argument("--cad", required=True, help=".dxf/.dwg hoặc ảnh PNG của bản vẽ")
    ap.add_argument("--neo", help="JSON điểm neo")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--nguong-mm", default="0.25,0.5,1", help="Ngưỡng khoảng cách (mm giấy)")
    ap.add_argument("--report")
    ap.add_argument("--version")
    a = ap.parse_args(argv)
    thr = tuple(float(x) for x in a.nguong_mm.split(","))
    report = a.report or str(Path(a.out_dir) / (Path(a.cad).stem + ".so_chong_hinh.json"))
    rep = run(a.nguon, a.cad, a.out_dir, a.neo, a.trang, a.dpi, thr, report, a.version)
    print(rep.summary())
    m = rep.metrics
    if "cad_den_nguon" in m:
        print("CAD → nguồn:", m["cad_den_nguon"], "· độ phủ:", m.get("do_phu_nguon"))
        print("Ảnh:", m.get("anh", {}).get("chong_hinh"))
    return 0 if rep.status in ("pass", "pass_with_warnings", "needs_review") else 1


if __name__ == "__main__":
    raise SystemExit(main())
