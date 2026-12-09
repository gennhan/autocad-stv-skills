# -*- coding: utf-8 -*-
"""Kiểm ảnh/scan đầu vào trước khi dựng CAD (chỉ đọc): đọc được, hash, xoay EXIF, cạnh ngắn, tương phản, độ nét,
giống tờ giấy, khung bản vẽ, mốc hiệu chuẩn theo profile.

  py -3.14 -X utf8 scripts/kiem_anh.py --anh scan.jpg [--profile general] [--don-vi mm] [--neo neo.json]
        [--canh-ngan-min 700] [--report r.json]
strict-dimensioned thiếu đơn vị hoặc mốc → blocked. Mốc phải đo được và nhất quán với nhau (tỷ lệ px/đơn vị lệch
≤ --dung-sai-moc, mặc định 2 %); có dpi và --ty-le thì tỷ lệ suy từ mốc phải khớp – sai ở strict là blocked.
Kế thừa preflight_image_redraw của repo tham khảo (NOTICE.md)."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from image import preflight  # noqa: E402
from lib.report import Report  # noqa: E402
from lib.spec import PROFILES  # noqa: E402


def run(src, profile="general", units=None, anchors=None, min_edge=700, page=1, report=None, ty_le=None,
        anchor_tol=0.02):
    rep = Report("stv.kiem_anh", profile, [src])
    try:
        img, dpi, desc = preflight.load(src, page)
    except Exception as exc:
        rep.check("anh_doc_duoc", False, f"không đọc được ảnh: {exc}")
        return _done(rep, report)
    a = json.loads(Path(anchors).read_text(encoding="utf-8")) if anchors else None
    preflight.gate(rep, img, profile, units, a, min_edge, src, dpi, ty_le, anchor_tol)
    fr = preflight.find_frame(preflight.binarize(img))
    rep.check("khung", fr is not None, "không thấy khung bản vẽ (tứ giác lớn): W2 cần --kho hoặc dùng --che-do tu-do",
              "canh_bao")
    rep.metrics.update({"nguon": desc, "dpi": dpi, "goc_khung_px": fr.tolist() if fr is not None else None})
    return _done(rep, report)


def _done(rep, report):
    if report:
        rep.write(report)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description="Kiểm ảnh/scan đầu vào trước khi dựng CAD.")
    ap.add_argument("--anh", required=True)
    ap.add_argument("--trang", type=int, default=1)
    ap.add_argument("--profile", choices=[p for p in PROFILES if p != "thiet-ke"], default="general")
    ap.add_argument("--don-vi", help="mm, cm, m, in, ft, unitless (không khai = unknown)")
    ap.add_argument("--neo", help="JSON mốc hiệu chuẩn / điểm neo")
    ap.add_argument("--canh-ngan-min", type=int, default=700)
    ap.add_argument("--ty-le", help="Tỷ lệ bản vẽ khai (vd 1:2) – đối chiếu với tỷ lệ suy từ mốc khi ảnh có dpi")
    ap.add_argument("--dung-sai-moc", type=float, default=0.02, help="Lệch tương đối cho phép giữa các mốc (0,02 = 2 %%)")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    rep = run(a.anh, a.profile, a.don_vi, a.neo, a.canh_ngan_min, a.trang, a.report, a.ty_le, a.dung_sai_moc)
    print(rep.summary())
    print(json.dumps(rep.metrics.get("preflight", {}), ensure_ascii=False))
    return 3 if rep.status == "blocked" else (1 if rep.status == "fail" else 0)


if __name__ == "__main__":
    raise SystemExit(main())
