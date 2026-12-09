# -*- coding: utf-8 -*-
"""Tạo bản vẽ mẫu TCVN (layer, linetype, text style, mũi tên 30°, dimstyle) – references/R4_anh-xa-tcvn-cad.md.

  py -3.14 scripts/tcvn_setup.py --out outputs/STV_TCVN_A3.dxf --kho-giay A3          (ezdxf, không cần AutoCAD)
  py -3.14 scripts/tcvn_setup.py --out outputs/STV_TCVN_A1.dwt --kho-giay A1 --com    (AutoCAD phiên riêng)
  py -3.14 scripts/tcvn_setup.py --in ban_ve.dwg --out ban_ve_tcvn.dwg --com           (áp vào bản sao của DWG có sẵn)
  py -3.14 scripts/tcvn_setup.py --in ban_ve.dwg --out ban_ve_tcvn.dwg --com --attach  (dùng phiên AutoCAD đang mở)
  py -3.14 scripts/tcvn_setup.py --show --kho-giay A2                                  (chỉ in trị số)
  py -3.14 scripts/tcvn_setup.py --out STV_A3.dwt --kho-giay A3 --khung --com          (template có khung + khung tên)
  py -3.14 scripts/tcvn_setup.py --out STV_A4_BK.dxf --kho-giay A4 --khung --mau BK --ty-le 1:1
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
    ap.add_argument("--khung", action="store_true", help="Chèn khung bản vẽ + khung tên mẫu cơ quan (data/khung_mau.json)")
    ap.add_argument("--mau", choices=["TK", "BK"], help="Mẫu khung tên: TK 185×55 (bản vẽ), BK 185×40 (bảng kê)")
    ap.add_argument("--ty-le", default="1:1", help="Tỷ lệ bản vẽ trong model space (khung chèn × k, DIMSCALE = k)")
    a = ap.parse_args(argv)

    group = config.line_group(a.kho_giay, a.nhom_net)
    from pdf.common import parse_scale
    k = parse_scale(a.ty_le) or 1.0
    if a.khung and not a.kho_giay:
        raise SystemExit("--khung cần --kho-giay")
    vals = {"TY_LE": a.ty_le} if a.khung else None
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
        v = tcvn_setup.setup_dxf(doc, group, scale=k)
        if a.khung:
            from lib import khung
            khung.insert_dxf(doc.modelspace(), a.kho_giay, a.mau, scale=k, values=vals)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.saveas(out)
        print(f"Đã ghi {out} (nhóm nét {v['group']})")
        return 0
    from lib.acad_link import ComSession
    with ComSession(version=a.version, attach=a.attach) as s:
        doc = s.open(a.src) if a.src else s.new_document()
        v, warnings = tcvn_setup.setup_com(doc, group, scale=k)
        if a.khung:
            from lib import khung
            khung.insert_com(doc, a.kho_giay, a.mau, scale=k, values=vals)
            try:
                doc.Application.ZoomExtents()
            except Exception:
                pass
        s.save_as(doc, out)
        if not a.attach:
            s.close_doc(doc)
    for w in warnings:
        print("Cảnh báo:", w)
    print(f"Đã ghi {out} (nhóm nét {v['group']}, AutoCAD {s.version})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
