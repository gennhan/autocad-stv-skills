# -*- coding: utf-8 -*-
"""Chạy nhiều lệnh của skill trong MỘT tiến trình và MỘT phiên AutoCAD dùng chung.

Mỗi lệnh qua AutoCAD chạy riêng mất ~13 s chỉ để khởi động và đóng AutoCAD (đo 10/12/2026: DispatchEx 9,6 s, đóng
2,6 s; vẽ 200 LINE chỉ 0,24 s). Chạy lô: AutoCAD mở một lần, khi lệnh đầu tiên cần, và đóng khi hết lô; thư viện
Python (ezdxf, OpenCV, PyMuPDF) cũng chỉ nạp một lần.

  py -3.14 -X utf8 scripts/chay_lo.py --lenh lo.txt [--report lo.bao_cao.json] [--dung-khi-loi]

lo.txt: mỗi dòng một lệnh, viết như gọi script (bỏ "py -3.14 scripts/" và đuôi .py), dòng '#' là ghi chú:
  draw_spec --spec bv.json --out bv.dwg --backend com --report bv.bao_cao.json
  inspect_dwg --dwg bv.dwg --kho-giay A3 --report bv.inspect.json
  dwg_copy --src bv.dwg --out bv_sao.dwg
Đường dẫn tương đối tính từ thư mục chứa lo.txt. Mã thoát của lô: 0 khi mọi lệnh thoát 0 (hoặc thoát theo
--cho-phep-ma), 1 nếu có lệnh lỗi."""
import argparse
import contextlib
import importlib
import os
import shlex
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lib import acad_link  # noqa: E402
from lib.report import Report  # noqa: E402

ALIAS = {"validate_spec": "lib.spec"}         # script mỏng chỉ gọi main() của module khác


def parse(path):
    steps = []
    for no, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = shlex.split(line, posix=True)
        name = parts[0].removesuffix(".py").replace("scripts/", "").replace("scripts\\", "")
        steps.append((no, name, parts[1:]))
    return steps


def run_step(name, argv):
    """Gọi main(argv) của script trong cùng tiến trình. Trả mã thoát."""
    mod = importlib.import_module(ALIAS.get(name, name))
    if not hasattr(mod, "main"):
        raise SystemExit(f"script '{name}' không có main(argv)")
    try:
        rc = mod.main(argv)
    except SystemExit as exc:                 # argparse, hoặc script tự raise SystemExit
        rc = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    return int(rc or 0)


def run(lenh, report=None, stop_on_error=False, allow=(0,), autocad=True):
    steps = parse(lenh)
    rep = Report("stv.chay_lo", inputs=[lenh])
    base = Path(lenh).resolve().parent
    cwd = os.getcwd()
    t_all = time.perf_counter()
    rows = []
    ctx = acad_link.dung_chung() if autocad else contextlib.nullcontext()
    os.chdir(base)
    try:
        with ctx:
            for no, name, argv in steps:
                t0 = time.perf_counter()
                try:
                    rc = run_step(name, argv)
                    err = ""
                except Exception as exc:          # một lệnh lỗi không được làm mất kết quả các lệnh khác
                    rc, err = 1, f"{type(exc).__name__}: {exc}"
                dt = round(time.perf_counter() - t0, 2)
                ok = rc in allow
                rows.append({"dong": no, "lenh": name, "ma_thoat": rc, "giay": dt, "loi": err})
                rep.check(f"dong{no}:{name}", ok, f"thoát {rc} sau {dt} s" + (f" – {err}" if err else ""), "loi")
                print(f"[lô] dòng {no} {name}: thoát {rc} ({dt} s){' – ' + err if err else ''}", flush=True)
                if not ok and stop_on_error:
                    break
    finally:
        os.chdir(cwd)
    rep.metrics.update({"so_lenh": len(steps), "da_chay": len(rows), "lenh": rows,
                        "tong_giay": round(time.perf_counter() - t_all, 2), "dung_chung_autocad": autocad})
    if report:
        rep.write(report)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description="Chạy nhiều lệnh của skill trong một phiên AutoCAD dùng chung.")
    ap.add_argument("--lenh", required=True, help="File lệnh: mỗi dòng '<script> <tham số…>'")
    ap.add_argument("--report")
    ap.add_argument("--dung-khi-loi", action="store_true", help="Dừng ở lệnh lỗi đầu tiên")
    ap.add_argument("--cho-phep-ma", default="0", help="Mã thoát coi là đạt, vd 0,1 (lệnh kiểm có thể trả 1 khi fail)")
    ap.add_argument("--khong-dung-chung", action="store_true", help="Mỗi lệnh tự mở AutoCAD như chạy riêng")
    a = ap.parse_args(argv)
    rep = run(a.lenh, a.report, a.dung_khi_loi, tuple(int(x) for x in a.cho_phep_ma.split(",")),
              autocad=not a.khong_dung_chung)
    print(rep.summary().splitlines()[0], f"– {rep.metrics['da_chay']}/{rep.metrics['so_lenh']} lệnh, "
          f"{rep.metrics['tong_giay']} s")
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
