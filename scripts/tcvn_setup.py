# -*- coding: utf-8 -*-
"""Tạo bản vẽ mẫu TCVN (layer, linetype, text style, mũi tên 30°, dimstyle) – references/R4_anh-xa-tcvn-cad.md.

  py -3.14 scripts/tcvn_setup.py --out outputs/STV_TCVN_A3.dxf --kho-giay A3          (ezdxf, không cần AutoCAD)
  py -3.14 scripts/tcvn_setup.py --out outputs/STV_TCVN_A1.dwt --kho-giay A1 --com    (AutoCAD phiên riêng)
  py -3.14 scripts/tcvn_setup.py --in ban_ve.dwg --out ban_ve_tcvn.dwg --com           (áp vào bản sao của DWG có sẵn)
  py -3.14 scripts/tcvn_setup.py --in ban_ve.dwg --out ban_ve_tcvn.dwg --com --attach  (dùng phiên AutoCAD đang mở)
  py -3.14 scripts/tcvn_setup.py --show --kho-giay A2                                  (chỉ in trị số)
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import config, tcvn_setup  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Thiết lập TCVN cho bản vẽ AutoCAD.")
    ap.add_argument("--out", help=".dxf (ezdxf) hoặc .dwg/.dwt (cần --com)")
    ap.add_argument("--in", dest="src", help="Bản vẽ có sẵn để áp thiết lập (ghi ra --out, không sửa file gốc)")
    ap.add_argument("--kho-giay", default=None, help="A4…A0 → chọn nhóm nét (C02 §2.2)")
    ap.add_argument("--nhom-net", choices=["0.5", "0.7"])
    ap.add_argument("--com", action="store_true", help="Dùng AutoCAD qua COM (phiên riêng)")
    ap.add_argument("--attach", action="store_true", help="Gắn vào phiên AutoCAD đang mở")
    ap.add_argument("--version", help="Phiên bản AutoCAD trong config")
    ap.add_argument("--show", action="store_true", help="Chỉ in trị số đã tính")
    a = ap.parse_args(argv)

    group = config.line_group(a.kho_giay, a.nhom_net)
    if a.show or not a.out:
        print(json.dumps(tcvn_setup.style_values(group), ensure_ascii=False, indent=2))
        return 0
    out = Path(a.out)
    if a.src and Path(a.src).resolve() == out.resolve():
        raise SystemExit("--out phải khác --in (không ghi đè bản vẽ gốc)")
    if not a.com:
        if out.suffix.lower() != ".dxf":
            raise SystemExit("Không dùng --com thì chỉ ghi được .dxf")
        import ezdxf
        doc = ezdxf.readfile(a.src) if a.src else ezdxf.new("R2018", setup=False)
        v = tcvn_setup.setup_dxf(doc, group)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.saveas(out)
        print(f"Đã ghi {out} (nhóm nét {v['group']})")
        return 0
    from lib.acad_link import ComSession
    with ComSession(version=a.version, attach=a.attach) as s:
        doc = s.open(a.src) if a.src else s.new_document()
        v, warnings = tcvn_setup.setup_com(doc, group)
        s.save_as(doc, out)
        if not a.attach:
            s.close_doc(doc)
    for w in warnings:
        print("Cảnh báo:", w)
    print(f"Đã ghi {out} (nhóm nét {v['group']}, AutoCAD {s.version})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
