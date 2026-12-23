# -*- coding: utf-8 -*-
"""In một DWG ra PDF bằng STVPlot (lệnh STVPLOT-AUTO) trong phiên AutoCAD riêng.

STVPlot in mọi block khung trong tab hiện hành (khung tên nằm trong khung được tự loại), tự chọn khổ A0–A4 theo
tỷ lệ chèn khung, gộp một PDF có bookmark theo thuộc tính khung tên. Khung của skill (lib/khung.py) là block
STV_KHUNG_A* + block khung tên có thuộc tính nên in được trực tiếp.

Lưu ý: nạp STVPlot lần đầu, Lisp tự cài nạp tự động (ghi STVPlot_Autoload.lsp, thêm 1 dòng vào acaddoc.lsp,
thêm thư mục Lisp vào TRUSTEDPATHS) – xem README của STVPlot. Script thêm thư mục Lisp vào TRUSTEDPATHS trước khi
nạp để AutoCAD không mở hộp thoại cảnh báo bảo mật (hộp thoại sẽ chặn COM).

  py -3.14 -X utf8 scripts/stvplot_run.py --dwg ra.dwg --out ra.pdf [--ctb monochrome.ctb] [--ten-theo KY_HIEU]
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import config, stvplot  # noqa: E402
from lib.report import Report  # noqa: E402


def _lsp_path(arg=None):
    """(file Lisp, ghi chú). `--lsp` phải đúng; đường dẫn trong config đã cũ thì lấy bản mới nhất bên cạnh."""
    p, note = stvplot.find_lsp(arg or config.site().get("stvplot", {}).get("lsp", ""), exact=bool(arg))
    if p is None:
        raise SystemExit(f"{note} (khai báo stvplot.lsp trong config/site.local.json hoặc dùng --lsp)")
    return p, note


PAPERS = {"A0": "ISO_full_bleed_A0_(841.00_x_1189.00_MM)", "A1": "ISO_full_bleed_A1_(594.00_x_841.00_MM)",
          "A2": "ISO_full_bleed_A2_(420.00_x_594.00_MM)", "A3": "ISO_full_bleed_A3_(297.00_x_420.00_MM)",
          "A4": "ISO_full_bleed_A4_(210.00_x_297.00_MM)"}


def _main_paper(doc):
    """Khổ của loại khung chiếm đa số (block STV_KHUNG_Ax): STVPlot gán khổ đang chọn cho loại khung nhiều nhất,
    khung khác tự đổi khổ theo tỷ lệ – nên phải chọn đúng khổ đa số."""
    from collections import Counter
    from lib.acad_link import com_attr
    ms = com_attr(doc, "ModelSpace")
    cnt = Counter()
    for i in range(com_attr(ms, "Count")):
        o = ms.Item(i)
        if com_attr(o, "ObjectName") == "AcDbBlockReference":
            nm = str(com_attr(o, "EffectiveName")).upper()
            if nm.startswith("STV_KHUNG_A") and nm[-2:] in PAPERS:
                cnt[nm[-2:]] += 1
    return cnt.most_common(1)[0][0] if cnt else None


def _lisp_str(s):
    return '"' + str(s).replace("\\", "/").replace('"', '\\"') + '"'


def _wait_idle(doc, timeout):
    from lib.acad_link import com_attr
    deadline = time.monotonic() + timeout
    time.sleep(1.0)
    while time.monotonic() < deadline:
        try:
            if int(doc.GetVariable("CMDACTIVE")) == 0 and com_attr(doc.Application.GetAcadState(), "IsQuiescent"):
                return True
        except Exception:
            pass
        time.sleep(1.0)
    return False


def run(dwg, out_pdf, ctb="monochrome.ctb", name_attr="KY_HIEU", lsp=None, version=None, timeout=600,
        report_path=None, kho=None):
    from lib.acad_link import ComSession, com_attr
    dwg, out_pdf = Path(dwg).resolve(), Path(out_pdf).resolve()
    lsp, lsp_note = _lsp_path(lsp)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    if out_pdf.exists():
        out_pdf.unlink()
    rep = Report("stv.stvplot_run", None, [str(dwg), str(lsp)])
    if lsp_note:
        rep.warn("stvplot_lsp", lsp_note + " – sửa stvplot.lsp trong config/site.local.json")
    t0 = time.time()
    with ComSession(version=version) as s:
        doc = s.open(dwg, read_only=True)
        try:
            tp = str(doc.GetVariable("TRUSTEDPATHS") or "")
            d = str(lsp.parent)
            if d.lower() not in [x.strip().lower().rstrip("\\") for x in tp.split(";")]:
                doc.SetVariable("TRUSTEDPATHS", (tp + ";" if tp else "") + d)
                rep.assumptions.append(f"Đã thêm {d} vào TRUSTEDPATHS (STVPlot cũng tự thêm khi nạp)")
            doc.SendCommand(f"(load {_lisp_str(lsp)}) ")
            if not _wait_idle(doc, 120):
                rep.check("nap_stvplot", False, "nạp STVPlot quá 120 s", "loi")
                return _finish(rep, report_path, t0)
            kho = (kho or _main_paper(doc) or "A3").upper()
            rep.metrics["kho_chinh"] = kho
            cfg = {"PAPER": PAPERS[kho], "OUT_DIR": str(out_pdf.parent), "OUT_FILE": out_pdf.name, "MERGE_PDF": "1", "OPEN_MERGE": "0",
                   "OPEN_PLOT": "0", "AUTO_PAPER": "1", "CTB": ctb, "NAME_ATTR": name_attr or "",
                   "PLOTTER": "DWG To PDF.pc3"}
            sets = " ".join(f"(vnplot:set-cfg {_lisp_str(k)} {_lisp_str(v)})" for k, v in cfg.items())
            doc.SendCommand(f"(progn (vnplot:init-config) {sets} (princ)) ")
            _wait_idle(doc, 30)
            doc.SendCommand("STVPLOT-AUTO\n")
            ok = _wait_idle(doc, timeout)
            deadline = time.monotonic() + 60
            while ok and not out_pdf.exists() and time.monotonic() < deadline:
                time.sleep(1.0)
        finally:
            try:
                s.close_doc(doc, save=False)
            except Exception:
                pass
    rep.check("pdf", out_pdf.is_file() and out_pdf.stat().st_size > 0, str(out_pdf), "loi")
    if out_pdf.is_file():
        import pymupdf
        with pymupdf.open(out_pdf) as pdf:
            pages = [{"kho_mm": [round(p.rect.width * 25.4 / 72, 1), round(p.rect.height * 25.4 / 72, 1)]}
                     for p in pdf]
            toc = pdf.get_toc()
        rep.metrics.update({"so_trang": len(pages), "trang": pages, "bookmark": [t[1] for t in toc]})
    return _finish(rep, report_path, t0)


def _finish(rep, report_path, t0):
    rep.metrics["thoi_gian_s"] = round(time.time() - t0, 1)
    if report_path:
        rep.write(report_path)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description="In DWG ra PDF bằng STVPlot (STVPLOT-AUTO) trong phiên AutoCAD riêng.")
    ap.add_argument("--dwg", required=True)
    ap.add_argument("--out", required=True, help="File PDF gộp")
    ap.add_argument("--ctb", default="monochrome.ctb", help="Bảng nét in (mặc định monochrome.ctb – in đen)")
    ap.add_argument("--ten-theo", default="KY_HIEU", help="Thuộc tính khung tên dùng làm bookmark")
    ap.add_argument("--lsp", help="File STVPlot_V*.lsp hoặc thư mục chứa nó (mặc định config stvplot.lsp)")
    ap.add_argument("--kho", choices=list(PAPERS), help="Khổ cho loại khung đa số (mặc định tự đếm block khung)")
    ap.add_argument("--version")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    rep = run(a.dwg, a.out, a.ctb, a.ten_theo, a.lsp, a.version, report_path=a.report, kho=a.kho)
    print(rep.summary())
    print(json.dumps(rep.metrics, ensure_ascii=False))
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
