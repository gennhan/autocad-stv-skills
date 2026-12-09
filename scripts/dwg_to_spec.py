# -*- coding: utf-8 -*-
"""W5 – trích bản vẽ DWG/DXF thành spec stv.dwg/1.0 để dựng lại bằng draw_spec (hoặc spec_to_lisp).

  py -3.14 -X utf8 scripts/dwg_to_spec.py --dwg ban_ve.dwg --out ban_ve.spec.json [--report r.json]
  py -3.14 -X utf8 scripts/dwg_to_spec.py --dwg ban_ve.dwg --out ban_ve.spec.json --dung-lai ban_ve_moi.dwg
--dung-lai: vẽ spec ra file mới rồi đối chứng với nguồn (chế độ dung_lai) – kiểm khứ hồi."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import dwg_compare, dwg_doc, dwg_profile, dwg_spec, spec as specmod  # noqa: E402
from lib.report import Report  # noqa: E402


def run(src, out, report=None, rebuild=None, version=None, explode=False):
    session = None
    ctx = None
    if Path(src).suffix.lower() == ".dwg" or (rebuild and Path(rebuild).suffix.lower() == ".dwg"):
        from lib.acad_link import ComSession
        ctx = ComSession(version=version)
        session = ctx.connect()
    try:
        doc, info = dwg_doc.load(src, session, version)
        spec, stats = dwg_spec.extract(doc, src, explode)
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
        rep = specmod.validate(specmod.normalize(json.loads(out.read_text(encoding="utf-8"))), spec_path=out)
        rep.tool = "stv.dwg_to_spec"
        rep.add_input(src)
        for r in stats["can_duyet"]:
            rep.check("chua_anh_xa", False, f"{r['loai']} (layer {r['layer']}, handle {r['handle']}"
                      + (f", block {r['block']}" if r["block"] else "") + f"): {r['ly_do']}", "can_duyet")
        for msg, n in stats["ghi_chu"].items():
            rep.check("chuyen_doi", False, f"{msg} ×{n}", "thong_tin")
        rep.metrics.update({"trich": {k: v for k, v in stats.items() if k != "can_duyet"}, "spec": str(out)})
        rep.assumptions.append("Kiểu chữ và dimstyle chuẩn hóa sang TCVN khi vẽ lại; layer giữ tên gốc.")
        if rebuild:
            from draw_spec import run as draw
            drep = draw(str(out), rebuild, "dxf", session=session)
            rep.check("dung_lai", drep.status in ("pass", "pass_with_warnings"), f"draw_spec: {drep.status}")
            d2, i2 = dwg_doc.load(rebuild, session, version)
            cmp = dwg_compare.compare(dwg_profile.profile(doc, src, info["qua_autocad"]),
                                      dwg_profile.profile(d2, rebuild, i2["qua_autocad"]), "dung_lai")
            for c in cmp.checks:
                rep.check("khu_hoi:" + c["name"], c["ok"], c["detail"], c["level"])
            rep.metrics["khu_hoi"] = cmp.metrics
    finally:
        if ctx is not None:
            ctx.close()
    if report:
        rep.write(report)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description="DWG/DXF → spec stv.dwg/1.0.")
    ap.add_argument("--dwg", required=True)
    ap.add_argument("--out", required=True, help="File spec .json")
    ap.add_argument("--dung-lai", help="Vẽ spec ra file này (.dxf/.dwg) rồi đối chứng với nguồn")
    ap.add_argument("--report")
    ap.add_argument("--version")
    ap.add_argument("--phan-ra-block", action="store_true", help="Phân rã block thành entity rời (mặc định giữ block)")
    a = ap.parse_args(argv)
    rep = run(a.dwg, a.out, a.report, a.dung_lai, a.version, a.phan_ra_block)
    from lib.report import manifest
    o = Path(a.out)
    import json
    units = json.loads(o.read_text(encoding="utf-8")).get("metadata", {}).get("units") if o.is_file() else None
    manifest(o.with_name(o.stem.replace(".spec", "") + ".manifest.json"), [rep],
             {"nguon": a.dwg, "spec": a.out, "dung_lai": a.dung_lai, "bao_cao": a.report}, units=units)
    print(rep.summary())
    t = rep.metrics["trich"]
    print(f"Spec: {a.out} – {t['so_entity']} entity {t['theo_loai']}, {len([c for c in rep.checks if c['name'] == 'chua_anh_xa'])} mục chưa ánh xạ")
    return 0 if rep.status in ("pass", "pass_with_warnings", "needs_review") else 1


if __name__ == "__main__":
    raise SystemExit(main())
