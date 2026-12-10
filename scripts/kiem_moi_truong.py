# -*- coding: utf-8 -*-
"""Kiểm môi trường chạy skill (chỉ đọc, không mở AutoCAD): phiên bản Python, thư viện theo requirements.txt,
submodule standards/, file data, config máy, font Arial nghiêng, AutoCAD trong config (ProgID trong registry,
acad.exe), STVPlot.

  py -3.14 -X utf8 scripts/kiem_moi_truong.py [--report r.json]
Lỗi = phần lõi không chạy được; cảnh báo = một luồng không chạy được (vd thiếu AutoCAD thì chỉ còn phần DXF)."""
import argparse
import importlib
import importlib.metadata as meta
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import config  # noqa: E402
from lib.report import Report  # noqa: E402

PY_TESTED = (3, 14)
PY_SYNTAX_OK = (3, 13)              # mã biên dịch được, chưa chạy test
# gói pip → (module import, mức khi thiếu, dùng cho)
PACKAGES = {
    "ezdxf": ("ezdxf", "loi", "đọc/ghi DXF – lõi"),
    "numpy": ("numpy", "loi", "lõi"),
    "opencv-python-headless": ("cv2", "loi", "ảnh/scan W2, chồng hình, xem trước"),
    "pillow": ("PIL", "canh_bao", "ảnh xem trước, đo chữ"),
    "pymupdf": ("pymupdf", "canh_bao", "PDF W1, xem trước PDF"),
    "pywin32": ("win32com.client", "canh_bao", "điều khiển AutoCAD qua COM"),
    "pytest": ("pytest", "thong_tin", "test offline"),
}


def _requirements():
    """{tên gói: phiên bản tối thiểu} đọc từ requirements.txt."""
    out = {}
    path = config.SKILL_ROOT / "requirements.txt"
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*([A-Za-z0-9_.-]+)\s*>=\s*([0-9.]+)", line)
        if m:
            out[m.group(1).lower()] = m.group(2)
    return out


def _ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def _installed(pkg):
    names = [pkg] + (["opencv-python", "opencv-contrib-python"] if pkg.startswith("opencv") else [])
    for n in names:
        try:
            return meta.version(n)
        except meta.PackageNotFoundError:
            continue
    return None


def _progid_registered(progid):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid + "\\CLSID"):
            return True
    except (ImportError, OSError):
        return False


def run(report=None):
    rep = Report("stv.kiem_moi_truong")
    v = sys.version_info[:3]
    vs = ".".join(map(str, v))
    if v[:2] >= PY_TESTED:
        rep.check("python", True, f"Python {vs} (đã thử {PY_TESTED[0]}.{PY_TESTED[1]})")
    elif v[:2] >= PY_SYNTAX_OK:
        rep.check("python", False, f"Python {vs}: mã biên dịch được nhưng chưa chạy test trên bản này "
                  f"(đã thử {PY_TESTED[0]}.{PY_TESTED[1]})", "canh_bao")
    else:
        rep.check("python", False, f"Python {vs}: chưa thử, có thể lỗi cú pháp (cần ≥ "
                  f"{PY_SYNTAX_OK[0]}.{PY_SYNTAX_OK[1]})", "loi")

    req, versions = _requirements(), {}
    for pkg, (mod, level, use) in PACKAGES.items():
        have = _installed(pkg)
        versions[pkg] = have
        need = req.get(pkg)
        try:
            importlib.import_module(mod)
            ok_import = True
        except Exception as exc:              # cài nhưng import lỗi (thiếu DLL…) cũng là thiếu
            ok_import, have = False, have and f"{have} (import lỗi: {exc})"
        if not ok_import:
            rep.check(f"goi:{pkg}", False, f"thiếu {pkg} ({use}): py -m pip install --user \"{pkg}>={need}\""
                      if not have else f"{pkg} {have} ({use})", level)
        elif need and _ver(have) < _ver(need):
            rep.check(f"goi:{pkg}", False, f"{pkg} {have} cũ hơn bản đã thử {need} ({use})", "canh_bao")
        else:
            rep.check(f"goi:{pkg}", True, f"{pkg} {have}")

    std = config.STANDARDS_DIR / "SKILL.md"
    rep.check("standards", std.is_file(), "submodule standards/ (STV Mechanical Standard) có mặt" if std.is_file()
              else "thiếu submodule standards/ (tài liệu tiêu chuẩn cho agent; lệnh vẫn chạy được vì trị số đã nằm ở "
                   "data/tcvn_cad.json): git submodule update --init", "canh_bao")
    for name in ("tcvn_cad.json", "khung_mau.json", "pdf_w1.json", "w3_tcvn.json", "bang_ke.json"):
        rep.check(f"data:{name}", (config.DATA_DIR / name).is_file(), f"data/{name}")
    local = config.site_local_path()
    rep.check("config_may", local.is_file(), str(local) if local.is_file() else
              f"chưa có {local} – đang dùng site.example.json (chép ra rồi sửa ProgID, đường dẫn)",
              "thong_tin")

    fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    font = fonts / config.tcvn_cad()["text_style"].get("font_file", "ariali.ttf")
    rep.check("font", font.is_file(), f"font kiểu chữ TCVN: {font}" if font.is_file() else
              f"thiếu {font}: chữ Arial nghiêng sẽ hiện bằng font thay thế", "canh_bao")

    site = config.site()
    acad, default = site["autocad"]["phien_ban"], str(site["autocad"]["phien_ban_mac_dinh"])
    found = {}
    for ver, info in acad.items():
        exe = Path(config.expand(info.get("acad_exe", "")))
        reg = _progid_registered(info["progid"])
        found[ver] = {"progid": info["progid"], "dang_ky": reg, "acad_exe": str(exe), "co_exe": exe.is_file()}
        ok = reg and exe.is_file()
        why = ("" if ok else "; ".join(s for s in (
            "" if reg else f"ProgID {info['progid']} chưa đăng ký",
            "" if exe.is_file() else f"không thấy {exe}") if s))
        rep.check(f"autocad:{ver}", ok, f"AutoCAD {ver} ({info['progid']})" + (f": {why}" if why else ""),
                  "canh_bao" if ver == default else "thong_tin")
    if not found.get(default, {}).get("co_exe"):
        rep.next_actions.append("Không có AutoCAD mặc định: vẫn dùng được kiểm spec, vẽ DXF (draw_spec backend dxf), "
                                "xem trước, chồng hình, sinh AutoLISP. Sửa phien_ban_mac_dinh trong "
                                "config/site.local.json nếu máy có bản khác.")
    lsp = Path(config.expand(site.get("stvplot", {}).get("lsp", "")))
    rep.check("stvplot", lsp.is_file(), f"STVPlot: {lsp}" if lsp.is_file() else
              f"không thấy STVPlot ({lsp}) – chỉ ảnh hưởng stvplot_run.py", "thong_tin")
    rep.metrics.update({"python": vs, "goi": versions, "autocad": found, "skill_root": str(config.SKILL_ROOT)})
    if report:
        rep.write(report)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description="Kiểm môi trường chạy AutoCAD STV Skills (chỉ đọc).")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    rep = run(a.report)
    for c in rep.checks:
        mark = "OK " if c["ok"] else {"loi": "LỖI", "canh_bao": "CB ", "thong_tin": "TT "}.get(c["level"], "?  ")
        print(f"  [{mark}] {c['name']}: {c['detail']}")
    print(rep.summary().splitlines()[0])
    for n in rep.next_actions:
        print("  → " + n)
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
