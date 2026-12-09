# -*- coding: utf-8 -*-
"""W5 – bản sao chính xác một DWG rồi đối chứng nguồn ↔ đích (dwg_compare).

Hai cách chép:
- nguyen (mặc định): giữ MỌI thứ của file – entity, layout, thiết lập in, và cả định nghĩa không dùng (block khung
  tên, layer, kiểu chữ, dimstyle, linetype của file mẫu). Cùng định dạng (DWG → DWG): sao nguyên byte, sha256 trùng.
  Khác định dạng (DXF → DWG): AutoCAD mở bản sao tạm chỉ đọc rồi SaveAs. Đối chứng chế độ "chep": thiếu định nghĩa
  nào cũng là lỗi.
- dang_dung (--chi-dang-dung hoặc --chi-model): chép từng entity bằng CopyObjects sang bản vẽ mới; AutoCAD chỉ kéo
  theo layer, kiểu, block đang dùng, nên bản sao gọn như sau PURGE. Định nghĩa không dùng bị thiếu chỉ ghi thông tin.

  py -3.14 -X utf8 scripts/dwg_copy.py --src nguon.dwg --out ban_sao.dwg [--chi-dang-dung] [--chi-model] [--report r.json]
Phiên AutoCAD riêng; nguồn không bị mở để ghi; đích trùng tên thì thêm hậu tố thời gian (không ghi đè)."""
import argparse
import shutil
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import dwg_compare, dwg_doc, dwg_profile  # noqa: E402
from lib.acad_link import ComSession, com_attr, com_retry, object_array  # noqa: E402
from lib.report import Report, sha256  # noqa: E402


def unique_path(p):
    p = Path(p).resolve()
    if not p.exists():
        return p
    return p.with_name(f"{p.stem}_{time.strftime('%Y%m%d_%H%M%S')}{p.suffix}")


def _items(block):
    return [com_retry(lambda i=i: block.Item(i)) for i in range(com_attr(block, "Count"))]


def _copy(src_doc, objs, owner):
    if not objs:
        return 0
    com_retry(lambda: src_doc.CopyObjects(object_array(objs), owner))
    return len(objs)


def copy_layouts(src, dst, rep):
    """Tạo layout cùng tên ở đích, chép thiết lập in và entity; xóa layout mặc định thừa của tờ mới."""
    src_lays = sorted((l for l in _items(src.Layouts) if l.Name != "Model"), key=lambda l: l.TabOrder)
    names = [l.Name for l in src_lays]
    dst_by = {l.Name: l for l in _items(dst.Layouts)}
    done = {}
    for sl in src_lays:
        dl = dst_by.get(sl.Name) or com_retry(lambda n=sl.Name: dst.Layouts.Add(n))
        try:
            dl.CopyFrom(sl)                 # khổ giấy, máy in, bảng nét in, tỷ lệ in
        except Exception as exc:
            rep.warn(f"thiet_lap_in:{sl.Name}", f"không chép được thiết lập in: {exc}")
        objs = _items(sl.Block)
        try:
            n = _copy(src, objs, dl.Block)
        except Exception:
            # viewport chính của layout (viewport đầu tiên) có khi không chép được: bỏ nó, chép phần còn lại
            vps = [o for o in objs if o.ObjectName == "AcDbViewport"]
            rest = [o for o in objs if not (vps and o.Handle == vps[0].Handle)]
            n = _copy(src, rest, dl.Block)
            rep.check(f"viewport_chinh:{sl.Name}", False, "bỏ viewport chính khi chép (AutoCAD tự tạo lại)",
                      "thong_tin")
        done[sl.Name] = n
    for i, n in enumerate(names):
        try:
            com_retry(lambda n=n: dst.Layouts.Item(n)).TabOrder = i + 1
        except Exception:
            pass
    for n, dl in dst_by.items():
        if n != "Model" and n not in names:
            try:
                dl.Delete()
            except Exception as exc:
                rep.warn(f"layout_thua:{n}", f"không xóa được layout mặc định: {exc}")
    return done


def run(src, out, model_only=False, report=None, version=None, attach=False, used_only=False):
    src = Path(src).resolve()
    out = unique_path(out)
    if out == src:
        raise SystemExit("Đích trùng nguồn: không ghi đè file nguồn")
    used_only = used_only or model_only
    rep = Report("stv.dwg_copy", inputs=[src])
    rep.metrics["cach_chep"] = "dang_dung" if used_only else "nguyen"
    with ComSession(version=version, attach=attach) as s:
        if used_only:
            _copy_used(s, src, out, model_only, rep)
        else:
            _copy_whole(s, src, out, rep)
        pa = dwg_profile.profile(*_load(src, s, version))
        pb = dwg_profile.profile(*_load(out, s, version))
    if model_only:
        pa["khong_gian"] = {"Model": pa["khong_gian"]["Model"]}
        pa["kich_thuoc"] = [d for d in pa["kich_thuoc"] if d["khong_gian"] == "Model"]
    cmp = dwg_compare.compare(pa, pb, "chep_dang_dung" if used_only else "chep", inputs=[src, out])
    for c in cmp.checks:
        rep.check(c["name"], c["ok"], c["detail"], c["level"])
    rep.metrics["doi_chung"] = cmp.metrics
    rep.metrics["don_vi"] = pa["dinh_danh"]["insunits"]
    rep.check("file_ra", out.is_file() and out.stat().st_size > 0, str(out))
    if used_only:
        lost = {k: v["thieu"] for k, v in cmp.metrics.get("dinh_nghia", {}).items() if v["thieu"]}
        if lost:
            rep.next_actions.append(f"Bản sao bỏ định nghĩa không dùng {lost}. Cần giữ (file mẫu, template) thì chép "
                                    "lại không có --chi-dang-dung.")
    if pa["rui_ro"]:
        rep.next_actions.append("Rủi ro của nguồn: " + "; ".join(pa["rui_ro"]) + " – mở bản sao kiểm bằng mắt.")
    if report:
        rep.write(report)
    return rep


def _copy_whole(s, src, out, rep):
    """Chép nguyên file: cùng đuôi → sao byte; khác đuôi → AutoCAD SaveAs từ bản sao tạm (không mở chính file nguồn,
    tránh đổi tên tài liệu người dùng đang mở khi --attach)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() == out.suffix.lower():
        shutil.copy2(src, out)
        same = sha256(src) == sha256(out)
        rep.check("sao_nguyen_byte", same, "sha256 nguồn = đích" if same else "sha256 khác sau khi sao")
        rep.metrics["da_chep"] = "nguyên file (sao byte)"
    else:
        tmp = Path(tempfile.mkdtemp(prefix="stv_copy_"))
        try:
            cp = tmp / f"{src.stem}_{uuid.uuid4().hex[:8]}{src.suffix}"
            shutil.copy2(src, cp)
            s.convert(cp, out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rep.metrics["da_chep"] = f"nguyên file ({src.suffix} → {out.suffix} qua AutoCAD SaveAs)"
    rep.metrics["file_ra"] = str(out)


def _copy_used(s, src, out, model_only, rep):
    """Chép entity của model space và từng layout bằng CopyObjects (kéo theo định nghĩa đang dùng)."""
    sd = s.open(src, read_only=True)
    attached = sd not in s._opened
    dd = s.new_document(use_default=False)
    n_ms = _copy(sd, _items(sd.ModelSpace), dd.ModelSpace)
    lays = {} if model_only else copy_layouts(sd, dd, rep)
    try:
        com_retry(lambda: dd.Regen(1))           # acAllViewports
    except Exception:
        pass
    s.save_as(dd, out)
    s.close_doc(dd)
    if not attached:
        s.close_doc(sd)
    rep.metrics.update({"file_ra": str(out), "da_chep": {"Model": n_ms} | lays})


def _load(p, session, version):
    doc, info = dwg_doc.load(p, session, version)
    return doc, str(p), info["qua_autocad"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bản sao chính xác DWG (nguyên file hoặc phần đang dùng) và đối chứng.")
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--chi-dang-dung", action="store_true",
                    help="Chỉ chép entity và định nghĩa đang dùng (bỏ block/layer/kiểu không dùng, như PURGE)")
    ap.add_argument("--chi-model", action="store_true", help="Chỉ chép model space (kéo theo --chi-dang-dung)")
    ap.add_argument("--report")
    ap.add_argument("--version")
    ap.add_argument("--attach", action="store_true", help="Dùng phiên AutoCAD đang mở (chỉ khi người dùng yêu cầu)")
    a = ap.parse_args(argv)
    rep = run(a.src, a.out, a.chi_model, a.report, a.version, a.attach, a.chi_dang_dung)
    from lib.report import manifest
    o = Path(rep.metrics["file_ra"])
    manifest(o.with_name(o.stem + ".manifest.json"), [rep], {"nguon": a.src, "ban_sao": str(o), "bao_cao": a.report},
             units=rep.metrics.get("don_vi"))
    print(rep.summary())
    print("Đã chép:", rep.metrics["da_chep"], "→", rep.metrics["file_ra"])
    return 0 if rep.status in ("pass", "pass_with_warnings") else 1


if __name__ == "__main__":
    raise SystemExit(main())
