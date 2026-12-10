# -*- coding: utf-8 -*-
"""Đóng gói skill thành MỘT file chạy độc lập `autocad_stv.pyz` (cần Python 3.13+ và thư viện trong requirements.txt).

  py -3.14 scripts/dong_goi.py [--out dist/autocad_stv.pyz]
  py -3.14 autocad_stv.pyz draw_spec --spec bv.json --out bv.dxf     # gọi lệnh theo tên script
  py -3.14 autocad_stv.pyz chay_lo --lenh lo.txt                     # nhiều lệnh, một phiên AutoCAD
  py -3.14 autocad_stv.pyz                                            # liệt kê lệnh

File gồm scripts/ (kể cả lib, pdf, image), data/, config/site.example.json, requirements.txt, VERSION. Lần chạy đầu
giải nén vào %LOCALAPPDATA%/autocad_stv/<bản>-<dấu file> (lần sau dùng lại). Cấu hình máy: site.local.json đặt CẠNH
file .pyz, hoặc biến môi trường AUTOCAD_STV_CONFIG. Không gồm standards/ (tài liệu cho agent) và tài liệu references/."""
import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MAIN = r'''# -*- coding: utf-8 -*-
"""Trình chạy autocad_stv.pyz: giải nén vào thư mục đệm rồi chạy scripts/<lệnh>.py với tham số còn lại."""
import os
import runpy
import sys
import zipfile
from pathlib import Path


def _cache(pyz):
    st = pyz.stat()
    with zipfile.ZipFile(pyz) as z:
        ver = z.read("VERSION").decode("utf-8").strip()
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "autocad_stv"
        d = base / f"{ver}-{st.st_size:x}{int(st.st_mtime):x}"
        if not (d / ".xong").exists():
            z.extractall(d)
            (d / ".xong").write_text(str(pyz), encoding="utf-8")
    return d


def main():
    pyz = Path(sys.argv[0]).resolve()
    d = _cache(pyz)
    local = pyz.with_name("site.local.json")
    if local.is_file() and not os.environ.get("AUTOCAD_STV_CONFIG"):
        os.environ["AUTOCAD_STV_CONFIG"] = str(local)
    cmds = sorted(p.stem for p in (d / "scripts").glob("*.py"))
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print("AutoCAD STV Skills", (d / "VERSION").read_text(encoding="utf-8").strip(), "– lệnh:", ", ".join(cmds))
        print("Dùng: py autocad_stv.pyz <lệnh> [tham số]   (vd: draw_spec --spec bv.json --out bv.dxf)")
        return 0
    name = sys.argv[1].removesuffix(".py")
    if name not in cmds:
        print(f"Không có lệnh '{name}'. Có: {', '.join(cmds)}", file=sys.stderr)
        return 2
    script = d / "scripts" / f"{name}.py"
    sys.argv = [str(script)] + sys.argv[2:]
    runpy.run_path(str(script), run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def build(out):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    files = [p for p in (ROOT / "scripts").rglob("*.py") if "__pycache__" not in p.parts]
    files += list((ROOT / "data").glob("*.json"))
    files += [ROOT / "config" / "site.example.json", ROOT / "requirements.txt", ROOT / "VERSION"]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("__main__.py", MAIN)
        for p in files:
            z.write(p, p.relative_to(ROOT).as_posix())
    return out, len(files)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Đóng gói skill thành một file .pyz chạy độc lập.")
    ap.add_argument("--out", default=str(ROOT / "dist" / "autocad_stv.pyz"))
    a = ap.parse_args(argv)
    out, n = build(a.out)
    print(f"Đã đóng gói {n} file → {out} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
