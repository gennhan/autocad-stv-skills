# -*- coding: utf-8 -*-
"""W3 – rà soát DWG/DXF có sẵn theo TCVN (chỉ đọc). Báo cáo JSON + hồ sơ Markdown (layer, kiểu chữ, khung, mục C10,
gợi ý ánh xạ layer) để người dùng/agent quyết định trước khi sửa bằng tcvn_fix.py.

  py -3.14 -X utf8 scripts/tcvn_audit.py --in ban_ve.dwg [--report r.json] [--md ho_so.md] [--nhom-net 0.5]
DWG được AutoCAD (phiên riêng) lưu bản sao thành DXF tạm để đọc; file nguồn không bị mở để ghi."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import dwg_doc, tcvn_audit  # noqa: E402

KQ = {"dat": "Đạt", "khong_dat": "Không đạt", "khong_xac_dinh": "Không xác định"}


def run(src, report=None, md=None, group=None, session=None, version=None):
    doc, info = dwg_doc.load(src, session, version)
    rep, findings = tcvn_audit.audit(doc, Path(src).name, group)
    rep.add_input(src)
    if report:
        rep.write(report)
    if md:
        Path(md).parent.mkdir(parents=True, exist_ok=True)
        Path(md).write_text(render_md(rep, src), encoding="utf-8")
    return rep, findings, doc


def render_md(rep, src):
    m = rep.metrics
    L = [f"# Hồ sơ rà soát TCVN – {Path(src).name}", "",
         f"- Trạng thái: **{rep.status}** · {m['so_doi_tuong']} đối tượng · khổ {m['kho'] or '?'} · tỷ lệ 1:{m['ty_le_k']:g}"
         f" · nhóm nét {m['nhom_net']}", ""]
    for key, title in (("errors", "Lỗi"), ("review", "Cần duyệt"), ("warnings", "Cảnh báo")):
        items = rep.to_dict()[key]
        if items:
            L += [f"## {title}", ""] + [f"- {x}" for x in items] + [""]
    L += ["## C10 – mục tự kiểm", "", "| Mục | Nội dung | Kết quả | Ghi chú |", "|---|---|---|---|"]
    for k, v in m["c10"].items():
        L.append(f"| {k} | {v['muc']} | {KQ.get(v['ket_qua'], v['ket_qua'])} | {v['ghi_chu']} |")
    L += ["", f"Còn lại: {m['c10_con_lai']}", "", "## Layer có đối tượng", "",
          "| Layer | Số đối tượng | Kiểu nét | Bề rộng | Gợi ý TCVN | Căn cứ |", "|---|---|---|---|---|---|"]
    for r in m["layer"]:
        g = r.get("goi_y", "")
        if g and r.get("suy_doan"):
            g += " (suy đoán)"
        L.append(f"| {r['layer']} | {r['so_doi_tuong']} | {r['linetype']} | {r['lineweight']} | {g} | "
                 f"{r.get('can_cu', '')} |")
    L += ["", "## Kiểu chữ dùng", ""] + [f"- {s}: `{f}`" for s, f in m["kieu_chu"].items()]
    L += ["", "## Khung", ""] + [f"- {fr['kho']} {fr['huong']}, k = {fr['k']:g}, lề {fr.get('le')}, nguồn {fr['nguon']}"
                                 for fr in m["khung"]] or ["- (không thấy)"]
    d = m["don_duoc"]
    L += ["", "## Dọn được", "", f"- {len(d['layer'])} layer, {len(d['kieu_chu'])} kiểu chữ, {len(d['dimstyle'])} "
          f"dimstyle, {d['block']} block không dùng", ""]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rà soát DWG/DXF theo TCVN (chỉ đọc).")
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--report")
    ap.add_argument("--md", help="Hồ sơ Markdown")
    ap.add_argument("--nhom-net", choices=["0.5", "0.7"])
    ap.add_argument("--version")
    a = ap.parse_args(argv)
    stem = str(Path(a.src).with_suffix(""))
    rep, f, _ = run(a.src, a.report or stem + ".ra_soat.json", a.md or stem + ".ra_soat.md", a.nhom_net,
                    version=a.version)
    print(rep.summary())
    print(json.dumps({k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in f.items()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
