# -*- coding: utf-8 -*-
"""Spec stv.dwg/1.0 → AutoLISP (.lsp) tham số hóa: mã nguồn kiểm tra được, sửa tham số rồi vẽ lại trong AutoCAD.

  py -3.14 -X utf8 scripts/spec_to_lisp.py --spec samples/tam_de_tham_so.json --out ra.lsp
  py -3.14 -X utf8 scripts/spec_to_lisp.py --spec s.json --out ra.lsp --chay ra_lisp.dwg   # chạy thử + đối chứng
--chay: phiên AutoCAD riêng, bản vẽ trống, nạp .lsp, gọi STV_VE, lưu DWG; vẽ cùng spec bằng draw_spec (backend com)
rồi đối chứng hai DWG (dwg_compare, chế độ dung_lai). Thư mục .lsp được thêm tạm vào TRUSTEDPATHS rồi trả lại."""
import argparse
import copy
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import draw_spec  # noqa: E402
from lib import lisp, spec as specmod  # noqa: E402
from lib.report import Report  # noqa: E402


def build(spec_path, out, params=None):
    """params: giá trị mặc định mới cho khối params (ghi vào khối setq của .lsp)."""
    with open(spec_path, encoding="utf-8") as f:
        data = json.load(f)
    if params:
        data.setdefault("params", {}).update(params)
    raw = specmod.normalize(copy.deepcopy(data), resolve=False)
    res = specmod.normalize(copy.deepcopy(raw))
    rep = specmod.validate(res, spec_path=spec_path)
    rep.tool = "stv.spec_to_lisp"
    if rep.status in ("fail", "blocked"):
        return rep, None
    w = draw_spec.DxfWriter(res["metadata"].get("units", "mm"), config_group(res), res.get("layers", []),
                            float(res["metadata"].get("drawing_scale", 1.0)))
    draw_spec.render(res, w, Report("tam"))            # bản ezdxf: lấy định nghĩa block tĩnh (khung, nhám, mũi tên)
    code, notes = lisp.generate(raw, res, w.doc, Path(spec_path).name)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(code, encoding="utf-8")
    for n in notes:
        rep.check("lisp", False, n, "canh_bao" if "BỎ QUA" in n or "chưa" in n else "thong_tin")
    rep.metrics.update({"lsp": str(out), "so_dong": code.count("\n"), "params": res.get("_params_resolved")})
    return rep, out


def config_group(res):
    from lib import config
    m = res["metadata"]
    return config.line_group(m.get("kho_giay"), m.get("nhom_net"))


def _wait_idle(doc, timeout=120):
    from lib.acad_link import com_attr
    deadline = time.monotonic() + timeout
    time.sleep(0.5)
    while time.monotonic() < deadline:
        try:
            if int(doc.GetVariable("CMDACTIVE")) == 0 and com_attr(doc.Application.GetAcadState(), "IsQuiescent"):
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def run_lisp(lsp, dwg_out, version=None, session=None):
    """Nạp .lsp vào bản vẽ trống trong phiên riêng, gọi STV_VE, lưu DWG. Trả (ok, thông báo)."""
    from contextlib import nullcontext
    from lib.acad_link import ComSession
    ctx = nullcontext(session) if session else ComSession(version=version)
    lsp = Path(lsp).resolve()
    with ctx as s:
        doc = s.new_document(use_default=False)
        tp = str(doc.GetVariable("TRUSTEDPATHS") or "")
        d = str(lsp.parent)
        added = d.lower() not in [x.strip().lower().rstrip("\\") for x in tp.split(";")]
        if added:
            doc.SetVariable("TRUSTEDPATHS", (tp + ";" if tp else "") + d)
        try:
            path = str(lsp).replace("\\", "/")
            doc.SetVariable("USERS1", "")
            # lỗi LISP không hiện qua COM: bắt bằng vl-catch-all-apply, ghi thông báo vào USERS1
            doc.SendCommand(f'(progn (load "{path}") (setq stv:e (vl-catch-all-apply (quote C:STV_VE))) '
                            '(setvar "USERS1" (if (vl-catch-all-error-p stv:e) '
                            '(substr (vl-catch-all-error-message stv:e) 1 250) "OK")) (princ))\n')
            ok = _wait_idle(doc, 300)
            err = str(doc.GetVariable("USERS1") or "")
        finally:
            if added:
                try:
                    doc.SetVariable("TRUSTEDPATHS", tp)
                except Exception:
                    pass
        ms = doc.ModelSpace
        n = ms.Count
        vols = []
        for i in range(n):
            e = ms.Item(i)
            if e.ObjectName == "AcDb3dSolid":
                vols.append(round(e.Volume, 4))
        s.save_as(doc, dwg_out)
        s.close_doc(doc)
    return ok and err == "OK" and n > 0, f"{n} entity trong model space; LISP: {err or 'không chạy xong'}", vols


def main(argv=None):
    ap = argparse.ArgumentParser(description="Spec → AutoLISP tham số hóa.")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True, help="File .lsp")
    ap.add_argument("--chay", help="Chạy .lsp trong AutoCAD (phiên riêng), lưu DWG này và đối chứng với draw_spec")
    ap.add_argument("--report")
    ap.add_argument("--version")
    ap.add_argument("--param", action="append", default=[], metavar="TEN=GIA_TRI", help="Đổi giá trị tham số mặc định")
    a = ap.parse_args(argv)
    params = {}
    for kv in a.param:
        k, _, v = kv.partition("=")
        params[k.strip()] = v.strip() if v.strip().startswith("=") else float(v.replace(",", "."))
    rep, out = build(a.spec, a.out, params or None)
    if out and a.chay:
        from lib.acad_link import ComSession
        import dwg_compare
        ref = Path(a.chay).with_name(Path(a.chay).stem + "_draw_spec.dwg")
        with ComSession(version=a.version) as s:
            ok, msg, vols = run_lisp(out, a.chay, session=s)
            rep.check("chay_lisp", ok, f"STV_VE: {msg}")
            drep = draw_spec.run(a.spec, str(ref), backend="com", session=s, params=params or None)
            ref_vols = sorted(v for v in (drep.metrics.get("the_tich_khoi") or {}).values() if v is not None)
            if vols or ref_vols:
                same = len(vols) == len(ref_vols) and all(abs(x - y) <= 1e-6 * max(abs(y), 1) + 1e-3
                                                          for x, y in zip(sorted(vols), ref_vols))
                rep.check("the_tich_khoi", same, f"LISP {sorted(vols)} / draw_spec {ref_vols}")
            cmp = dwg_compare.run(a.chay, str(ref), "dung_lai", session=s)
        for c in cmp.checks:
            rep.check("doi_chung:" + c["name"], c["ok"], c["detail"], c["level"])
        rep.metrics.update({"dwg_lisp": a.chay, "dwg_draw_spec": str(ref), "doi_chung": cmp.metrics})
    if a.report:
        rep.write(a.report)
    print(rep.summary())
    if out:
        print("LSP:", out)
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
